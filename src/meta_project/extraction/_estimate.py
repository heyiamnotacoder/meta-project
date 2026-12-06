"""A reported effect estimate on the Outcome's analysis scale (ADR-0022).

A crossover trial's paired estimate, or a cluster trial's cluster-adjusted one, comes as
the source gives it: an odds ratio or a difference, with its 95% confidence interval or
standard error. The model copies them; the arithmetic is here (Cochrane Handbook 6.3.1: a
difference's SE is its 95% CI's width over 3.92, a ratio's the same on the log scale).
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, get_args

from meta_project.evidence import EffectMeasure

EstimateMeasure = Literal["odds_ratio", "mean_difference", "standardised_mean_difference", "other"]
ESTIMATE_MEASURES: tuple[EstimateMeasure, ...] = get_args(EstimateMeasure)

_MEASURE: dict[EffectMeasure, EstimateMeasure] = {
    "OR": "odds_ratio",
    "MD": "mean_difference",
    "SMD": "standardised_mean_difference",
}
_NAME: dict[EstimateMeasure, str] = {
    "odds_ratio": "odds ratio",
    "mean_difference": "mean difference",
    "standardised_mean_difference": "standardised mean difference",
    "other": "another measure",
}
_CI95_WIDTH = 2 * 1.96


@dataclass(frozen=True)
class ReportedContrast:
    """An effect estimate a study reports for `treatment` vs `versus`, on the Outcome's
    analysis scale (log odds ratio, MD or SMD), with its standard error."""

    treatment: str | None
    """The Treatment it is the effect of, or None when it isn't in the network."""
    versus: str | None
    """The Treatment it is compared with, or None when it isn't in the network."""
    measure: EffectMeasure
    estimate: float
    standard_error: float
    as_reported: str
    """The estimate as the source gives it, e.g. "odds ratio 4.1 (95% CI 1.9 to 8.8)"."""


@dataclass(frozen=True)
class UnusableEstimate:
    """A reported estimate that can't be used, and why: a clause such as "it is a risk
    ratio, not an odds ratio"."""

    reason: str


@dataclass(frozen=True)
class ReportedEstimate:
    """An effect estimate of `treatment` vs `versus` as the source reports it: an odds
    ratio above 1, or a positive difference, favours higher values on `treatment`."""

    treatment: str | None
    versus: str | None
    measure: EstimateMeasure
    value: float
    ci_lower: float | None
    ci_upper: float | None
    standard_error: float | None


def on_analysis_scale(
    estimate: ReportedEstimate, measure: EffectMeasure
) -> ReportedContrast | UnusableEstimate:
    """`estimate` as a log odds ratio, MD or SMD with its standard error, or why the
    Outcome can't take it. An odds ratio needs its CI; a difference takes its standard
    error when given, else its CI."""
    if estimate.measure != _MEASURE[measure]:
        if measure == "OR":
            return UnusableEstimate(f"it is {_article(estimate.measure)}, not an odds ratio")
        return UnusableEstimate(
            f"it is {_article(estimate.measure)}, and the Outcome pools {_NAME[_MEASURE[measure]]}s"
        )
    numbers = (estimate.value, estimate.ci_lower, estimate.ci_upper, estimate.standard_error)
    if not all(math.isfinite(x) for x in numbers if x is not None):
        return UnusableEstimate("its numbers are not all finite")
    if measure == "OR":
        if estimate.value <= 0 or (estimate.ci_lower is not None and estimate.ci_lower <= 0):
            return UnusableEstimate("an odds ratio and its CI must be above 0")
        return _from_ci(estimate, measure, math.log, "it has no 95% confidence interval")
    if estimate.standard_error is not None:
        if estimate.standard_error <= 0:
            return UnusableEstimate("its standard error must be above 0")
        return ReportedContrast(
            estimate.treatment,
            estimate.versus,
            measure,
            estimate.value,
            estimate.standard_error,
            f"{_shown(estimate)} (SE {estimate.standard_error:g})",
        )
    return _from_ci(
        estimate,
        measure,
        lambda x: x,
        "it has neither a standard error nor a 95% confidence interval",
    )


def _from_ci(
    estimate: ReportedEstimate,
    measure: EffectMeasure,
    scale: Callable[[float], float],
    missing: str,
) -> ReportedContrast | UnusableEstimate:
    """The estimate on `scale`, its standard error its 95% CI's width there over 3.92."""
    if estimate.ci_lower is None or estimate.ci_upper is None:
        return UnusableEstimate(missing)
    lower, upper = estimate.ci_lower, estimate.ci_upper
    if not lower <= estimate.value <= upper or lower == upper:
        return UnusableEstimate("its confidence interval does not hold it")
    return ReportedContrast(
        estimate.treatment,
        estimate.versus,
        measure,
        scale(estimate.value),
        (scale(upper) - scale(lower)) / _CI95_WIDTH,
        f"{_shown(estimate)} (95% CI {lower:g} to {upper:g})",
    )


def _shown(estimate: ReportedEstimate) -> str:
    return f"{_NAME[estimate.measure]} {estimate.value:g}"


def _article(measure: EstimateMeasure) -> str:
    name = _NAME[measure]
    return name if measure == "other" else f"{'an' if name[0] in 'aeiou' else 'a'} {name}"
