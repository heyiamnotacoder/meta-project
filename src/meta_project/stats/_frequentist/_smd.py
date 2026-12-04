"""Standardised mean differences: the pieces both frequentist styles share.

Both divide differences in means by one SD pooled over all of a study's arms, so a
multi-arm study's contrasts stay consistent with one another. They differ in the rest,
each as its Seed's software does:

- `netmeta` style (R `meta::pairwise`, since netmeta 2.0): Cohen's d, with
  Var(d) = 1/n₁ + 1/n₂ + d² / (2 N), N the study's total sample size (Crippa & Orsini
  2016, equations 4 and 5).
- Stata-REML style (`network setup`): Hedges' g = J(df) · d, with
  Var(g) = 1/n₁ + 1/n₂ + K(df) · g² (White & Thomas 2005, equations 9 and 14).
"""

import math
from collections.abc import Sequence

from meta_project.stats._types import ContinuousArm


def pooled_sd(arms: Sequence[ContinuousArm]) -> tuple[float, int]:
    """The SD pooled over `arms`, and its degrees of freedom Σ (n - 1)."""
    df = sum(arm.total - 1 for arm in arms)
    return math.sqrt(sum((arm.total - 1) * arm.sd**2 for arm in arms) / df), df


def hedges_j(df: float) -> float:
    """J(df), which removes Cohen's d's small-sample bias (exact form)."""
    return math.exp(math.lgamma(df / 2) - 0.5 * math.log(df / 2) - math.lgamma((df - 1) / 2))


def hedges_k(df: float) -> float:
    """K(df), the coefficient of g² in Var(g) (exact form)."""
    return 1 - (df - 2) / (df * hedges_j(df) ** 2)
