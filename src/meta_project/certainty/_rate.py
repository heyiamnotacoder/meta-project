"""The certainty rules, one function per domain (ADR-0012).

Everything is on the log odds ratio scale. The range of equivalence is ±log(1.25): an odds
ratio from 0.8 to 1.25 is too small a difference to matter to patients.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.stats import t as student_t

from meta_project.evidence import RoB1Level, RoB2Level
from meta_project.stats import (
    Comparison,
    ComparisonEvidence,
    Interval,
    NetworkFit,
    StudyEstimate,
    global_inconsistency_test,
)

RANGE_OF_EQUIVALENCE = math.log(1.25)
"""Half-width of the range of equivalence on the log OR scale (OR 0.8 to 1.25)."""
_Z = 1.959963984540054
"""The normal quantile of a 95% interval."""
SMALL_STUDY_MIN_STUDIES = 10
SMALL_STUDY_P = 0.10
INCOHERENCE_P = 0.10
GLOBAL_MAJOR_P = 0.05

Concern = Literal["no-concerns", "some-concerns", "major-concerns", "not-assessed"]
CertaintyLevel = Literal["high", "moderate", "low", "very-low"]
_LEVELS: tuple[CertaintyLevel, ...] = ("high", "moderate", "low", "very-low")
_DOWNGRADE: dict[Concern, int] = {
    "no-concerns": 0,
    "some-concerns": 1,
    "major-concerns": 2,
    "not-assessed": 0,
}
RoBLevel = RoB2Level | RoB1Level
"""A study's overall risk of bias, by RoB 2 or a Seed's RoB 1."""

_ROB_SCORE: dict[RoBLevel, int] = {"low": -1, "some-concerns": 0, "unclear": 0, "high": 1}
"""An unclear RoB 1 counts as some concerns (the Maintainer's decision for the systemic
Seed, ADR-0012)."""


@dataclass(frozen=True)
class DomainRating:
    concern: Concern
    """`not-assessed` stops the overall rating for within-study bias (a study has no RoB
    Judgement yet), but takes nothing off for reporting bias (too few studies to test)."""
    reason: str
    """One sentence for the reader on why."""


@dataclass(frozen=True)
class ComparisonCertainty:
    """The certainty of one network estimate, `treatment` vs `versus`."""

    treatment: str
    versus: str
    within_study_bias: DomainRating
    reporting_bias: DomainRating
    """Small-study effects; not assessed with fewer than ten direct studies."""
    imprecision: DomainRating
    heterogeneity: DomainRating
    incoherence: DomainRating
    level: CertaintyLevel | None
    """None when a contributing study has no RoB judgement yet, so it can't be rated."""


def rate_certainty(
    fit: NetworkFit,
    evidence: Sequence[ComparisonEvidence],
    rob: Mapping[str, RoBLevel],
) -> tuple[ComparisonCertainty, ...]:
    """Rate each comparison in `evidence` (from `stats.comparison_evidence` on the network
    that `fit` was fitted to). `rob` holds each assessed study's overall risk of bias;
    a study missing from it has not been assessed."""
    league = {(c.treatment, c.versus): c for c in fit.league}
    return tuple(_rate(fit, league[(e.treatment, e.versus)], e, rob) for e in evidence)


def _rate(
    fit: NetworkFit,
    comparison: Comparison,
    evidence: ComparisonEvidence,
    rob: Mapping[str, RoBLevel],
) -> ComparisonCertainty:
    within = _within_study_bias(evidence.contributions, rob)
    reporting = _reporting_bias(evidence.direct)
    imprecision = _imprecision(comparison)
    heterogeneity = _heterogeneity(comparison, fit.tau2)
    incoherence = _incoherence(fit, comparison)
    level: CertaintyLevel | None = None
    if within.concern != "not-assessed":
        overlapping = sum(_DOWNGRADE[d.concern] for d in (imprecision, heterogeneity, incoherence))
        # CINeMA: these three overlap, so together they take off at most two levels.
        steps = _DOWNGRADE[within.concern] + _DOWNGRADE[reporting.concern] + min(2, overlapping)
        level = _LEVELS[min(steps, len(_LEVELS) - 1)]
    return ComparisonCertainty(
        treatment=comparison.treatment,
        versus=comparison.versus,
        within_study_bias=within,
        reporting_bias=reporting,
        imprecision=imprecision,
        heterogeneity=heterogeneity,
        incoherence=incoherence,
        level=level,
    )


def _within_study_bias(
    contributions: Mapping[str, float], rob: Mapping[str, RoBLevel]
) -> DomainRating:
    """CINeMA's average RoB: the contribution-weighted mean of -1 (low), 0 (some concerns)
    and +1 (high), rounded to the nearest level."""
    unassessed = sorted(s for s in contributions if s not in rob)
    if unassessed:
        return DomainRating(
            "not-assessed", f"Not rated until every study is assessed ({', '.join(unassessed)})."
        )
    share: dict[RoBLevel, float] = {"low": 0.0, "some-concerns": 0.0, "unclear": 0.0, "high": 0.0}
    for study_id, weight in contributions.items():
        share[rob[study_id]] += weight
    score = sum(_ROB_SCORE[level] * weight for level, weight in share.items())
    unclear = f", {_percent(share['unclear'])} at unclear risk" if share["unclear"] else ""
    reason = (
        f"{_percent(share['low'])} of the evidence is from studies at low risk of bias, "
        f"{_percent(share['some-concerns'])} with some concerns{unclear} and "
        f"{_percent(share['high'])} at high risk."
    )
    if score < -0.5:
        return DomainRating("no-concerns", reason)
    if score > 0.5:
        return DomainRating("major-concerns", reason)
    return DomainRating("some-concerns", reason)


def _reporting_bias(direct: Sequence[StudyEstimate]) -> DomainRating:
    """Egger's regression test, when at least ten studies compare the two directly."""
    k = len(direct)
    if k < SMALL_STUDY_MIN_STUDIES:
        return DomainRating(
            "not-assessed",
            f"Small-study effects are tested only with {SMALL_STUDY_MIN_STUDIES} or more "
            f"direct studies; there {'is' if k == 1 else 'are'} {k}.",
        )
    p_value = _egger_p_value(direct)
    if p_value < SMALL_STUDY_P:
        return DomainRating(
            "some-concerns",
            f"Small studies show different effects from large ones (Egger p = {p_value:.2f}).",
        )
    return DomainRating(
        "no-concerns", f"No sign of small-study effects (Egger p = {p_value:.2f}, {k} studies)."
    )


def _egger_p_value(direct: Sequence[StudyEstimate]) -> float:
    """Two-sided p-value for the intercept of z = a + b x precision (Egger 1997)."""
    precision = np.array([1 / d.standard_error for d in direct])
    z = np.array([d.estimate / d.standard_error for d in direct])
    design = np.column_stack([np.ones_like(precision), precision])
    coefficients, *_ = np.linalg.lstsq(design, z, rcond=None)
    residuals = z - design @ coefficients
    df = len(direct) - 2
    sigma2 = float(residuals @ residuals) / df
    intercept_se = math.sqrt(sigma2 * float(np.linalg.inv(design.T @ design)[0, 0]))
    if intercept_se == 0:
        return 0.0 if coefficients[0] != 0 else 1.0
    t_value = float(coefficients[0]) / intercept_se
    return float(2 * student_t.sf(abs(t_value), df))


def _imprecision(comparison: Comparison) -> DomainRating:
    delta = RANGE_OF_EQUIVALENCE
    lower, upper = comparison.lower, comparison.upper
    if lower > 0 or upper < 0:
        return DomainRating("no-concerns", "The interval is all on one side of no effect.")
    if -delta <= lower and upper <= delta:
        return DomainRating(
            "no-concerns",
            "The interval is inside the range of equivalence (odds ratio 0.8 to 1.25).",
        )
    beyond = lower < -delta if comparison.estimate >= 0 else upper > delta
    if beyond:
        return DomainRating(
            "major-concerns",
            "The interval includes important effects in both directions.",
        )
    return DomainRating(
        "some-concerns",
        "The interval includes no effect, but not an important effect in the other direction.",
    )


def _heterogeneity(comparison: Comparison, tau2: float) -> DomainRating:
    """Does the 95% prediction interval cross more boundaries of the range than the CI?"""
    se = (comparison.upper - comparison.lower) / (2 * _Z)
    spread = _Z * math.sqrt(se**2 + tau2)
    predicted = (comparison.estimate - spread, comparison.estimate + spread)
    extra = _crossings(*predicted) - _crossings(comparison.lower, comparison.upper)
    odds = f"prediction interval {math.exp(predicted[0]):.2f} to {math.exp(predicted[1]):.2f}"
    if extra <= 0:
        return DomainRating(
            "no-concerns", f"Heterogeneity does not change the conclusion ({odds})."
        )
    if extra == 1:
        return DomainRating(
            "some-concerns", f"Heterogeneity could change the conclusion somewhat ({odds})."
        )
    return DomainRating("major-concerns", f"Heterogeneity could reverse the conclusion ({odds}).")


def _crossings(lower: float, upper: float) -> int:
    return sum(lower < b < upper for b in (-RANGE_OF_EQUIVALENCE, RANGE_OF_EQUIVALENCE))


def _incoherence(fit: NetworkFit, comparison: Comparison) -> DomainRating:
    pair = {comparison.treatment, comparison.versus}
    split = next((s for s in fit.node_splits if {s.treatment, s.versus} == pair), None)
    if split is not None:
        if split.p_value > INCOHERENCE_P:
            return DomainRating(
                "no-concerns",
                f"Direct and indirect evidence agree (node-split p = {split.p_value:.2f}).",
            )
        differ = len(_regions(split.direct) ^ _regions(split.indirect))
        concern: Concern = (
            "no-concerns" if differ == 0 else "some-concerns" if differ == 1 else "major-concerns"
        )
        return DomainRating(
            concern,
            f"Direct and indirect evidence may disagree (node-split p = {split.p_value:.2f}); "
            + (
                "they lead to the same conclusion."
                if differ == 0
                else "they lead to different conclusions."
            ),
        )
    test = global_inconsistency_test(fit)
    if test is None:
        return DomainRating(
            "major-concerns",
            "Consistency cannot be checked: the network has no closed loop.",
        )
    p_value = test.p_value
    reason = f"Only direct or only indirect evidence; network-wide test p = {p_value:.2f}."
    if p_value < GLOBAL_MAJOR_P:
        return DomainRating("major-concerns", reason)
    if p_value <= INCOHERENCE_P:
        return DomainRating("some-concerns", reason)
    return DomainRating("no-concerns", reason)


def _regions(interval: Interval) -> set[str]:
    """Which parts of the scale the interval covers: below, inside or above the range."""
    delta = RANGE_OF_EQUIVALENCE
    regions = set()
    if interval.lower < -delta:
        regions.add("below")
    if interval.lower <= delta and interval.upper >= -delta:
        regions.add("inside")
    if interval.upper > delta:
        regions.add("above")
    return regions


def _percent(share: float) -> str:
    return f"{round(share * 100)}%"
