"""The inclusion step of a daily run: every eligible record not yet included goes
evidence -> retrieval -> extraction (-> escalations) -> stats (re-fit) -> reporting
(difference, Update Note, frozen version) -> evidence, written in one call, with the text
each study was extracted from."""

from dataclasses import replace
from datetime import date

from meta_project import escalations, extraction, reporting, search
from meta_project.evidence import (
    Escalation,
    EvidenceError,
    EvidenceState,
    EvidenceStore,
    EvidenceUpdate,
    IncludedStudy,
    LedgerEntry,
    Treatment,
    TreatmentAddition,
)
from meta_project.issues import IssueTracker
from meta_project.llm import LlmClient, LlmError
from meta_project.pipeline._site import analyse
from meta_project.retrieval import NoSourceTextError, RetrievalError, Retriever

_WAITS = (NoSourceTextError, RetrievalError, search.SourceError, LlmError, EvidenceError)
"""Failures that leave one record waiting for the next run without stopping the others."""
HELD = "held for the Maintainer: its data may not match an Outcome's definition"


def include_eligible(
    store: EvidenceStore,
    living_meta_analysis_id: str,
    today: date,
    retriever: Retriever,
    llm: LlmClient,
    tracker: IssueTracker,
) -> tuple[str | None, dict[str, str]]:
    """Include every eligible record that isn't an Included Study yet, and publish it with
    every other change since the last published version as one update.

    Everything is worked out before anything is written, and then written in one call,
    so a failure leaves the store as it was and the records waiting for the next run
    (ADR-0011). A record with no source text, a source that fails, an extraction the
    model won't give, or a study that clashes with one already included waits too; the
    others go ahead. An eligible drug new to the network becomes a new Treatment in the
    same update, and later records of this run map to it. A record whose data may not
    match an Outcome's definition is held for the Maintainer, and one they have decided
    on enters with their decision (#17). A version is published when a study is added or
    a study's pooling changed, such as one held or excluded by an Escalation. Returns the
    published version (None if there is none) and the records left waiting, by record
    id, with why.

    Two checks look at the update as a whole (#18, ADR-0013). New significant
    inconsistency that the new studies bring holds them all: nothing is published, and one
    Escalation on each of their records shares one issue; a record the Maintainer already
    let in waits for the next run. A Conclusion Flip publishes, with its Update Note
    marked as pending a human check, and opens an issue for that check.
    """
    state = store.load(living_meta_analysis_id)
    if state.definition.search is None:
        return None, {}  # Not searched daily, so nothing is ever waiting.
    version = state.next_version(today)
    after_state = state
    extracted: list[tuple[LedgerEntry, IncludedStudy]] = []
    new_treatments: list[Treatment] = []
    held: list[Escalation] = []
    source_texts: dict[str, str] = {}
    waiting: dict[str, str] = {}
    for entry in state.awaiting_inclusion:
        try:
            source = retriever.retrieve(entry.record)
            found = extraction.extract(entry.record, source, after_state.definition, llm, today)
            raised = escalations.from_extraction(
                entry.record, found.study, found.mismatches, after_state, today
            )
            if raised:
                held += raised
                waiting[entry.record.id] = HELD
                continue
            study = escalations.with_maintainer_decisions(found.study, state)
            added = tuple(
                replace(t, added=TreatmentAddition(version, study.id)) for t in found.new_treatments
            )
            after_state = after_state.with_treatments(added).with_studies([study])
        except _WAITS as error:
            waiting[entry.record.id] = str(error)
        else:
            extracted.append((entry, study))
            new_treatments += added
            source_texts[study.id] = source.text
    after_state = replace(after_state, escalations=(*after_state.escalations, *held))

    before, after = analyse(state.as_last_published), analyse(after_state)
    definition = after_state.definition
    baseline = _without_unaccepted_studies(state, after_state, extracted, new_treatments)
    # With no new study the Maintainer hasn't let in, nothing can be held: the update is
    # its own baseline.
    accepted = after if baseline is None else analyse(baseline)
    difference = reporting.difference(before, after, accepted)
    if difference.review.held:
        # Nothing is published; the held records are not extracted again until decided.
        evidence_seen = reporting.describe_new_inconsistency(difference.review, definition)
        unaccepted = [entry for entry, study in extracted if not _accepted(state, entry, study)]
        for entry, study in extracted:
            if _accepted(state, entry, study):
                waiting[entry.record.id] = "the rest of this update is held for new inconsistency"
        held += escalations.from_inconsistency(unaccepted, evidence_seen, state, today)
        store.add_escalations(living_meta_analysis_id, held)
        return None, waiting
    changed = bool(difference.studies_added or difference.pooling_changes)
    if changed:
        note = reporting.write_update_note(difference, definition, version, today, llm)
        published = replace(after, update_notes=(*after.update_notes, note))
        snapshot = reporting.build_version_snapshot(published, version, today)
        store.record_update(
            living_meta_analysis_id,
            EvidenceUpdate(
                studies=tuple(study for _, study in extracted),
                note=note,
                snapshot=snapshot,
                treatments=tuple(new_treatments),
                source_texts=source_texts,
            ),
        )
    # After the update: if saving these fails, the records are neither held nor included,
    # so the next run extracts them and raises the same Escalations again.
    store.add_escalations(living_meta_analysis_id, held)
    if changed and difference.review.pending_human_check:
        flips = reporting.conclusion_flip_facts(difference.review, definition)
        tracker.open(escalations.conclusion_flip_issue(definition, version, flips))
    return (version if changed else None), waiting


def _accepted(state: EvidenceState, entry: LedgerEntry, study: IncludedStudy) -> bool:
    """Whether a new study can go ahead despite new inconsistency: the Maintainer let it
    in, or no Outcome pools it (a trial of an age group not analysed here, #121), so it
    can bring none."""
    return not state.definition.analyses(study) or escalations.accepted_despite_inconsistency(
        state, entry.record.id
    )


def _without_unaccepted_studies(
    state: EvidenceState,
    after_state: EvidenceState,
    extracted: list[tuple[LedgerEntry, IncludedStudy]],
    new_treatments: list[Treatment],
) -> EvidenceState | None:
    """The evidence after this update, less the new studies that could bring new
    inconsistency: those the Maintainer has not let in despite it. Inconsistency already
    significant here (from Escalation decisions, or accepted studies) is not the new
    studies' doing. None when there is no such new study."""
    accepted = [study for entry, study in extracted if _accepted(state, entry, study)]
    if len(accepted) == len(extracted):
        return None
    ids = {study.id for study in accepted}
    treatments = [t for t in new_treatments if t.added is not None and t.added.study in ids]
    return (
        replace(state, escalations=after_state.escalations)
        .with_treatments(treatments)
        .with_studies(accepted)
    )
