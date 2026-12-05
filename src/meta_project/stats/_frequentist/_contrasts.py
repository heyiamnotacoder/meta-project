"""Study data to within-study contrasts, as R `netmeta` takes them: every pair of arms in a
study becomes one contrast with its own variance.

Arm-level data, as `netmeta::pairwise` makes them:

- OR: log odds ratio; 0.5 added to every cell of a study with a zero cell.
- MD: difference in means, variance sd₁²/n₁ + sd₂²/n₂ (`meta::metacont`).
- SMD: Cohen's d with the SD pooled over all of the study's arms and a variance that
  uses the study's total sample size (`meta::pairwise` since netmeta 2.0; see `_smd`).

Contrast-level data (ADR-0017): the reported estimates as they are (TE/seTE); a pair of
non-baseline arms j, k gets e_j - e_k with variance se_j² + se_k² - 2 se_b².
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations

from meta_project.stats._contrast_level import ArmEffect, independent_arms
from meta_project.stats._frequentist._smd import pooled_sd
from meta_project.stats._network import PooledNetwork, pooled_network
from meta_project.stats._types import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    ContinuousArm,
    ContinuousMeasure,
    ContinuousNetwork,
    ContinuousStudy,
    ContrastStudy,
    Network,
    NotPooled,
    NotPooledReason,
)

CONTINUITY_CORRECTION = 0.5
"""Added to every cell of a study that has a zero cell."""


@dataclass(frozen=True)
class Contrast:
    """One within-study comparison: `treatment` vs `versus` on the analysis scale, and its
    variance."""

    study_id: str
    treatment: str
    versus: str
    estimate: float
    variance: float


@dataclass(frozen=True)
class PairwiseNetwork:
    """The poolable part of a network as pairwise contrasts, grouped by study."""

    reference: str
    treatments: tuple[str, ...]
    """Reference first, then sorted by id."""
    contrasts: tuple[Contrast, ...]
    not_pooled: tuple[NotPooled, ...]


def pairwise(network: Network, *, drop_inestimable: bool = True) -> PairwiseNetwork:
    """Every poolable study's pairwise contrasts on the network's effect measure. With
    `drop_inestimable`, binary studies `netmeta` can't estimate (`no_events_rule`) are not
    pooled; without it, they are kept with their continuity correction."""
    match network:
        case BinaryNetwork():
            rule = no_events_rule if drop_inestimable else None
            return _pairwise(pooled_network(network, engine_rule=rule), _odds_ratios)
        case ContinuousNetwork(measure=measure):
            return _pairwise(pooled_network(network), lambda s: _differences(s, measure))


def _pairwise[S: (BinaryStudy, ContinuousStudy)](
    pooled: PooledNetwork[S | ContrastStudy], arm_level: Callable[[S], tuple[Contrast, ...]]
) -> PairwiseNetwork:
    def contrasts(study: S | ContrastStudy) -> tuple[Contrast, ...]:
        if isinstance(study, ContrastStudy):
            return _reported_pairs(study)
        return arm_level(study)

    return PairwiseNetwork(
        reference=pooled.reference,
        treatments=pooled.treatments,
        contrasts=tuple(c for study in pooled.studies for c in contrasts(study)),
        not_pooled=pooled.not_pooled,
    )


def no_events_rule(study: BinaryStudy | ContrastStudy) -> NotPooledReason | None:
    """Studies whose odds ratios `netmeta` cannot estimate.

    No events in any arm (or only events): the study carries no information on the OR.
    Two arms of a multi-arm study both without events (or both all events) while another
    arm has some: netmeta drops that comparison and then cannot fit the study.
    A contrast-level study reports its odds ratios, so it is always estimable.
    """
    if isinstance(study, ContrastStudy):
        return None
    if _no_events(*study.arms):
        return "no-events-in-any-arm"
    if any(_no_events(a, b) for a, b in combinations(study.arms, 2)):
        return "no-events-in-two-arms"
    return None


def _no_events(*arms: BinaryArm) -> bool:
    return all(arm.events == 0 for arm in arms) or all(arm.events == arm.total for arm in arms)


def corrected_cells(study: BinaryStudy) -> list[tuple[float, float]]:
    """(events, non-events) of each arm, with 0.5 added to every cell of a study that has a
    zero cell in any arm (`netmeta::pairwise(incr = 0.5)`, Stata `network setup`'s
    `zeroadd(0.5)`)."""
    has_zero_cell = any(_no_events(arm) for arm in study.arms)
    increment = CONTINUITY_CORRECTION if has_zero_cell else 0.0
    return [(arm.events + increment, arm.total - arm.events + increment) for arm in study.arms]


def _odds_ratios(study: BinaryStudy) -> tuple[Contrast, ...]:
    """`study` must have passed `no_events_rule`."""
    cells = dict(zip(study.arms, corrected_cells(study), strict=True))

    def log_or(arm: BinaryArm, versus: BinaryArm) -> tuple[float, float]:
        (a, b), (c, d) = cells[arm], cells[versus]
        return math.log((a * d) / (b * c)), 1 / a + 1 / b + 1 / c + 1 / d

    return _pairs(study.study_id, study.arms, log_or)


def _differences(study: ContinuousStudy, measure: ContinuousMeasure) -> tuple[Contrast, ...]:
    arms = study.arms
    if measure == "MD":
        return _pairs(study.study_id, arms, _mean_difference)
    sd, _ = pooled_sd([arm.sd for arm in arms], [arm.total for arm in arms])
    total = sum(arm.total for arm in arms)

    def cohens_d(arm: ContinuousArm, versus: ContinuousArm) -> tuple[float, float]:
        d = (arm.mean - versus.mean) / sd
        return d, 1 / arm.total + 1 / versus.total + d**2 / (2 * total)

    return _pairs(study.study_id, arms, cohens_d)


def _mean_difference(arm: ContinuousArm, versus: ContinuousArm) -> tuple[float, float]:
    return arm.mean - versus.mean, arm.sd**2 / arm.total + versus.sd**2 / versus.total


def _reported_pairs(study: ContrastStudy) -> tuple[Contrast, ...]:
    """Every pair of the study's arms, each later arm vs an earlier one (baseline first)."""

    def difference(arm: ArmEffect, versus: ArmEffect) -> tuple[float, float]:
        return arm.effect - versus.effect, arm.variance + versus.variance

    return tuple(
        Contrast(study.study_id, arm.treatment, versus.treatment, *difference(arm, versus))
        for versus, arm in combinations(independent_arms(study), 2)
    )


def _pairs[A: (BinaryArm, ContinuousArm)](
    study_id: str, arms: Sequence[A], contrast: Callable[[A, A], tuple[float, float]]
) -> tuple[Contrast, ...]:
    """Every pair of arms, in order: (first, second), (first, third), ..."""
    out = []
    for arm, versus in combinations(arms, 2):
        estimate, variance = contrast(arm, versus)
        out.append(Contrast(study_id, arm.treatment, versus.treatment, estimate, variance))
    return tuple(out)
