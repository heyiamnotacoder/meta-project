"""Standardised mean differences: the pieces every engine shares.

Every engine divides differences in means by one SD pooled over all of a study's arms, so
a multi-arm study's contrasts stay consistent with one another. They differ in the rest,
each as its Seed's software does (ADR-0014):

- `netmeta` style (R `meta::pairwise`, since netmeta 2.0): Cohen's d, with
  Var(d) = 1/n₁ + 1/n₂ + d² / (2 N), N the study's total sample size (Crippa & Orsini
  2016, equations 4 and 5).
- Stata-REML style (`network setup`): Hedges' g = J(df) · d, with
  Var(g) = 1/n₁ + 1/n₂ + K(df) · g² (White & Thomas 2005, equations 9 and 14).
- Bayesian (`gemtc`'s normal likelihood with its `smd` link): Hedges' g with the
  approximate J, fitted from the arms' means rather than from contrasts (ADR-0018).
"""

import math
from collections.abc import Sequence


def pooled_sd(sds: Sequence[float], totals: Sequence[float]) -> tuple[float, float]:
    """The SD pooled over arms with these SDs and sizes, and its degrees of freedom
    Σ (n - 1)."""
    df = sum(n - 1 for n in totals)
    return math.sqrt(sum((n - 1) * sd**2 for sd, n in zip(sds, totals, strict=True)) / df), df


def hedges_j(df: float) -> float:
    """J(df), which removes Cohen's d's small-sample bias (exact form)."""
    return math.exp(math.lgamma(df / 2) - 0.5 * math.log(df / 2) - math.lgamma((df - 1) / 2))


def hedges_j_approximate(df: float) -> float:
    """J(df) ≈ 1 - 3 / (4 df - 1), Hedges' approximation, as `gemtc`'s `smd` link uses it."""
    return 1 - 3 / (4 * df - 1)


def hedges_k(df: float) -> float:
    """K(df), the coefficient of g² in Var(g) (exact form)."""
    return 1 - (df - 2) / (df * hedges_j(df) ** 2)
