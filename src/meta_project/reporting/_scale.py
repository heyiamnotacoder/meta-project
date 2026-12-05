"""From `stats`' analysis scale to the scale readers see."""

import math

from meta_project.evidence import EffectMeasure


def shown(measure: EffectMeasure, value: float) -> float:
    """Odds ratios back from the log scale (no effect at 1); mean and standardised mean
    differences as they are (no effect at 0)."""
    return math.exp(value) if measure == "OR" else value
