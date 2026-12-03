"""Normal-approximation (Wald) 95% intervals, as `netmeta` reports them."""

import math

Z_975 = 1.959963984540054


def wald_interval(estimate: float, variance: float) -> tuple[float, float]:
    """(lower, upper) of the 95% interval around `estimate`."""
    half_width = Z_975 * math.sqrt(variance)
    return estimate - half_width, estimate + half_width
