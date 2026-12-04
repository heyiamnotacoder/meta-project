"""Arm-level binary data to within-study log odds ratios, as R `netmeta::pairwise` does."""

import math
from dataclasses import dataclass
from itertools import combinations

from meta_project.stats._types import (
    BinaryArm,
    BinaryStudy,
    NotPooledReason,
)

CONTINUITY_CORRECTION = 0.5
"""Added to every cell of a study that has a zero cell."""


@dataclass(frozen=True)
class Contrast:
    """One within-study comparison: log OR of `treatment` vs `versus` and its variance."""

    study_id: str
    treatment: str
    versus: str
    log_or: float
    variance: float


def no_events_rule(study: BinaryStudy) -> NotPooledReason | None:
    """Studies whose odds ratios `netmeta` cannot estimate.

    No events in any arm (or only events): the study carries no information on the OR.
    Two arms of a multi-arm study both without events (or both all events) while another
    arm has some: netmeta drops that comparison and then cannot fit the study.
    """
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


def study_contrasts(study: BinaryStudy) -> tuple[Contrast, ...]:
    """Every pairwise comparison within `study`, with a continuity correction if needed.

    `study` must have passed `no_events_rule`.
    """
    cells = corrected_cells(study)
    contrasts = []
    for i, j in combinations(range(len(study.arms)), 2):
        (a, b), (c, d) = cells[i], cells[j]
        contrasts.append(
            Contrast(
                study_id=study.study_id,
                treatment=study.arms[i].treatment,
                versus=study.arms[j].treatment,
                log_or=math.log((a * d) / (b * c)),
                variance=1 / a + 1 / b + 1 / c + 1 / d,
            )
        )
    return tuple(contrasts)
