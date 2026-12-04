"""The difference between two versions of a Living Meta-analysis, worked out by code.

It is the only source of an Update Note's facts, so the note can never state a number
that isn't in the analysis.
"""

import math
from dataclasses import dataclass

from meta_project.evidence import IncludedStudy, SourceKind
from meta_project.reporting._outcome import OutcomeAnalysis
from meta_project.reporting._review import UpdateReview, review_update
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


@dataclass(frozen=True)
class Interval:
    """An estimate and its 95% interval, on the ratio scale."""

    estimate: float
    lower: float
    upper: float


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
class VersionDifference:
    studies_added: tuple[AddedStudy, ...]
    estimate_changes: tuple[EstimateChange, ...]
    """Each Treatment of a new study vs the reference, in every Outcome the study entered."""
    rank_changes: tuple[RankChange, ...]
    """Every Treatment whose place changed, in every Outcome a new study entered."""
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
    entered = {outcome for study in added for outcome in study.outcomes}
    estimates: list[EstimateChange] = []
    ranks: list[RankChange] = []
    for outcome_id in (o for o in outcome_order if o in entered):
        old, new = _find(before, outcome_id), _find(after, outcome_id)
        estimates += _estimate_changes(outcome_id, old, new, added)
        ranks += _rank_changes(outcome_id, old, new)
    return VersionDifference(
        studies_added=tuple(_added(study, outcome_order) for study in added),
        estimate_changes=tuple(estimates),
        rank_changes=tuple(ranks),
        review=review_update(
            _fits(before), _fits(after), None if accepted is None else _fits(accepted)
        ),
    )


def _fits(analysis: AnalysedLivingMetaAnalysis) -> dict[str, NetworkFit]:
    return {o.outcome.id: o.fit for o in analysis.outcomes if o.fit is not None}


def _added(study: IncludedStudy, outcome_order: list[str]) -> AddedStudy:
    provenance = study.extraction
    return AddedStudy(
        id=study.id,
        label=study.label,
        outcomes_entered=tuple(o for o in outcome_order if o in study.outcomes),
        source_kind=None if provenance is None else provenance.source_kind,
        source_ref=None if provenance is None else provenance.source_ref,
    )


def _find(analysis: AnalysedLivingMetaAnalysis, outcome_id: str) -> OutcomeAnalysis | None:
    return next((o for o in analysis.outcomes if o.outcome.id == outcome_id), None)


def _estimate_changes(
    outcome_id: str,
    old: OutcomeAnalysis | None,
    new: OutcomeAnalysis | None,
    added: tuple[IncludedStudy, ...],
) -> list[EstimateChange]:
    if new is None or new.fit is None:
        return []
    reference = new.fit.reference
    in_new_studies: list[str] = []
    for study in added:
        for arm in study.outcomes.get(outcome_id, ()):
            if arm.treatment != reference and arm.treatment not in in_new_studies:
                in_new_studies.append(arm.treatment)
    return [
        EstimateChange(
            outcome=outcome_id,
            treatment=treatment,
            versus=reference,
            before=_interval(old, treatment)
            if old and old.fit and old.fit.reference == reference
            else None,
            after=_interval(new, treatment),
        )
        for treatment in in_new_studies
    ]


def _interval(analysis: OutcomeAnalysis, treatment: str) -> Interval | None:
    if analysis.fit is None:
        return None
    effect = next((e for e in analysis.fit.effects if e.treatment == treatment), None)
    if effect is None:
        return None
    return Interval(math.exp(effect.log_estimate), math.exp(effect.lower), math.exp(effect.upper))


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
