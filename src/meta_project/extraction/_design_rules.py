"""The design rules: what one study's reported arms become before they reach `evidence`.

Cochrane Handbook rules for multi-arm, crossover and cluster trials (spec #1, stories
51-53), applied per Outcome, because what a study reports can differ by Outcome. What
each rule does, and why a shared control is never split, is in ADR-0006; how the rules
treat a continuous Outcome's means and SDs, in ADR-0016. A crossover trial's paired
estimate and a cluster trial's cluster-adjusted estimate are preferred to its arms, and
enter as contrast-level data (ADR-0022).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import reduce
from typing import Literal, TypeIs, assert_never

from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    ArmData,
    ArmMean,
    BaselineArm,
    ContrastData,
    OutcomeData,
    OutcomeKind,
)
from meta_project.extraction._estimate import ReportedContrast, UnusableEstimate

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
class ReportedMeanArm:
    """One arm of a continuous Outcome as the study reports it, before any design rule:
    the mean and SD of `total` participants' scores (an SD the study gives only as a
    standard error or a confidence interval is derived before it gets here)."""

    label: str
    treatment: str | None
    mean: float
    sd: float
    total: int

    def __post_init__(self) -> None:
        if not (math.isfinite(self.mean) and math.isfinite(self.sd) and self.sd > 0):
            raise ValueError(
                f"arm {self.label!r}: the mean and SD must be numbers and the SD above 0, "
                f"got mean {self.mean} and SD {self.sd}"
            )
        if self.total < 2:
            raise ValueError(f"arm {self.label!r}: an SD needs two participants, got {self.total}")


ReportedArms = tuple[ReportedArm, ...] | tuple[ReportedMeanArm, ...]
"""One Outcome's reported arms: counts for a binary Outcome, means for a continuous one."""


@dataclass(frozen=True)
class ReportedOutcome:
    """What a study reports for one Outcome."""

    arms: ReportedArms
    """Parallel trial: every randomised participant. Crossover trial: data pooled over
    periods. Cluster trial: data not adjusted for clustering."""
    first_period_arms: ReportedArms | None = None
    """Crossover trial only: the first period's data, when reported."""
    estimate: ReportedContrast | UnusableEstimate | None = None
    """Crossover trial: its paired (within-participant) estimate. Cluster trial: its
    estimate adjusted for clustering. None when not reported, and for other designs."""

    def __post_init__(self) -> None:
        arms = (*self.arms, *(self.first_period_arms or ()))
        if len({type(arm) for arm in arms}) > 1:
            raise ValueError("an Outcome's arms are of one kind: all counts or all means")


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
    """Arms on the same Treatment were combined into one: counts summed, or means and SDs
    combined by the Cochrane Handbook formula (section 6.5.2.10)."""

    kind: OutcomeKind = "binary"


@dataclass(frozen=True)
class FirstPeriodData:
    """A crossover trial's first-period data was used, as a parallel trial."""


@dataclass(frozen=True)
class DesignEffect:
    """A cluster trial's participants (and events, for a binary Outcome) were divided by
    `value`. A continuous Outcome's means and SDs are left as they are."""

    value: float
    """1 + (mean_cluster_size - 1) * icc."""
    mean_cluster_size: float
    icc: float
    icc_reported: bool
    """True when the trial reported its own ICC, False when the default was assumed."""
    kind: OutcomeKind = "binary"


EstimateKind = Literal["paired", "cluster-adjusted"]


@dataclass(frozen=True)
class EstimateUsed:
    """A crossover trial's paired estimate, or a cluster trial's cluster-adjusted one, was
    used instead of its arms."""

    kind: EstimateKind
    as_reported: str


@dataclass(frozen=True)
class EstimateNotUsed:
    """A crossover trial's paired estimate, or a cluster trial's cluster-adjusted one, was
    reported but could not be used, so its arms were."""

    kind: EstimateKind
    reason: str
    """A clause such as "it is a risk ratio, not an odds ratio"."""


Adjustment = (
    ArmsOutsideNetwork
    | CombinedArms
    | FirstPeriodData
    | DesignEffect
    | EstimateUsed
    | EstimateNotUsed
)
"""What a design rule changed, in order, for the Update Note to state."""


def describe(adjustment: Adjustment) -> str:
    """One sentence on what a design rule changed, for a study's provenance or Update Note."""
    match adjustment:
        case ArmsOutsideNetwork(labels=labels):
            return f"left out, not Treatments of the network: {', '.join(labels)}"
        case CombinedArms(kind=kind):
            how = (
                " (means and SDs by the Cochrane Handbook formula)" if kind == "continuous" else ""
            )
            return f"arms on one Treatment combined{how}"
        case FirstPeriodData():
            return "first-period data used"
        case DesignEffect(value=value, icc=icc, icc_reported=reported, kind=kind):
            icc_source = "reported" if reported else "assumed"
            divided = f"divided by the design effect {value:.3g} ({icc_source} ICC {icc:g})"
            if kind == "continuous":
                return f"participants {divided}; means and SDs unchanged"
            return f"events and participants {divided}"
        case EstimateUsed(kind=kind, as_reported=as_reported):
            return f"{kind} estimate used: {as_reported}"
        case EstimateNotUsed(kind=kind, reason=reason):
            return f"{kind} estimate not used ({reason})"
        case _:
            assert_never(adjustment)


@dataclass(frozen=True)
class AppliedDesign:
    """One study after the design rules, ready for the evidence store."""

    outcomes: Mapping[str, OutcomeData]
    """Arm data for each Outcome with at least one arm in the network, of the reported
    arms' kind, or the contrast-level data of a reported estimate. One with a single
    Treatment adds no comparison; stats lists it as not pooled."""
    unusable: Mapping[str, str]
    """Outcomes reported but unusable because of the design, each with its reason as one
    sentence for the reader.
    Included, listed, never pooled, never an Escalation."""
    adjustments: Mapping[str, tuple[Adjustment, ...]]
    """What the rules changed for each analysable Outcome; absent when nothing changed."""

    def arms(self, outcome_id: str) -> ArmData:
        """An Outcome's arm data, for a caller that reported no estimate (a Seed's rows)."""
        data = self.outcomes[outcome_id]
        if isinstance(data, ContrastData):
            raise ValueError(f"{outcome_id}: the design rules used a reported estimate, not arms")
        return data


def apply_design_rules(
    design: StudyDesign,
    outcomes: Mapping[str, ReportedOutcome],
    *,
    default_icc: float = DEFAULT_ICC,
) -> AppliedDesign:
    """Apply the design rules to every Outcome a study reports."""
    if not 0 <= default_icc <= 1:
        raise ValueError(f"default_icc must be between 0 and 1, got {default_icc}")
    analysable: dict[str, OutcomeData] = {}
    unusable: dict[str, str] = {}
    adjustments: dict[str, tuple[Adjustment, ...]] = {}
    for outcome_id, reported in outcomes.items():
        result = _apply_to_outcome(design, reported, default_icc)
        if isinstance(result, _Unusable):
            unusable[outcome_id] = result.reason
        elif result.data:
            analysable[outcome_id] = result.data
            if result.adjustments:
                adjustments[outcome_id] = result.adjustments
    return AppliedDesign(outcomes=analysable, unusable=unusable, adjustments=adjustments)


@dataclass(frozen=True)
class _Unusable:
    reason: str


@dataclass(frozen=True)
class _Analysable:
    data: OutcomeData
    adjustments: tuple[Adjustment, ...]


@dataclass(frozen=True)
class _Arms:
    """Arm data after the rules applied so far."""

    arms: ArmData
    adjustments: tuple[Adjustment, ...]

    def analysable(self) -> _Analysable:
        return _Analysable(self.arms, self.adjustments)


@dataclass(frozen=True)
class _Preferred:
    """The estimate a design prefers to its arms, and the rule it falls back to."""

    kind: EstimateKind
    trial: str
    needs: str
    """What the rule for its arms needs, e.g. "first-period data"."""


def _preferred(design: StudyDesign) -> _Preferred | None:
    match design:
        case CrossoverDesign():
            return _Preferred("paired", "Crossover trial", "first-period data")
        case ClusterDesign():
            return _Preferred("cluster-adjusted", "Cluster trial", "a mean cluster size")
        case ParallelDesign() | WithinParticipantDesign():
            return None
        case _:
            assert_never(design)


def _apply_to_outcome(
    design: StudyDesign, reported: ReportedOutcome, default_icc: float
) -> _Analysable | _Unusable:
    """The preferred estimate when the design has one and it can be used, else the rule
    for the design's arms, saying why the estimate was passed over."""
    preferred = _preferred(design)
    fallback = _apply_rule(design, reported, default_icc)
    if preferred is None:
        return fallback or _Analysable((), ())
    estimate = _usable(reported, preferred.kind)
    if isinstance(estimate, _Analysable):
        return estimate
    if fallback is None:
        return _Unusable(
            f"{preferred.trial} reports neither a {preferred.kind} estimate nor {preferred.needs}."
            if estimate is None
            else f"{preferred.trial}'s {preferred.kind} estimate can't be used "
            f"({estimate.reason}), and it doesn't report {preferred.needs}."
        )
    if estimate is None or isinstance(fallback, _Unusable):
        return fallback
    if not fallback.data:  # an estimate, but no arm in the network: listed, not lost
        return _Unusable(
            f"{preferred.trial}'s {preferred.kind} estimate can't be used "
            f"({estimate.reason}), and it reports no arm data on the network's Treatments."
        )
    skipped = EstimateNotUsed(preferred.kind, estimate.reason)
    return _Analysable(fallback.data, (skipped, *fallback.adjustments))


def _usable(reported: ReportedOutcome, kind: EstimateKind) -> _Analysable | UnusableEstimate | None:
    """A reported estimate as contrast-level data, or why it can't be used."""
    estimate = reported.estimate
    if not isinstance(estimate, ReportedContrast):
        return estimate
    if estimate.treatment is None or estimate.versus is None:
        return UnusableEstimate("it compares a Treatment outside the network")
    if estimate.treatment == estimate.versus:
        return UnusableEstimate("it compares a Treatment with itself")
    if estimate.measure == "SMD" and kind == "paired":
        return UnusableEstimate(
            "a paired SMD is standardised by the SD of within-participant differences, "
            "so it can't be pooled with parallel trials' SMDs"
        )
    arms = (*reported.arms, *(reported.first_period_arms or ()))
    others = sorted(
        {arm.treatment for arm in arms if arm.treatment is not None}
        - {estimate.treatment, estimate.versus}
    )
    if others:
        return UnusableEstimate(f"it leaves out the trial's other Treatments ({', '.join(others)})")
    contrast = ArmContrast(estimate.treatment, estimate.estimate, estimate.standard_error)
    return _Analysable(
        ContrastData(BaselineArm(estimate.versus), (contrast,)),
        (EstimateUsed(kind, estimate.as_reported),),
    )


def _apply_rule(
    design: StudyDesign, reported: ReportedOutcome, default_icc: float
) -> _Analysable | _Unusable | None:
    """The rule for the design's arms; None when the trial reports nothing it can use
    (a crossover without first-period data, a cluster trial without a cluster size)."""
    match design:
        case ParallelDesign():
            return _combine_arms(reported.arms).analysable()
        case CrossoverDesign():
            if not reported.first_period_arms:
                return None
            return _combine_arms(reported.first_period_arms, FirstPeriodData()).analysable()
        case ClusterDesign(mean_cluster_size=None):
            return None
        case ClusterDesign(mean_cluster_size=cluster_size, icc=icc):
            assert cluster_size is not None  # the case above took None
            effect = DesignEffect(
                value=1 + (cluster_size - 1) * (default_icc if icc is None else icc),
                mean_cluster_size=cluster_size,
                icc=default_icc if icc is None else icc,
                icc_reported=icc is not None,
                kind=_outcome_kind(reported),
            )
            return _divide_by_design_effect(_combine_arms(reported.arms), effect)
        case WithinParticipantDesign(icc=icc):
            pair = DesignEffect(
                value=1 + icc,
                mean_cluster_size=2,
                icc=icc,
                icc_reported=False,
                kind=_outcome_kind(reported),
            )
            return _divide_by_design_effect(_combine_arms(reported.arms), pair)
        case _:
            assert_never(design)


def _combine_arms(arms: ReportedArms, *done: Adjustment) -> _Arms:
    """Leave out arms outside the network and combine arms on one Treatment, in reported
    order: counts are summed, and means and SDs combined by the Handbook formula."""
    outside = tuple(arm.label for arm in arms if arm.treatment is None)
    if outside:
        done = (*done, ArmsOutsideNetwork(outside))
    combined: ArmData
    if _are_means(arms):
        combined = tuple(
            reduce(_combine_means, group) for group in _by_treatment(_as_means(arms)).values()
        )
    else:
        combined = tuple(
            reduce(_sum_counts, group) for group in _by_treatment(_as_counts(arms)).values()
        )
    if len(combined) < len(arms) - len(outside):
        done = (*done, CombinedArms(_kind(arms)))
    return _Arms(combined, done)


def _are_means(arms: ReportedArms) -> TypeIs[tuple[ReportedMeanArm, ...]]:
    return any(isinstance(arm, ReportedMeanArm) for arm in arms)


def _kind(arms: ReportedArms) -> OutcomeKind:
    return "continuous" if _are_means(arms) else "binary"


def _outcome_kind(reported: ReportedOutcome) -> OutcomeKind:
    """The kind of an Outcome's arms, whichever of its lists holds them."""
    return _kind(reported.arms) if reported.arms else _kind(reported.first_period_arms or ())


def _as_means(arms: tuple[ReportedMeanArm, ...]) -> list[ArmMean]:
    return [
        ArmMean(arm.treatment, arm.mean, arm.sd, arm.total)
        for arm in arms
        if arm.treatment is not None
    ]


def _as_counts(arms: tuple[ReportedArm, ...]) -> list[ArmCount]:
    return [
        ArmCount(arm.treatment, arm.events, arm.total) for arm in arms if arm.treatment is not None
    ]


def _by_treatment[A: (ArmCount, ArmMean)](arms: Sequence[A]) -> dict[str, list[A]]:
    groups: dict[str, list[A]] = {}
    for arm in arms:
        groups.setdefault(arm.treatment, []).append(arm)
    return groups


def _sum_counts(a: ArmCount, b: ArmCount) -> ArmCount:
    return ArmCount(a.treatment, a.events + b.events, a.total + b.total)


def _combine_means(a: ArmMean, b: ArmMean) -> ArmMean:
    """Two groups' summaries as one group's: Cochrane Handbook section 6.5.2.10, Table
    6.5.a. Applied in turn, it gives the summary of all the groups' scores."""
    n = a.total + b.total
    mean = (a.total * a.mean + b.total * b.mean) / n
    within = (a.total - 1) * a.sd**2 + (b.total - 1) * b.sd**2
    between = a.total * b.total / n * (a.mean - b.mean) ** 2
    return ArmMean(a.treatment, mean, math.sqrt((within + between) / (n - 1)), n)


def _divide_by_design_effect(analysable: _Arms, effect: DesignEffect) -> _Analysable | _Unusable:
    """Divide each arm's participants, and a binary arm's events, by the design effect.
    A continuous arm keeps its mean and SD (Cochrane Handbook section 23.1.4)."""
    arms: ArmData
    if _are_mean_data(analysable.arms):
        arms = tuple(
            ArmMean(a.treatment, a.mean, a.sd, _round_half_up(a.total / effect.value))
            for a in analysable.arms
        )
        if any(a.total < 2 for a in arms):
            return _Unusable(
                f"The design effect {effect.value:.3g} leaves an arm with fewer than two "
                "participants."
            )
        return _Analysable(arms, (*analysable.adjustments, effect))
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


def _are_mean_data(arms: ArmData) -> TypeIs[tuple[ArmMean, ...]]:
    return any(isinstance(arm, ArmMean) for arm in arms)


def _round_half_up(value: float) -> int:
    # The tolerance keeps an exact half (15.5) from rounding down after float division.
    return math.floor(value + 0.5 + 1e-9)
