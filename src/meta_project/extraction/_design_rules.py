"""The design rules: what one study's reported arms become before they reach `evidence`.

Cochrane Handbook rules for multi-arm, crossover and cluster trials (spec #1, stories
51-53), applied per Outcome, because what a study reports can differ by Outcome. What
each rule does, and why a shared control is never split, is in ADR-0006.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import assert_never

from meta_project.evidence import ArmCount

DEFAULT_ICC = 0.05
"""The intra-cluster correlation assumed when a cluster trial doesn't report its own."""

DEFAULT_WITHIN_PARTICIPANT_ICC = 0.5
"""The correlation assumed between a participant's two sides in a split-body trial, as in
Cochrane Lax 2024, the Seed whose network has such trials."""


@dataclass(frozen=True)
class ReportedArm:
    """One arm as the study reports it, before any design rule."""

    label: str
    """The arm as named in the study, e.g. "dupilumab 300 mg q2w"."""
    treatment: str | None
    """The Treatment the arm maps to, or None when it isn't in the network."""
    events: int
    total: int

    def __post_init__(self) -> None:
        if not 0 <= self.events <= self.total:
            raise ValueError(
                f"arm {self.label!r}: events must be between 0 and total, "
                f"got {self.events} of {self.total}"
            )


@dataclass(frozen=True)
class ReportedOutcome:
    """What a study reports for one Outcome."""

    arms: tuple[ReportedArm, ...]
    """Parallel trial: every randomised participant. Crossover trial: data pooled over
    periods. Cluster trial: counts not adjusted for clustering."""
    first_period_arms: tuple[ReportedArm, ...] | None = None
    """Crossover trial only: the first period's data, when reported."""
    paired_estimate: bool = False
    """Crossover trial only: a within-patient (paired) effect estimate is reported."""
    cluster_adjusted_estimate: bool = False
    """Cluster trial only: an effect estimate adjusted for clustering is reported."""


@dataclass(frozen=True)
class ParallelDesign:
    """Individually randomised, parallel groups, with any number of arms."""


@dataclass(frozen=True)
class CrossoverDesign:
    """Every patient gets each treatment in turn."""


@dataclass(frozen=True)
class ClusterDesign:
    """Groups of patients (wards, practices, schools) are randomised."""

    mean_cluster_size: float | None
    """Average participants per cluster, or None when not reported."""
    icc: float | None
    """The trial's own intra-cluster correlation, or None when not reported."""

    def __post_init__(self) -> None:
        if self.mean_cluster_size is not None and self.mean_cluster_size < 1:
            raise ValueError("mean_cluster_size must be at least 1")
        if self.icc is not None and not 0 <= self.icc <= 1:
            raise ValueError("icc must be between 0 and 1")


@dataclass(frozen=True)
class WithinParticipantDesign:
    """Split-body (e.g. left-right) trial: each participant's sides get different treatments,
    and the counts are of sides. Each participant is a cluster of two sides, so the design
    effect is 1 + ICC (Cochrane Lax 2024: "variance-adjusted denominators", ICC 0.5)."""

    icc: float
    """The assumed correlation between a participant's two sides."""

    def __post_init__(self) -> None:
        if not 0 <= self.icc <= 1:
            raise ValueError("icc must be between 0 and 1")


StudyDesign = ParallelDesign | CrossoverDesign | ClusterDesign | WithinParticipantDesign


@dataclass(frozen=True)
class ArmsOutsideNetwork:
    """Arms on drugs outside the network were left out."""

    labels: tuple[str, ...]
    """The arms as named in the study."""


@dataclass(frozen=True)
class CombinedArms:
    """Arms on the same Treatment were summed into one."""


@dataclass(frozen=True)
class FirstPeriodData:
    """A crossover trial's first-period data was used, as a parallel trial."""


@dataclass(frozen=True)
class DesignEffect:
    """A cluster trial's events and participants were divided by `value`."""

    value: float
    """1 + (mean_cluster_size - 1) * icc."""
    mean_cluster_size: float
    icc: float
    icc_reported: bool
    """True when the trial reported its own ICC, False when the default was assumed."""


Adjustment = ArmsOutsideNetwork | CombinedArms | FirstPeriodData | DesignEffect
"""What a design rule changed, in order, for the Update Note to state."""


def describe(adjustment: Adjustment) -> str:
    """One sentence on what a design rule changed, for a study's provenance or Update Note."""
    match adjustment:
        case ArmsOutsideNetwork(labels=labels):
            return f"left out, not Treatments of the network: {', '.join(labels)}"
        case CombinedArms():
            return "arms on one Treatment combined"
        case FirstPeriodData():
            return "first-period data used"
        case DesignEffect(value=value, icc=icc, icc_reported=reported):
            icc_source = "reported" if reported else "assumed"
            return (
                f"events and participants divided by the design effect {value:.3g} "
                f"({icc_source} ICC {icc:g})"
            )
        case _:
            assert_never(adjustment)


@dataclass(frozen=True)
class AppliedDesign:
    """One study after the design rules, ready for the evidence store."""

    outcomes: Mapping[str, tuple[ArmCount, ...]]
    """Arm data for each Outcome with at least one arm in the network. One with a single
    Treatment adds no comparison; stats lists it as not pooled."""
    unusable: Mapping[str, str]
    """Outcomes reported but unusable because of the design, each with its reason as one
    sentence for the reader.
    Included, listed, never pooled, never an Escalation."""
    adjustments: Mapping[str, tuple[Adjustment, ...]]
    """What the rules changed for each analysable Outcome; absent when nothing changed."""


def apply_design_rules(
    design: StudyDesign,
    outcomes: Mapping[str, ReportedOutcome],
    *,
    default_icc: float = DEFAULT_ICC,
) -> AppliedDesign:
    """Apply the design rules to every Outcome a study reports."""
    if not 0 <= default_icc <= 1:
        raise ValueError(f"default_icc must be between 0 and 1, got {default_icc}")
    analysable: dict[str, tuple[ArmCount, ...]] = {}
    unusable: dict[str, str] = {}
    adjustments: dict[str, tuple[Adjustment, ...]] = {}
    for outcome_id, reported in outcomes.items():
        result = _apply_to_outcome(design, reported, default_icc)
        if isinstance(result, _Unusable):
            unusable[outcome_id] = result.reason
        elif result.arms:
            analysable[outcome_id] = result.arms
            if result.adjustments:
                adjustments[outcome_id] = result.adjustments
    return AppliedDesign(outcomes=analysable, unusable=unusable, adjustments=adjustments)


@dataclass(frozen=True)
class _Unusable:
    reason: str


@dataclass(frozen=True)
class _Analysable:
    arms: tuple[ArmCount, ...]
    adjustments: tuple[Adjustment, ...]


def _apply_to_outcome(
    design: StudyDesign, reported: ReportedOutcome, default_icc: float
) -> _Analysable | _Unusable:
    result = _apply_rule(design, reported, default_icc)
    if isinstance(result, _Analysable) and not result.arms:
        # No arm counts in the network, but an estimate: listed, not silently lost.
        if reported.cluster_adjusted_estimate:
            return _Unusable(
                "The trial reports only a cluster-adjusted estimate, which can't be pooled yet."
            )
        if reported.paired_estimate:
            return _Unusable("The trial reports only a paired estimate, which can't be pooled yet.")
    return result


def _apply_rule(
    design: StudyDesign, reported: ReportedOutcome, default_icc: float
) -> _Analysable | _Unusable:
    match design:
        case ParallelDesign():
            return _combine_arms(reported.arms)
        case CrossoverDesign():
            if not reported.first_period_arms:
                return _Unusable(
                    "Crossover trial reports only a paired estimate, which can't be "
                    "pooled yet, and no first-period data."
                    if reported.paired_estimate
                    else "Crossover trial reports neither paired nor first-period data."
                )
            return _combine_arms(reported.first_period_arms, FirstPeriodData())
        case ClusterDesign(mean_cluster_size=None):
            return _Unusable(
                "Cluster trial reports only a cluster-adjusted estimate, which can't be "
                "pooled yet, and no mean cluster size."
                if reported.cluster_adjusted_estimate
                else "Cluster trial reports neither a cluster-adjusted estimate nor a "
                "mean cluster size."
            )
        case ClusterDesign(mean_cluster_size=cluster_size, icc=icc):
            assert cluster_size is not None  # the case above took None
            effect = DesignEffect(
                value=1 + (cluster_size - 1) * (default_icc if icc is None else icc),
                mean_cluster_size=cluster_size,
                icc=default_icc if icc is None else icc,
                icc_reported=icc is not None,
            )
            return _divide_by_design_effect(_combine_arms(reported.arms), effect)
        case WithinParticipantDesign(icc=icc):
            pair = DesignEffect(value=1 + icc, mean_cluster_size=2, icc=icc, icc_reported=False)
            return _divide_by_design_effect(_combine_arms(reported.arms), pair)
        case _:
            assert_never(design)


def _combine_arms(arms: tuple[ReportedArm, ...], *done: Adjustment) -> _Analysable:
    """Leave out arms outside the network and sum arms on one Treatment, in reported order."""
    outside = tuple(arm.label for arm in arms if arm.treatment is None)
    if outside:
        done = (*done, ArmsOutsideNetwork(outside))
    combined: dict[str, ArmCount] = {}
    for arm in arms:
        if arm.treatment is not None:
            before = combined.get(arm.treatment, ArmCount(arm.treatment, 0, 0))
            combined[arm.treatment] = ArmCount(
                arm.treatment, before.events + arm.events, before.total + arm.total
            )
    if len(combined) < len(arms) - len(outside):
        done = (*done, CombinedArms())
    return _Analysable(tuple(combined.values()), done)


def _divide_by_design_effect(
    analysable: _Analysable, effect: DesignEffect
) -> _Analysable | _Unusable:
    arms = tuple(
        ArmCount(
            a.treatment,
            _round_half_up(a.events / effect.value),
            _round_half_up(a.total / effect.value),
        )
        for a in analysable.arms
    )
    if any(a.total == 0 for a in arms):
        return _Unusable(
            f"The design effect {effect.value:.3g} leaves an arm with no participants."
        )
    return _Analysable(arms, (*analysable.adjustments, effect))


def _round_half_up(value: float) -> int:
    # The tolerance keeps an exact half (15.5) from rounding down after float division.
    return math.floor(value + 0.5 + 1e-9)
