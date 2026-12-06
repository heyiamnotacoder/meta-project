"""Contrast-level studies as the independent arms they stand for (ADR-0017).

A study's effects vs its baseline arm, e_k with standard errors se_k, whose covariance is the
baseline arm's variance se_b², are exactly the data of independent arms with effects 0 and
e_k and variances se_b² and se_k² - se_b². Every engine that builds contrasts from arm-level
effects and variances can then take a contrast-level study the same way: a pair of arms has
estimate e_j - e_k and variance v_j + v_k, and contrasts sharing an arm share its variance.
"""

from dataclasses import dataclass

from meta_project.stats._types import ContrastStudy


@dataclass(frozen=True)
class ArmEffect:
    """One arm of a contrast-level study: its effect vs the baseline arm, and its own
    variance, on the analysis scale."""

    treatment: str
    effect: float
    variance: float


def independent_arms(study: ContrastStudy) -> tuple[ArmEffect, ...]:
    """The baseline arm first, then the others in the study's order."""
    shared = study.baseline_variance
    return (
        ArmEffect(study.baseline, 0.0, shared),
        *(
            ArmEffect(c.treatment, c.estimate, c.standard_error**2 - shared)
            for c in study.contrasts
        ),
    )
