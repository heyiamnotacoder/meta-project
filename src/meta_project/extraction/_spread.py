"""A continuous arm's SD from the spread its source reports (Cochrane Handbook 6.5.2.2).

Trials often give the standard error of each arm's mean, or its 95% confidence interval,
instead of the SD. The model copies whichever the source gives, and the SD is worked out
here, by the Handbook's formulas, so no arithmetic is left to the model (ADR-0016).
"""

import math
from dataclasses import dataclass
from typing import Literal

from scipy import stats

SdSource = Literal["sd", "se", "ci95"]
"""Where an arm's SD came from: given as such, or derived from the standard error or the
95% confidence interval of its mean."""

T_DISTRIBUTION_BELOW = 60
"""An arm with fewer participants has its CI's width divided by the t distribution's
quantile rather than 1.96 (the Handbook's "say, less than 60 in each group")."""


@dataclass(frozen=True)
class ReportedSpread:
    """What the source gives for the spread of one arm's mean; None for what it doesn't."""

    sd: float | None
    se: float | None
    ci_lower: float | None
    ci_upper: float | None


def sd_from(
    spread: ReportedSpread, mean: float, total: int, t_below: int = T_DISTRIBUTION_BELOW
) -> tuple[float, SdSource]:
    """The SD of an arm with mean `mean`, and where it came from: the SD when given, else
    the standard error, else the 95% CI. Raises `ValueError` when none of them gives a
    usable SD, or the CI does not hold the mean. `t_below` is the arm size below which a
    CI is read with the t distribution; a Seed that used 1.96 throughout passes 0."""
    if total < 2:
        raise ValueError(f"an SD needs two participants, got {total}")
    if spread.sd is not None:
        return spread.sd, "sd"
    if spread.se is not None:
        return spread.se * math.sqrt(total), "se"
    lower, upper = spread.ci_lower, spread.ci_upper
    if lower is not None and upper is not None:
        if not lower < mean < upper:
            raise ValueError(f"the 95% CI {lower} to {upper} does not hold the mean {mean}")
        quantile = float(stats.t.ppf(0.975, total - 1)) if total < t_below else 1.96
        return math.sqrt(total) * (upper - lower) / (2 * quantile), "ci95"
    raise ValueError("no SD, standard error or 95% CI of the mean")


def describe_derived(source: SdSource, arms: list[str]) -> str:
    """One clause on which arms' SDs were derived, for the study's provenance."""
    match source:
        case "se":
            from_what = "the standard error"
        case "ci95":
            from_what = "the 95% CI of the mean"
        case "sd":
            raise ValueError("a given SD is not derived")
    return f"SD derived from {from_what} for {', '.join(arms)} (Cochrane Handbook 6.5.2.2)"
