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


class _Arms:
    """One study's arms in network order, as log odds and their variances."""

    def __init__(self, study: BinaryStudy, order: dict[str, int]) -> None:
        cells = corrected_cells(study)
        ranked = sorted(
            zip(study.arms, cells, strict=True), key=lambda pair: order[pair[0].treatment]
        )
        self.study_id = study.study_id
        self.treatments = tuple(arm.treatment for arm, _ in ranked)
        log_odds = np.array([math.log(events / non_events) for _, (events, non_events) in ranked])
        variances = np.array([1 / events + 1 / non_events for _, (events, non_events) in ranked])
        self.estimates: FloatArray = log_odds[1:] - log_odds[0]
        self.covariance: FloatArray = np.diag(variances[1:]) + variances[0]

    def data(self, design: FloatArray) -> StudyData:
        return StudyData(self.study_id, self.estimates, self.covariance, design)


def fit_stata_reml(network: BinaryNetwork, effects: Effects) -> NetworkFit:
    pooled = pooled_network(network)
    treatments = pooled.treatments
    order = {t: i for i, t in enumerate(treatments)}
    studies = [_Arms(study, order) for study in pooled.studies]

    def fitter(data: Sequence[StudyData]) -> MvmetaFit:
        return fit_mvmeta(data, tau2=0.0 if effects == "common" else None)

    consistency = [s.data(_contrast_rows(s.treatments, order)) for s in studies]
    fitted = fitter(consistency)
    common = fitted if effects == "common" else fit_mvmeta(consistency, tau2=0.0)

    def effect(treatment: str, versus: str) -> tuple[float, float]:
        return _difference(fitted, order[treatment] - 1, order[versus] - 1)

    return NetworkFit(
        reference=pooled.reference,
        effects=relative_effects(effect, treatments),
        league=league(effect, treatments),
        ranking=p_scores(treatments, effect, network.better),
        node_splits=_side_splits(studies, treatments, fitter),
        tau2=fitted.tau2,
        diagnostics=FrequentistDiagnostics(
            q=common.q,
            df=common.df,
            i2=i2(common.q, common.df),
            design_by_treatment=_design_by_treatment_test(studies, treatments, fitter),
        ),
        not_pooled=pooled.not_pooled,
    )


def _contrast_rows(treatments: Sequence[str], order: dict[str, int]) -> FloatArray:
    """Rows mapping the basic parameters (each Treatment vs the reference) to a study's
    contrasts vs its first arm. The reference has no column."""
    rows = np.zeros((len(treatments) - 1, len(order) - 1))
    base = order[treatments[0]]
    for row, treatment in enumerate(treatments[1:]):
        if order[treatment] > 0:
            rows[row, order[treatment] - 1] += 1.0
        if base > 0:
            rows[row, base - 1] -= 1.0
    return rows


def _difference(fit: MvmetaFit, i: int, j: int) -> tuple[float, float]:
    """β_i - β_j and its variance, where index -1 is the reference (fixed at 0)."""
    weights = np.zeros(len(fit.coefficients))
    if i >= 0:
        weights[i] += 1.0
    if j >= 0:
        weights[j] -= 1.0
    return float(weights @ fit.coefficients), float(weights @ fit.covariance @ weights)


def _side_splits(
    studies: Sequence[_Arms], treatments: Sequence[str], fitter: Fitter
) -> tuple[NodeSplit, ...]:
    """`network sidesplit all`, symmetric: for each side with direct evidence, studies
    containing both Treatments get an extra parameter ω, shared as +ω/2 on `treatment`
    and -ω/2 on `versus`. Then indirect = the side's basic contrast, direct = indirect + ω.

    A side is split only if ω is identifiable, i.e. there is indirect evidence on it.
    """
    order = {t: i for i, t in enumerate(treatments)}
    splits = []
    for versus, treatment in combinations(treatments, 2):
        direct_ids = {s.study_id for s in studies if {versus, treatment} <= set(s.treatments)}
        if not direct_ids:
            continue
        data = []
        for study in studies:
            omega = np.zeros((len(study.treatments) - 1, 1))
            if study.study_id in direct_ids:
                shift = [_shift(t, treatment, versus) for t in study.treatments]
                omega[:, 0] = np.array(shift[1:]) - shift[0]
            rows = np.hstack([_contrast_rows(study.treatments, order), omega])
            data.append(study.data(rows))
        if not identifiable(data):
            continue
        fit = fitter(data)
        omega_index = len(fit.coefficients) - 1
        indirect = _difference(fit, order[treatment] - 1, order[versus] - 1)
        weights = np.zeros(len(fit.coefficients))
        if order[treatment] > 0:
            weights[order[treatment] - 1] += 1.0
        if order[versus] > 0:
            weights[order[versus] - 1] -= 1.0
        weights[omega_index] = 1.0
        direct = (float(weights @ fit.coefficients), float(weights @ fit.covariance @ weights))
        omega_z = fit.coefficients[omega_index] / math.sqrt(fit.covariance[-1, -1])
        splits.append(
            NodeSplit(
                treatment=treatment,
                versus=versus,
                direct=_interval(*direct),
                indirect=_interval(*indirect),
                p_value=math.erfc(abs(float(omega_z)) / math.sqrt(2)),
            )
        )
    return tuple(splits)


def _shift(arm: str, treatment: str, versus: str) -> float:
    return 0.5 if arm == treatment else -0.5 if arm == versus else 0.0


def _interval(estimate: float, variance: float) -> LogInterval:
    return LogInterval(estimate, *wald_interval(estimate, variance))


def _design_by_treatment_test(
    studies: Sequence[_Arms], treatments: Sequence[str], fitter: Fitter
) -> GlobalInconsistencyTest | None:
    """`network meta inconsistency`: every design (set of Treatments compared) gets its own
    contrasts vs its first Treatment, with one common τ². The Wald test asks whether those
    design contrasts are consistent, i.e. explained by one effect per Treatment.

    The Wald statistic does not depend on how the inconsistency terms are parameterised,
    so it is min over β of (μ̂ - Zβ)' Cov(μ̂)⁻¹ (μ̂ - Zβ), where Z maps the basic
    parameters to the design contrasts μ.
    """
    order = {t: i for i, t in enumerate(treatments)}
    columns: dict[tuple[str, ...], int] = {}
    for study in studies:
        if study.treatments not in columns:
            columns[study.treatments] = sum(len(d) - 1 for d in columns)
    parameters = sum(len(d) - 1 for d in columns)
    df = parameters - (len(treatments) - 1)
    if df <= 0:
        return None

    data = []
    for study in studies:
        rows = np.zeros((len(study.treatments) - 1, parameters))
        start = columns[study.treatments]
        rows[:, start : start + len(study.treatments) - 1] = np.eye(len(study.treatments) - 1)
        data.append(study.data(rows))
    fit = fitter(data)

    consistency = np.vstack([_contrast_rows(design, order) for design in columns])
    weight = np.linalg.inv(fit.covariance)
    beta = np.linalg.solve(
        consistency.T @ weight @ consistency, consistency.T @ weight @ fit.coefficients
    )
    residual = fit.coefficients - consistency @ beta
    statistic = float(residual @ weight @ residual)
    return GlobalInconsistencyTest(q=statistic, df=df, p_value=float(chi2.sf(statistic, df)))
