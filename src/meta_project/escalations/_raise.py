"""The hard Escalation triggers: what raises one, on which subject."""

from collections.abc import Iterable, Sequence
from datetime import date

from meta_project.evidence import (
    ArmCount,
    ArmMean,
    Escalation,
    EscalationTrigger,
    EvidenceState,
    IncludedStudy,
    LedgerEntry,
    OutcomeMismatch,
    ScreenedRecord,
)
from meta_project.search import NoticeKind, PublicationNotice

NOTICE_TRIGGERS: dict[NoticeKind, EscalationTrigger] = {
    "retraction": "retraction",
    "expression_of_concern": "expression_of_concern",
}
NOTICE_NAMES: dict[NoticeKind, str] = {
    "retraction": "a retraction",
    "expression_of_concern": "an expression of concern",
}


def from_screening(
    entries: Sequence[LedgerEntry], state: EvidenceState, today: date
) -> tuple[Escalation, ...]:
    """Escalations raised by newly screened records: uncertain eligibility, and a registry
    ID shared with an Included Study (a possible duplicate, secondary analysis or longer
    follow-up of a trial already counted)."""
    raised = []
    for entry in entries:
        record, eligibility = entry.record, entry.eligibility
        if eligibility is not None and eligibility.decision == "uncertain":
            raised.append(
                Escalation(
                    trigger="uncertain_eligibility",
                    subject=record.id,
                    subject_title=record.title,
                    raised_on=today,
                    evidence_seen=(
                        f"The eligibility model ({eligibility.model}) could not decide: "
                        f"{eligibility.reason}"
                    ),
                )
            )
        if entry.final_decision == "exclude":
            continue
        overlaps = [
            (study, sorted(set(record.registry_ids) & set(study.registry_ids)))
            for study in state.studies
            if state.human_decision(study.id) != "exclude" and not _replaces(record, study)
        ]
        shared = [
            f"{', '.join(ids)} with {study.id} ({study.label})" for study, ids in overlaps if ids
        ]
        if shared:
            raised.append(
                Escalation(
                    trigger="shared_registry_id",
                    subject=record.id,
                    subject_title=record.title,
                    raised_on=today,
                    evidence_seen=(
                        f"It shares registry ID {'; '.join(shared)}, an Included Study. It may "
                        "be a secondary analysis, a longer follow-up or another report of that "
                        "trial, which must not be counted twice."
                    ),
                )
            )
    return _new(raised, state)


def _replaces(record: ScreenedRecord, study: IncludedStudy) -> bool:
    """A journal article of a trial included from its Registry Result replaces it (ADR-0007);
    that is no dilemma."""
    return record.kind == "journal_article" and study.report == "registry_result"


def from_notices(
    notices: Iterable[PublicationNotice], state: EvidenceState, today: date
) -> tuple[Escalation, ...]:
    """Escalations raised by a retraction or expression of concern on an Included Study.
    A study the Maintainer has already excluded is out of every Outcome, so it is skipped."""
    found: dict[tuple[str, NoticeKind], list[PublicationNotice]] = {}
    for notice in notices:
        for study in state.studies:
            if study.pmid == notice.pmid and state.human_decision(study.id) != "exclude":
                found.setdefault((study.id, notice.kind), []).append(notice)
    studies = {study.id: study for study in state.studies}
    raised = [
        Escalation(
            trigger=NOTICE_TRIGGERS[kind],
            subject=study_id,
            subject_title=studies[study_id].label,
            raised_on=today,
            evidence_seen=(
                f"PubMed links {NOTICE_NAMES[kind]} to this study's publication "
                f"(PMID {studies[study_id].pmid}): "
                + "; ".join(sorted({n.notice for n in kind_notices}))
            ),
        )
        for (study_id, kind), kind_notices in found.items()
    ]
    return _new(raised, state)


def from_extraction(
    record: ScreenedRecord,
    study: IncludedStudy,
    mismatches: Sequence[OutcomeMismatch],
    state: EvidenceState,
    today: date,
) -> tuple[Escalation, ...]:
    """An Outcome definition mismatch: extraction found data that the source may define
    differently from the Outcome it is closest to. Raised once per record, so a record
    the Maintainer has decided on goes ahead with their decision instead. One Outcome's
    data may be mapped to any other Outcome of its kind that `study` reports nothing for
    as defined. A trial of an age group the Living Meta-analysis doesn't analyse raises
    none: no Outcome would pool its data (#121)."""
    definition = state.definition
    if not mismatches or not definition.analyses(study):
        return ()
    # Not its own Outcome either: `/include` already puts it there.
    reported = {*study.outcomes, *study.reported_without_data, *(m.outcome for m in mismatches)}
    kinds = {o.id: o.kind for o in definition.outcomes}
    targets = tuple(
        o.id
        for o in definition.outcomes
        if o.id not in reported and len(mismatches) == 1 and o.kind == kinds[mismatches[0].outcome]
    )
    names = {t.id: t.name for t in definition.treatments}
    outcomes = {o.id: o.name for o in definition.outcomes}
    seen = " ".join(
        f"{outcomes[m.outcome]} (`{m.outcome}`): the source reports {m.reported_as}. {m.why} "
        f"Arms: {', '.join(_arm_text(names[a.treatment], a) for a in m.arms)}."
        + ("" if m.note is None else f" {m.note}")
        for m in mismatches
    )
    raised = Escalation(
        trigger="outcome_mismatch",
        subject=record.id,
        subject_title=record.title,
        raised_on=today,
        evidence_seen=f"Extraction found data that may not match an Outcome's definition. {seen}",
        mismatches=tuple(mismatches),
        map_targets=targets,
    )
    return _new([raised], state)


def _arm_text(name: str, arm: ArmCount | ArmMean) -> str:
    if isinstance(arm, ArmCount):
        return f"{name} {arm.events}/{arm.total}"
    return f"{name} mean {arm.mean:g} (SD {arm.sd:g}, n {arm.total})"


def from_inconsistency(
    entries: Sequence[LedgerEntry], evidence_seen: str, state: EvidenceState, today: date
) -> tuple[Escalation, ...]:
    """New significant inconsistency holds the whole update: one Escalation on each record
    the update would have included, all answered by one decision (see `issues_for`)."""
    raised = [
        Escalation(
            trigger="new_inconsistency",
            subject=entry.record.id,
            subject_title=entry.record.title,
            raised_on=today,
            evidence_seen=evidence_seen,
        )
        for entry in entries
    ]
    return _new(raised, state)


def accepted_despite_inconsistency(state: EvidenceState, record_id: str) -> bool:
    """The Maintainer included this record after its update was held for new inconsistency,
    so the inconsistency it brings is not new to them."""
    return any(
        e.trigger == "new_inconsistency"
        and e.subject == record_id
        and e.resolution is not None
        and e.resolution.decision == "include"
        for e in state.escalations
    )


def _new(raised: Iterable[Escalation], state: EvidenceState) -> tuple[Escalation, ...]:
    """Each trigger is raised once per subject, ever: a resolved one is not raised again."""
    known = {e.id for e in state.escalations}
    new: dict[str, Escalation] = {}
    for escalation in raised:
        if escalation.id not in known:
            new.setdefault(escalation.id, escalation)
    return tuple(new.values())
