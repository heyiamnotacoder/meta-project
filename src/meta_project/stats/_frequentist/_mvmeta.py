"""Multivariate random-effects meta-regression fitted by REML, as Stata `mvmeta` does for
`network meta` (White 2011, 2015).

Each study gives a vector of estimates y (its contrasts), their known within-study
covariance S, and design rows X mapping model parameters to those contrasts:

    y ~ N(X β, S + τ² P),   P = ½ I + ½ J   (Stata `bscovariance(exch 0.5)`)

so every contrast has between-study variance τ² and two contrasts of one study share τ²/2,
as in a network with a common heterogeneity. τ is chosen to maximise the restricted
likelihood and β̂ is the generalised least squares fit at that τ.

Cov(β̂) allows for the uncertainty in τ², as `mvmeta` does by default: it is the β block
of the inverse observed information of the restricted log-likelihood in (β, τ²). This
widens intervals a little compared with (Σ X'V⁻¹X)⁻¹ (R `metafor`, `mvmeta, nouncertainv`).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize_scalar

FloatArray = NDArray[np.float64]

_GRID_POINTS = 60
_TAU_TOLERANCE = 1e-10
_LIKELIHOOD_TOLERANCE = 1e-12


@dataclass(frozen=True)
class StudyData:
    """One study's contrasts: estimates, their within-study covariance, and design rows."""

    estimates: FloatArray
    """y, shape (k,)."""
    covariance: FloatArray
    """S, shape (k, k)."""
    design: FloatArray
    """X, shape (k, parameters)."""


@dataclass(frozen=True)
class MvmetaFit:
    tau2: float
    coefficients: FloatArray
    """β̂."""
    covariance: FloatArray
    """Cov(β̂): (Σ X'V⁻¹X)⁻¹ at the fitted τ², widened for the uncertainty in an estimated
    τ² > 0."""
    q: float
    """Σ r' V⁻¹ r, the weighted residual sum of squares at the fitted τ²."""
    df: int
    """Contrasts minus parameters."""


def identifiable(studies: Sequence[StudyData]) -> bool:
    """Whether the data pin down every parameter (the stacked design has full column rank)."""
    design = np.vstack([s.design for s in studies])
    return bool(np.linalg.matrix_rank(design) == design.shape[1])


def fit_mvmeta(studies: Sequence[StudyData], tau2: float | None = None) -> MvmetaFit:
    """Fit with a given τ² (0 for common effects), or with τ² estimated by REML.

    The parameters must be `identifiable`. With no residual degrees of freedom the data say
    nothing about τ², so it is 0, as in `netmeta`.
    """
    stacks = _StudyStacks(studies)
    estimated = tau2 is None
    if tau2 is None:
        tau2 = _reml_tau(stacks) ** 2 if stacks.df > 0 else 0.0
    coefficients, covariance, q = stacks.gls(tau2)
    if estimated and tau2 > 0:
        covariance = stacks.allow_for_tau2_uncertainty(tau2, coefficients, covariance)
    return MvmetaFit(tau2=tau2, coefficients=coefficients, covariance=covariance, q=q, df=stacks.df)


class _StudyStacks:
    """Studies stacked by number of contrasts, so each τ is one batched linear solve."""

    def __init__(self, studies: Sequence[StudyData]) -> None:
        by_size: dict[int, list[StudyData]] = {}
        for study in studies:
            by_size.setdefault(len(study.estimates), []).append(study)
        self._stacks = [
            (
                np.stack([s.estimates for s in group]),
                np.stack([s.covariance for s in group]),
                np.stack([s.design for s in group]),
                0.5 * (np.eye(size) + np.ones((size, size))),
            )
            for size, group in by_size.items()
        ]
        contrasts = sum(len(s.estimates) for s in studies)
        self.parameters = studies[0].design.shape[1]
        self.df = contrasts - self.parameters
        self.largest_estimate = max(float(np.max(np.abs(s.estimates))) for s in studies)

    def _sums(self, tau2: float) -> tuple[FloatArray, FloatArray, float, list[FloatArray]]:
        """X'V⁻¹X, X'V⁻¹y, Σ log|V| and each stack's V⁻¹."""
        information = np.zeros((self.parameters, self.parameters))
        score = np.zeros(self.parameters)
        log_det = 0.0
        inverses = []
        for y, s, x, p in self._stacks:
            inverse = np.linalg.inv(s + tau2 * p)
            weighted_x = inverse @ x
            information += np.einsum("nkp,nkq->pq", x, weighted_x)
            score += np.einsum("nkp,nk->p", weighted_x, y)
            log_det += float(np.sum(np.linalg.slogdet(s + tau2 * p)[1]))
            inverses.append(inverse)
        return information, score, log_det, inverses

    def _residual_q(self, coefficients: FloatArray, inverses: list[FloatArray]) -> float:
        q = 0.0
        for (y, _, x, _), inverse in zip(self._stacks, inverses, strict=True):
            residual = y - x @ coefficients
            q += float(np.einsum("nk,nkl,nl->", residual, inverse, residual))
        return q

    def gls(self, tau2: float) -> tuple[FloatArray, FloatArray, float]:
        information, score, _, inverses = self._sums(tau2)
        covariance = np.linalg.inv(information)
        coefficients = covariance @ score
        return coefficients, covariance, self._residual_q(coefficients, inverses)

    def allow_for_tau2_uncertainty(
        self, tau2: float, coefficients: FloatArray, covariance: FloatArray
    ) -> FloatArray:
        """The β block of the inverse observed information in (β, τ²) at the REML optimum.

        With L = -½ (Σ log|V| + log|M| + Σ r'V⁻¹r), M = Σ X'V⁻¹X and ∂V/∂τ² = P:
        -∂²L/∂β² = M, -∂²L/∂β∂τ² = b = Σ X'V⁻¹PV⁻¹r, and -∂²L/∂(τ²)² = c below.
        Inverting the partitioned matrix gives Cov(β̂) = M⁻¹ + M⁻¹bb'M⁻¹ / (c - b'M⁻¹b).
        """
        b = np.zeros(self.parameters)
        m1 = np.zeros((self.parameters, self.parameters))
        m2 = np.zeros((self.parameters, self.parameters))
        trace_vpvp = 0.0
        residual_term = 0.0
        for y, s, x, p in self._stacks:
            inverse = np.linalg.inv(s + tau2 * p)
            vp = inverse @ p  # V⁻¹P
            vpv = vp @ inverse  # V⁻¹PV⁻¹
            residual = y - x @ coefficients
            b += np.einsum("nkp,nkl,nl->p", x, vpv, residual)
            m1 += np.einsum("nkp,nkl,nlq->pq", x, vpv, x)
            vpvpv = vp @ vpv  # V⁻¹PV⁻¹PV⁻¹
            m2 += np.einsum("nkp,nkl,nlq->pq", x, vpvpv, x)
            trace_vpvp += float(np.einsum("nkl,nlk->", vp, vp))
            residual_term += float(np.einsum("nk,nkl,nl->", residual, vpvpv, residual))
        m1_m = covariance @ m1  # M⁻¹ M1, with covariance = M⁻¹
        c = 0.5 * (
            -trace_vpvp
            - float(np.trace(m1_m @ m1_m))
            + 2 * float(np.trace(covariance @ m2))
            + 2 * residual_term
        )
        m_inv_b = covariance @ b
        tau2_information = c - float(b @ m_inv_b)
        if tau2_information <= 0:
            # Not a maximum in τ² (a flat likelihood): no information to correct with.
            return covariance
        return covariance + np.outer(m_inv_b, m_inv_b) / tau2_information

    def restricted_log_likelihood(self, tau: float) -> float:
        """Up to a constant: -½ (Σ log|V| + log|X'V⁻¹X| + Σ r'V⁻¹r)."""
        information, score, log_det, inverses = self._sums(tau * tau)
        coefficients = np.linalg.solve(information, score)
        information_log_det = float(np.linalg.slogdet(information)[1])
        return -0.5 * (log_det + information_log_det + self._residual_q(coefficients, inverses))


def _reml_tau(stacks: _StudyStacks) -> float:
    """τ maximising the restricted likelihood on [0, upper]: a grid, then Brent's method
    between the best grid point's neighbours."""
    upper = 10.0 + 3.0 * stacks.largest_estimate
    grid = np.concatenate([[0.0], np.geomspace(1e-4, upper, _GRID_POINTS)])
    values = [stacks.restricted_log_likelihood(float(tau)) for tau in grid]
    best = int(np.argmax(values))
    low, high = float(grid[max(best - 1, 0)]), float(grid[min(best + 1, len(grid) - 1)])
    result = minimize_scalar(
        lambda tau: -stacks.restricted_log_likelihood(tau),
        bounds=(low, high),
        method="bounded",
        options={"xatol": _TAU_TOLERANCE},
    )
    candidates = [(values[best], float(grid[best]))]
    if math.isfinite(result.fun):
        candidates.append((-float(result.fun), float(result.x)))
    likelihood, tau = max(candidates)
    # On a flat likelihood near the boundary Brent stops at a tiny τ; that optimum is τ = 0.
    if values[0] >= likelihood - _LIKELIHOOD_TOLERANCE:
        return 0.0
    return tau
