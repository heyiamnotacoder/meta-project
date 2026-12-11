"""The difference between two versions of a Living Meta-analysis, worked out by code.

It is the only source of an Update Note's facts, so the note can never state a number
that isn't in the analysis.
"""

from dataclasses import dataclass

from meta_project import stats
from meta_project.evidence import (
    AgeGroup,
    EffectMeasure,
    Escalation,
    IncludedStudy,
    SourceKind,
    treatments_of,
)
from meta_project.reporting._outcome import OutcomeAnalysis, UnpooledReason
from meta_project.reporting._review import UpdateReview, review_update
from meta_project.reporting._scale import shown
from meta_project.reporting._snapshot import AnalysedLivingMetaAnalysis
from meta_project.stats import NetworkFit


@dataclass(frozen=True)
class AddedStudy:
    id: str
    label: str
    outcomes_entered: tuple[str, ...]
    """Outcome ids, in the definition's order."""
    source_kind: SourceKind | None
    source_ref: str | None
    data_notes: tuple[tuple[str, str], ...] = ()
    """(Outcome id, sentence) for each Outcome entered whose numbers differ from what the
    source reports: a design rule's adjustment or a derived SD (ADR-0006, ADR-0016)."""
    other_age_group: AgeGroup | None = None
    """The study's age group, when the Living Meta-analysis analyses another: it then
    enters no Outcome (#121)."""


@dataclass(frozen=True)
class Interval:
    """An estimate and its 95% interval, on the effect measure's own scale."""

    estimate: float
    lower: float
    upper: float

    @classmethod
    def shown(
        cls, measure: EffectMeasure, value: stats.Interval | stats.RelativeEffect
    ) -> "Interval":
        """`value`, on the analysis scale, as readers see it (odds ratios as ratios)."""
        return cls(
            shown(measure, value.estimate), shown(measure, value.lower), shown(measure, value.upper)
        )


@dataclass(frozen=True)
class EstimateChange:
    """`treatment` vs `versus` in one Outcome; None where the version had no estimate."""

    outcome: str
    treatment: str
    versus: str
    before: Interval | None
    after: Interval | None


@dataclass(frozen=True)
class RankChange:
    """A Treatment's place in one Outcome's ranking (1 is best); None where it was unranked."""

    outcome: str
    treatment: str
    method: str
    before: int | None
    after: int | None


@dataclass(frozen=True)
class AddedTreatment:
    """A Treatment the update created for an eligible drug new to the network."""

    name: str
    study_label: str
    """The study it was created for."""


@dataclass(frozen=True)
class PoolingChange:
    """An Included Study that left or joined one Outcome's pooled estimate."""

    outcome: str
    study_id: str
    study_label: str
    not_pooled: UnpooledReason | None
    """Why it is not pooled now, or None when it is pooled now and wasn't before."""


@dataclass(frozen=True)
class EscalatedStudy:
    """An Escalation behind a study this version adds, or whose pooling it changes: an
    open one holds the study, a resolved one is the Maintainer's decision (#17)."""

    study: str
    """The study's label."""
    escalation: Escalation


@dataclass(frozen=True)
class VersionDifference:
    treatments_added: tuple[AddedTreatment, ...]
    studies_added: tuple[AddedStudy, ...]
    pooling_changes: tuple[PoolingChange, ...]
    """Included Studies newly listed as not pooled, or newly pooled, Outcome by Outcome."""
    escalated: tuple[EscalatedStudy, ...]
    """The Escalations behind the studies added or held, excluded or returned by the
    Maintainer, in study order."""
    estimate_changes: tuple[EstimateChange, ...]
    """Each Treatment of a new or newly pooled study vs the reference, in every Outcome
    that study entered, where either version has an estimate."""
    rank_changes: tuple[RankChange, ...]
    """Every Treatment whose place changed, in every Outcome a new or newly pooled study
    entered."""
    review: UpdateReview
    """Conclusion Flips (the update publishes, marked) and new inconsistency (it is held)."""


def difference(
    before: AnalysedLivingMetaAnalysis,
    after: AnalysedLivingMetaAnalysis,
    accepted: AnalysedLivingMetaAnalysis | None = None,
) -> VersionDifference:
    """The difference from `before` to `after`. `accepted` is `before` plus only the new
    studies the Maintainer let in despite the inconsistency they bring (see `review_update`).
    """
    old_ids = {study.id for study in before.studies}
    added = tuple(study for study in after.studies if study.id not in old_ids)
    outcome_order = [o.id for o in after.definition.outcomes]
    after_ids = {study.id for study in after.studies}
    labels = {study.id: study.label for study in after.studies}
    pooling: list[PoolingChange] = []
    estimates: list[EstimateChange] = []
    ranks: list[RankChange] = []
    for outcome_id in outcome_order:
        old, new = _find(before, outcome_id), _find(after, outcome_id)
        changes = _pooling_changes(old, new, labels)
        newly_pooled = {c.study_id for c in changes if c.not_pooled is None}
        left = _pooled(old) - _pooled(new)
        moved = (
            *(s for s in added if _moves(s, after, replaced_any=bool(left - after_ids))),
            *(s for s in after.studies if s.id in newly_pooled | left),
        )
        pooling += changes
        if any(outcome_id in study.outcomes for study in moved):
            estimates += _estimate_changes(outcome_id, old, new, moved)
            ranks += _rank_changes(outcome_id, old, new)
    return VersionDifference(
        treatments_added=_treatments_added(before, after, labels),
        studies_added=tuple(_added(study, after) for study in added),
        pooling_changes=tuple(pooling),
        escalated=_escalated(before, after, added, pooling),
        estimate_changes=tuple(estimates),
        rank_changes=tuple(ranks),
        review=review_update(
            _fits(before), _fits(after), None if accepted is None else _fits(accepted)
        ),
    )


def _fits(analysis: AnalysedLivingMetaAnalysis) -> dict[str, NetworkFit]:
    return {o.outcome.id: o.fit for o in analysis.outcomes if o.fit is not None}


def _treatments_added(
    before: AnalysedLivingMetaAnalysis,
    after: AnalysedLivingMetaAnalysis,
    labels: dict[str, str],
) -> tuple[AddedTreatment, ...]:
    old = {t.id for t in before.definition.treatments}
    return tuple(
        AddedTreatment(t.name, labels.get(t.added.study, t.added.study))
        for t in after.definition.treatments
        if t.id not in old and t.added is not None
    )


def _pooling_changes(
    old: OutcomeAnalysis | None, new: OutcomeAnalysis | None, labels: dict[str, str]
) -> list[PoolingChange]:
    """In the order of the new list of unpooled studies, then the newly pooled ones."""
    if new is None:
        return []
    was = {} if old is None else {u.study_id: u.reason for u in old.unpooled}
    now = {u.study_id: u.reason for u in new.unpooled}
    in_network = {s.study_id for s in new.network.studies}
    outcome = new.outcome.id
    return [
        PoolingChange(outcome, study, labels[study], reason)
        for study, reason in now.items()
        if was.get(study) != reason
    ] + [
        PoolingChange(outcome, study, labels[study], None)
        for study in was
        if study not in now and study in in_network
    ]


def _moves(study: IncludedStudy, after: AnalysedLivingMetaAnalysis, replaced_any: bool) -> bool:
    """Whether a new study can move an Outcome's estimates: one the network pools, or any
    new study when a pooled one left the store, as a Registry Result does when a journal
    publication replaces it (ADR-0007). A trial of an age group the network doesn't
    analyse otherwise moves nothing (#121)."""
    return after.definition.analyses(study) or replaced_any


def _added(study: IncludedStudy, after: AnalysedLivingMetaAnalysis) -> AddedStudy:
    """The Outcomes it entered, in the definition's order: a trial of an age group the
    network doesn't analyse enters none."""
    analysed = after.definition.analyses(study)
    outcome_order = [o.id for o in after.definition.outcomes] if analysed else []
    provenance = study.extraction
    return AddedStudy(
        id=study.id,
        label=study.label,
        other_age_group=None if analysed else study.age_group,
        outcomes_entered=tuple(o for o in outcome_order if o in study.outcomes),
        source_kind=None if provenance is None else provenance.source_kind,
        source_ref=None if provenance is None else provenance.source_ref,
        data_notes=()
        if provenance is None
        else tuple(
            (o, provenance.notes[o])
            for o in outcome_order
            if o in study.outcomes and o in provenance.notes
        ),
    )


def _pooled(analysis: OutcomeAnalysis | None) -> set[str]:
    return set() if analysis is None else {s.study_id for s in analysis.network.studies}


_BY_MAINTAINER: frozenset[UnpooledReason | None] = frozenset(
    {"held-for-maintainer", "excluded-by-maintainer"}
)


def _escalated(
    before: AnalysedLivingMetaAnalysis,
    after: AnalysedLivingMetaAnalysis,
    added: tuple[IncludedStudy, ...],
    pooling: list[PoolingChange],
) -> tuple[EscalatedStudy, ...]:
    """Every Escalation on an added study's record; and, on a study that an Escalation now
    holds or that the Maintainer excluded or returned, the open ones and those resolved
    since `before`."""
    was_held_or_excluded = {
        u.study_id for o in before.outcomes for u in o.unpooled if u.reason in _BY_MAINTAINER
    }
    # Returned by the Maintainer: pooled again, or left out now for another reason only.
    by_maintainer = {
        c.study_id
        for c in pooling
        if c.not_pooled in _BY_MAINTAINER or c.study_id in was_held_or_excluded
    }
    resolved_before = {e.id for e in before.escalations if not e.is_open}
    added_ids = {s.id for s in added}
    found: list[EscalatedStudy] = []
    for study in after.studies:
        for escalation in after.escalations:
            on_record = study.id in added_ids and escalation.subject == study.record
            decided_now = escalation.subject == study.id and study.id in by_maintainer
            if on_record or (decided_now and escalation.id not in resolved_before):
                found.append(EscalatedStudy(study.label, escalation))
    return tuple(found)


def _find(analysis: AnalysedLivingMetaAnalysis, outcome_id: str) -> OutcomeAnalysis | None:
    return next((o for o in analysis.outcomes if o.outcome.id == outcome_id), None)


def _estimate_changes(
    outcome_id: str,
    old: OutcomeAnalysis | None,
    new: OutcomeAnalysis | None,
    moved: tuple[IncludedStudy, ...],
) -> list[EstimateChange]:
    if new is None or new.fit is None:
        return []
    reference = new.fit.reference
    treatments: list[str] = []
    for study in moved:
        data = study.outcomes.get(outcome_id)
        for treatment in () if data is None else treatments_of(data):
            if treatment != reference and treatment not in treatments:
                treatments.append(treatment)
    changes = [
        EstimateChange(
            outcome=outcome_id,
            treatment=treatment,
            versus=reference,
            before=_interval(old, treatment)
            if old and old.fit and old.fit.reference == reference
            else None,
            after=_interval(new, treatment),
        )
        for treatment in treatments
    ]
    # A Treatment with no estimate in either version (e.g. not yet connected) didn't move.
    return [c for c in changes if c.before is not None or c.after is not None]


def _interval(analysis: OutcomeAnalysis, treatment: str) -> Interval | None:
    if analysis.fit is None:
        return None
    effect = next((e for e in analysis.fit.effects if e.treatment == treatment), None)
    if effect is None:
        return None
    return Interval.shown(analysis.outcome.effect_measure, effect)


def _rank_changes(
    outcome_id: str, old: OutcomeAnalysis | None, new: OutcomeAnalysis | None
) -> list[RankChange]:
    if new is None or new.fit is None:
        return []
    before = _places(old)
    after = _places(new)
    return [
        RankChange(outcome_id, treatment, new.fit.ranking.method, before.get(treatment), place)
        for treatment, place in after.items()
        if before.get(treatment) != place
    ]


def _places(analysis: OutcomeAnalysis | None) -> dict[str, int]:
    if analysis is None or analysis.fit is None:
        return {}
    return {s.treatment: place for place, s in enumerate(analysis.fit.ranking.scores, start=1)}
