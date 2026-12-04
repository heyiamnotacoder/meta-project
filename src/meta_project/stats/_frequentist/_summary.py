"""The parts of a `NetworkFit` that both frequentist styles derive the same way from their
network estimates: effects vs the reference, the league table, and I²."""

import math
from collections.abc import Callable, Sequence

from meta_project.stats._frequentist._wald import wald_interval
from meta_project.stats._types import Comparison, RelativeEffect

EffectFn = Callable[[str, str], tuple[float, float]]
"""(treatment, versus) -> (network estimate on the analysis scale, its variance)."""


def relative_effects(effect: EffectFn, treatments: Sequence[str]) -> tuple[RelativeEffect, ...]:
    """Each Treatment after the first (the reference) vs the reference."""
    reference = treatments[0]
    out = []
    for treatment in treatments[1:]:
        estimate, variance = effect(treatment, reference)
        lower, upper = wald_interval(estimate, variance)
        out.append(
            RelativeEffect(
                treatment=treatment,
                estimate=estimate,
                standard_error=math.sqrt(variance),
                lower=lower,
                upper=upper,
            )
        )
    return tuple(out)


def league(effect: EffectFn, treatments: Sequence[str]) -> tuple[Comparison, ...]:
    """Every ordered pair of Treatments."""
    out = []
    for treatment in treatments:
        for versus in treatments:
            if treatment == versus:
                continue
            estimate, variance = effect(treatment, versus)
            lower, upper = wald_interval(estimate, variance)
            out.append(
                Comparison(
                    treatment=treatment,
                    versus=versus,
                    estimate=estimate,
                    lower=lower,
                    upper=upper,
                )
            )
    return tuple(out)


def i2(q: float, df: int) -> float | None:
    """I² from Cochran's Q and its df, from 0 to 1; None when df is 0."""
    if df <= 0:
        return None
    return max(0.0, (q - df) / q) if q > 0 else 0.0
