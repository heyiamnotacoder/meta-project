"""Frequentist NMA matching Stata `network`/`mvmeta` (White 2015): the Cochrane topical
atopic dermatitis Seed's model.

Binary Outcomes on the log odds ratio scale. Each study's arms are contrasted with its
first arm (in network order), keeping the within-study covariance of those contrasts, and
the network is one multivariate random-effects model with a common τ² (`bscov(exch 0.5)`)
estimated by REML. This is Stata's exact "standard" data format; its default "augmented"
format adds a near-empty reference arm to studies without one, which moves results only in
the fifth or sixth decimal (White 2015, section 4.1).

As `network setup` does, a study with a zero cell gets 0.5 added to every cell and is
pooled even if no arm has events. Consistency is checked as `network sidesplit all`
(symmetric node-splitting, τ² refitted for each side) and `network meta inconsistency`
(Wald test of the design-by-treatment interaction model).
"""

import math
from collections.abc import Callable, Sequence
from itertools import combinations

import numpy as np
from scipy.stats import chi2

from meta_project.stats._frequentist._contrasts import corrected_cells
from meta_project.stats._frequentist._mvmeta import (
    FloatArray,
    MvmetaFit,
    StudyData,
    fit_mvmeta,
    identifiable,
)
from meta_project.stats._frequentist._ranking import p_scores
from meta_project.stats._frequentist._summary import i2, league, relative_effects
from meta_project.stats._frequentist._wald import wald_interval
from meta_project.stats._network import pooled_network
from meta_project.stats._types import (
    BinaryNetwork,
    BinaryStudy,
    Effects,
    FrequentistDiagnostics,
    GlobalInconsistencyTest,
    LogInterval,
    NetworkFit,
    NodeSplit,
)

__all__ = ["fit_stata_reml"]

Fitter = Callable[[Sequence[StudyData]], MvmetaFit]


class _BasicParameters:
    """The consistency model's parameters: each Treatment's effect vs the reference, which
    has no parameter of its own (it is fixed at 0)."""

    def __init__(self, treatments: Sequence[str]) -> None:
        self.treatments = tuple(treatments)
        self._rank = {t: i for i, t in enumerate(self.treatments)}
        self.count = len(self.treatments) - 1

    def rank(self, treatment: str) -> int:
        """Position in network order: the reference is 0."""
        return self._rank[treatment]

    def contrast(self, treatment: str, versus: str, size: int | None = None) -> FloatArray:
        """Weights giving `treatment` vs `versus` from the parameters (padded to `size`)."""
        weights = np.zeros(self.count if size is None else size)
        if self._rank[treatment] > 0:
            weights[self._rank[treatment] - 1] += 1.0
        if self._rank[versus] > 0:
            weights[self._rank[versus] - 1] -= 1.0
        return weights

    def rows(self, study_treatments: Sequence[str]) -> FloatArray:
        """Design rows for a study's contrasts vs its first Treatment."""
        base = study_treatments[0]
        return np.array([self.contrast(t, base) for t in study_treatments[1:]])


class _StudyContrasts:
    """One study's log odds ratios vs its first Treatment (in network order), with their
    within-study covariance."""

    def __init__(self, study: BinaryStudy, parameters: _BasicParameters) -> None:
        cells = corrected_cells(study)
        ranked = sorted(
            zip(study.arms, cells, strict=True), key=lambda pair: parameters.rank(pair[0].treatment)
        )
        self.study_id = study.study_id
        self.treatments = tuple(arm.treatment for arm, _ in ranked)
        log_odds = np.array([math.log(events / non_events) for _, (events, non_events) in ranked])
        variances = np.array([1 / events + 1 / non_events for _, (events, non_events) in ranked])
        self.estimates: FloatArray = log_odds[1:] - log_odds[0]
        self.covariance: FloatArray = np.diag(variances[1:]) + variances[0]

    def data(self, design: FloatArray) -> StudyData:
        return StudyData(self.estimates, self.covariance, design)


def fit_stata_reml(network: BinaryNetwork, effects: Effects) -> NetworkFit:
    pooled = pooled_network(network)
    treatments = pooled.treatments
    parameters = _BasicParameters(treatments)
    studies = [_StudyContrasts(study, parameters) for study in pooled.studies]

    def fitter(data: Sequence[StudyData]) -> MvmetaFit:
        return fit_mvmeta(data, tau2=0.0 if effects == "common" else None)

    consistency = [s.data(parameters.rows(s.treatments)) for s in studies]
    fitted = fitter(consistency)
    common = fit_mvmeta(consistency, tau2=0.0)
    # Reported for both effects models, as the netmeta style does.
    tau2 = fitted.tau2 if effects == "random" else fit_mvmeta(consistency).tau2

    def effect(treatment: str, versus: str) -> tuple[float, float]:
        return _estimate(fitted, parameters.contrast(treatment, versus))

    return NetworkFit(
        reference=pooled.reference,
        effects=relative_effects(effect, treatments),
        league=league(effect, treatments),
        ranking=p_scores(treatments, effect, network.better),
        node_splits=_side_splits(studies, parameters, fitter),
        tau2=tau2,
        diagnostics=FrequentistDiagnostics(
            q=common.q,
            df=common.df,
            i2=i2(common.q, common.df),
            design_by_treatment=_design_by_treatment_test(studies, parameters, fitter),
        ),
        not_pooled=pooled.not_pooled,
    )


def _estimate(fit: MvmetaFit, weights: FloatArray) -> tuple[float, float]:
    """w'β̂ and its variance."""
    return float(weights @ fit.coefficients), float(weights @ fit.covariance @ weights)


def _side_splits(
    studies: Sequence[_StudyContrasts], parameters: _BasicParameters, fitter: Fitter
) -> tuple[NodeSplit, ...]:
    """`network sidesplit all`, symmetric: for each side with direct evidence, studies
    containing both Treatments get an extra parameter ω, shared as +ω/2 on `treatment`
    and -ω/2 on `versus`. Then indirect = the side's basic contrast, direct = indirect + ω.

    A side is split only if ω is identifiable, i.e. there is indirect evidence on it.
    """
    splits = []
    for versus, treatment in combinations(parameters.treatments, 2):
        direct_ids = {s.study_id for s in studies if {versus, treatment} <= set(s.treatments)}
        if not direct_ids:
            continue
        data = []
        for study in studies:
            omega = np.zeros((len(study.treatments) - 1, 1))
            if study.study_id in direct_ids:
                shift = [_shift(t, treatment, versus) for t in study.treatments]
                omega[:, 0] = np.array(shift[1:]) - shift[0]
            data.append(study.data(np.hstack([parameters.rows(study.treatments), omega])))
        if not identifiable(data):
            continue
        fit = fitter(data)
        indirect_weights = parameters.contrast(treatment, versus, size=parameters.count + 1)
        omega_weights = np.zeros(parameters.count + 1)
        omega_weights[-1] = 1.0
        omega_estimate, omega_variance = _estimate(fit, omega_weights)
        splits.append(
            NodeSplit(
                treatment=treatment,
                versus=versus,
                direct=_interval(*_estimate(fit, indirect_weights + omega_weights)),
                indirect=_interval(*_estimate(fit, indirect_weights)),
                p_value=math.erfc(abs(omega_estimate) / math.sqrt(2 * omega_variance)),
            )
        )
    return tuple(splits)


def _shift(treatment_in_study: str, treatment: str, versus: str) -> float:
    """How much of ω a Treatment of a direct study carries."""
    if treatment_in_study == treatment:
        return 0.5
    return -0.5 if treatment_in_study == versus else 0.0


def _interval(estimate: float, variance: float) -> LogInterval:
    return LogInterval(estimate, *wald_interval(estimate, variance))


def _design_by_treatment_test(
    studies: Sequence[_StudyContrasts], parameters: _BasicParameters, fitter: Fitter
) -> GlobalInconsistencyTest | None:
    """`network meta inconsistency`: every design (set of Treatments compared) gets its own
    contrasts vs its first Treatment, with one common τ². The Wald test asks whether those
    design contrasts are consistent, i.e. explained by one effect per Treatment.

    The Wald statistic does not depend on how the inconsistency terms are parameterised,
    so it is min over β of (μ̂ - Zβ)' Cov(μ̂)⁻¹ (μ̂ - Zβ), where Z maps the basic
    parameters to the design contrasts μ.
    """
    columns: dict[tuple[str, ...], int] = {}
    for study in studies:
        if study.treatments not in columns:
            columns[study.treatments] = sum(len(d) - 1 for d in columns)
    design_parameters = sum(len(d) - 1 for d in columns)
    df = design_parameters - parameters.count
    if df <= 0:
        return None

    data = []
    for study in studies:
        rows = np.zeros((len(study.treatments) - 1, design_parameters))
        start = columns[study.treatments]
        rows[:, start : start + len(study.treatments) - 1] = np.eye(len(study.treatments) - 1)
        data.append(study.data(rows))
    fit = fitter(data)

    consistency = np.vstack([parameters.rows(design) for design in columns])
    weight = np.linalg.inv(fit.covariance)
    beta = np.linalg.solve(
        consistency.T @ weight @ consistency, consistency.T @ weight @ fit.coefficients
    )
    residual = fit.coefficients - consistency @ beta
    statistic = float(residual @ weight @ residual)
    return GlobalInconsistencyTest(q=statistic, df=df, p_value=float(chi2.sf(statistic, df)))
