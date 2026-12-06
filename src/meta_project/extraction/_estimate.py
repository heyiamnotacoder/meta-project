"""A reported effect estimate on the Outcome's analysis scale (ADR-0020).

A crossover trial's paired estimate, or a cluster trial's cluster-adjusted one, comes as
the source gives it: an odds ratio or a difference, with its 95% confidence interval or
standard error. The model copies them; the arithmetic is here (Cochrane Handbook 6.3.1: a
difference's SE is its 95% CI's width over 3.92, a ratio's the same on the log scale).
"""

import math
from dataclasses import dataclass
from typing import Literal, get_args

from meta_project.evidence import EffectMeasure
from meta_project.extraction._design_rules import ReportedContrast, UnusableEstimate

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
    shown = f"{_NAME[estimate.measure]} {estimate.value:g}"
    ci = _ci(estimate)
    if measure == "OR":
        if estimate.value <= 0 or (ci is not None and ci[0] <= 0):
            return UnusableEstimate("an odds ratio and its CI must be above 0")
        if ci is None:
            return UnusableEstimate("it has no 95% confidence interval")
        if not ci[0] <= estimate.value <= ci[1] or ci[0] == ci[1]:
            return UnusableEstimate("its confidence interval does not hold it")
        log_width = math.log(ci[1]) - math.log(ci[0])
        return _contrast(
            estimate,
            measure,
            math.log(estimate.value),
            log_width / _CI95_WIDTH,
            f"{shown} (95% CI {ci[0]:g} to {ci[1]:g})",
        )
    if estimate.standard_error is not None:
        if not (math.isfinite(estimate.standard_error) and estimate.standard_error > 0):
            return UnusableEstimate("its standard error must be above 0")
        return _contrast(
            estimate,
            measure,
            estimate.value,
            estimate.standard_error,
            f"{shown} (SE {estimate.standard_error:g})",
        )
    if ci is None:
        return UnusableEstimate("it has neither a standard error nor a 95% confidence interval")
    if not ci[0] <= estimate.value <= ci[1] or ci[0] == ci[1]:
        return UnusableEstimate("its confidence interval does not hold it")
    return _contrast(
        estimate,
        measure,
        estimate.value,
        (ci[1] - ci[0]) / _CI95_WIDTH,
        f"{shown} (95% CI {ci[0]:g} to {ci[1]:g})",
    )


def _ci(estimate: ReportedEstimate) -> tuple[float, float] | None:
    if estimate.ci_lower is None or estimate.ci_upper is None:
        return None
    return estimate.ci_lower, estimate.ci_upper


def _contrast(
    estimate: ReportedEstimate,
    measure: EffectMeasure,
    value: float,
    standard_error: float,
    as_reported: str,
) -> ReportedContrast:
    return ReportedContrast(
        estimate.treatment, estimate.versus, measure, value, standard_error, as_reported
    )


def _article(measure: EstimateMeasure) -> str:
    name = _NAME[measure]
    return name if measure == "other" else f"{'an' if name[0] in 'aeiou' else 'a'} {name}"
