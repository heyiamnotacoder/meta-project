"""Graph-theoretical network meta-analysis (Rücker 2012), the model behind R `netmeta`.

Every within-study contrast is an edge between two Treatments. Multi-arm studies have
correlated contrasts; their weights are reduced (`netmeta:::multiarm`) so that a k-arm
study counts as k - 1 independent comparisons, not k(k - 1)/2.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby

import numpy as np
from numpy.typing import NDArray

from meta_project.stats._frequentist._contrasts import Contrast

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class GraphFit:
    """A fitted network for one between-study variance τ²."""

    treatments: tuple[str, ...]
    contrasts: tuple[Contrast, ...]
    tau2: float
    weights: FloatArray
    """Each contrast's weight, reduced for multi-arm studies."""
    design: FloatArray
    """Edge-incidence matrix B: +1 at a contrast's treatment, -1 at its comparator."""
    laplacian_pinv: FloatArray
    """L⁺, the pseudo-inverse of B'WB: the covariance of the Treatment effects."""
    potentials: FloatArray
    """Treatment effects up to a constant; differences are the network estimates."""

    def effect(self, treatment: str, versus: str) -> tuple[float, float]:
        """Network estimate of `treatment` vs `versus` (log OR) and its variance."""
        i, j = self.treatments.index(treatment), self.treatments.index(versus)
        lp = self.laplacian_pinv
        return (
            float(self.potentials[i] - self.potentials[j]),
            float(lp[i, i] + lp[j, j] - 2 * lp[i, j]),
        )

    @property
    def q(self) -> float:
        """Weighted residual sum of squares (Cochran's Q under these weights)."""
        residual = self._observed - self.design @ self.potentials
        return float(residual @ (self.weights * residual))

    @property
    def hat(self) -> FloatArray:
        """H = B L⁺ B'W, mapping observed contrasts to network estimates."""
        return self.design @ self.laplacian_pinv @ self.design.T * self.weights

    @property
    def _observed(self) -> FloatArray:
        return np.array([c.log_or for c in self.contrasts])


def fit_graph(contrasts: Sequence[Contrast], treatments: Sequence[str], tau2: float) -> GraphFit:
    """Fit the network with τ² added to every contrast's variance.

    `contrasts` must be grouped by study, as `study_contrasts` returns them.
    """
    contrasts = tuple(contrasts)
    column = {t: i for i, t in enumerate(treatments)}
    design = np.zeros((len(contrasts), len(treatments)))
    for row, contrast in enumerate(contrasts):
        design[row, column[contrast.treatment]] = 1.0
        design[row, column[contrast.versus]] = -1.0
    weights = np.concatenate(
        [_study_weights(tuple(group), tau2) for _, group in groupby(contrasts, _study)]
    )
    laplacian_pinv = np.linalg.pinv(design.T @ (weights[:, None] * design))
    observed = np.array([c.log_or for c in contrasts])
    return GraphFit(
        treatments=tuple(treatments),
        contrasts=contrasts,
        tau2=tau2,
        weights=weights,
        design=design,
        laplacian_pinv=laplacian_pinv,
        potentials=laplacian_pinv @ design.T @ (weights * observed),
    )


def degrees_of_freedom(contrasts: Sequence[Contrast], treatment_count: int) -> int:
    """Σ (arms - 1) over studies, minus (Treatments - 1)."""
    arms_per_study = [
        len({t for c in study for t in (c.treatment, c.versus)})
        for _, study in groupby(contrasts, _study)
    ]
    return sum(arms - 1 for arms in arms_per_study) - (treatment_count - 1)


def dersimonian_laird_tau2(common: GraphFit, df: int) -> float:
    """Generalised DerSimonian-Laird τ² (Jackson et al. 2012), as in `netmeta`.

    τ² = max(0, (Q - df) / tr((I - H) · (BB' ∘ E / 2) · W)), where E marks pairs of
    contrasts from the same study. With df = 0 there is no information, so τ² = 0.
    """
    if df <= 0:
        return 0.0
    return max(0.0, (common.q - df) / dersimonian_laird_scale(common))


def dersimonian_laird_scale(common: GraphFit) -> float:
    """tr((I - H) · (BB' ∘ E / 2) · W): how much one unit of τ² raises E[Q]."""
    same_study = _same_study(common.contrasts)
    within = (common.design @ common.design.T) * same_study / 2
    identity = np.eye(len(common.contrasts))
    return float(np.trace((identity - common.hat) @ within * common.weights))


def _study(contrast: Contrast) -> str:
    return contrast.study_id


def _same_study(contrasts: tuple[Contrast, ...]) -> FloatArray:
    ids = [c.study_id for c in contrasts]
    return np.array([[float(a == b) for b in ids] for a in ids])


def _study_weights(contrasts: tuple[Contrast, ...], tau2: float) -> FloatArray:
    """Weights of one study's contrasts, reduced for multi-arm correlation (Rücker 2012)."""
    if len(contrasts) == 1:
        return np.array([1.0 / (contrasts[0].variance + tau2)])
    arms = list(dict.fromkeys(t for c in contrasts for t in (c.treatment, c.versus)))
    k = len(arms)
    variances = np.zeros((k, k))
    for c in contrasts:
        i, j = arms.index(c.treatment), arms.index(c.versus)
        variances[i, j] = variances[j, i] = c.variance + tau2
    centring = np.eye(k) - np.full((k, k), 1.0 / k)
    laplacian = np.linalg.pinv(-0.5 * centring @ variances @ centring)
    return np.array([-laplacian[arms.index(c.treatment), arms.index(c.versus)] for c in contrasts])
