"""The design rules: what one study's reported arms become before they reach `evidence`.

Cochrane Handbook rules (spec #1, stories 51-53), applied per Outcome, because what a
study reports (first-period data, a cluster-adjusted estimate) can differ by Outcome:

- **Multi-arm:** arms not in the network are dropped, and arms that map to the same
  Treatment are combined. Arms on different Treatments stay as one multi-arm study:
  both engines model the correlation between its comparisons, as both Seeds do, so the
  shared control is entered once and never split.
- **Crossover:** first-period data, which is a parallel trial. Data pooled over periods
  holds every patient in every arm, so it is never used.
- **Cluster-RCT:** the design-effect adjustment, dividing events and participants by
  1 + (m - 1) * ICC, with the trial's own ICC or else `DEFAULT_ICC`.

The Handbook prefers a paired estimate for a crossover trial and a cluster-adjusted
estimate for a cluster trial. Both are effect estimates with a standard error, which
study files and the engines don't hold yet, so for now they don't make an Outcome
usable on their own. Such an Outcome is unusable, with a reason that says so.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import assert_never

from meta_project.evidence import ArmCount

DEFAULT_ICC = 0.05
"""The intra-cluster correlation assumed when a cluster trial doesn't report its own."""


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


StudyDesign = ParallelDesign | CrossoverDesign | ClusterDesign


@dataclass(frozen=True)
class AppliedDesign:
    """One study after the design rules, ready for the evidence store."""

    outcomes: Mapping[str, tuple[ArmCount, ...]] = field(default_factory=dict)
    """Arm data for each Outcome that can be analysed, with at least two Treatments."""
    unusable: Mapping[str, str] = field(default_factory=dict)
    """Outcomes reported but unusable because of the design, each with its reason.
    Included, listed, never pooled, never an Escalation."""
    notes: Mapping[str, str] = field(default_factory=dict)
    """What a rule changed for an analysable Outcome, in a sentence for the Update Note."""


def apply_design_rules(
    design: StudyDesign,
    outcomes: Mapping[str, ReportedOutcome],
    *,
    default_icc: float = DEFAULT_ICC,
) -> AppliedDesign:
    """Apply the design rules to every Outcome a study reports."""
    analysable: dict[str, tuple[ArmCount, ...]] = {}
    unusable: dict[str, str] = {}
    notes: dict[str, str] = {}
    for outcome_id, reported in outcomes.items():
        result = _one_outcome(design, reported, default_icc)
        if isinstance(result, _Unusable):
            unusable[outcome_id] = result.reason
            continue
        arms, steps = result
        if len(arms) >= 2:
            analysable[outcome_id] = arms
            if steps:
                note = "; ".join(steps)
                notes[outcome_id] = note[0].upper() + note[1:] + "."
    return AppliedDesign(outcomes=analysable, unusable=unusable, notes=notes)


@dataclass(frozen=True)
class _Unusable:
    reason: str


_Analysable = tuple[tuple[ArmCount, ...], list[str]]
"""Arms after the rules, and the steps that changed them."""


def _one_outcome(
    design: StudyDesign, reported: ReportedOutcome, default_icc: float
) -> _Analysable | _Unusable:
    match design:
        case ParallelDesign():
            return _combined(reported.arms, [])
        case CrossoverDesign():
            if reported.first_period_arms is None:
                return _Unusable(
                    "crossover trial reports only a paired estimate, which can't be "
                    "pooled yet, and no first-period data"
                    if reported.paired_estimate
                    else "crossover trial reports neither paired nor first-period data"
                )
            return _combined(reported.first_period_arms, ["first-period data of a crossover trial"])
        case ClusterDesign(mean_cluster_size=None):
            return _Unusable(
                "cluster trial reports only a cluster-adjusted estimate, which can't be "
                "pooled yet, and no mean cluster size"
                if reported.cluster_adjusted_estimate
                else "cluster trial reports neither a cluster-adjusted estimate nor a "
                "mean cluster size"
            )
        case ClusterDesign(mean_cluster_size=cluster_size, icc=icc):
            assert cluster_size is not None  # the case above took None
            return _design_effect_adjusted(
                _combined(reported.arms, []), cluster_size, icc, default_icc
            )
        case _:
            assert_never(design)


def _combined(arms: tuple[ReportedArm, ...], steps: list[str]) -> _Analysable:
    combined = _combine_by_treatment(arms)
    if len(combined) < sum(1 for a in arms if a.treatment is not None):
        steps = [*steps, "arms on the same Treatment combined"]
    return combined, steps


def _design_effect_adjusted(
    analysable: _Analysable, cluster_size: float, icc: float | None, default_icc: float
) -> _Analysable:
    arms, steps = analysable
    used_icc, icc_source = (icc, "reported") if icc is not None else (default_icc, "default")
    design_effect = 1 + (cluster_size - 1) * used_icc
    adjusted = tuple(
        ArmCount(
            a.treatment,
            _round_half_up(a.events / design_effect),
            _round_half_up(a.total / design_effect),
        )
        for a in arms
    )
    step = (
        f"cluster trial divided by design effect {design_effect:.3g} "
        f"(mean cluster size {cluster_size:g}, {icc_source} ICC {used_icc:g})"
    )
    return adjusted, [*steps, step]


def _combine_by_treatment(arms: tuple[ReportedArm, ...]) -> tuple[ArmCount, ...]:
    """Drop arms outside the network and sum arms on one Treatment, in reported order."""
    combined: dict[str, ArmCount] = {}
    for arm in arms:
        if arm.treatment is None:
            continue
        before = combined.get(arm.treatment, ArmCount(arm.treatment, 0, 0))
        combined[arm.treatment] = ArmCount(
            arm.treatment, before.events + arm.events, before.total + arm.total
        )
    return tuple(combined.values())


def _round_half_up(value: float) -> int:
    # The tolerance keeps an exact half (15.5) from rounding down after float division.
    return math.floor(value + 0.5 + 1e-9)
