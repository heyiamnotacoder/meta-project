"""The inclusion step of a daily run: every eligible record not yet included goes
evidence -> retrieval -> extraction -> stats (re-fit) -> reporting (difference, Update
Note, frozen version) -> evidence, written in one call."""

from dataclasses import replace
from datetime import date

from meta_project import escalations, extraction, reporting, search
from meta_project.evidence import (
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


def include_eligible(
    store: EvidenceStore,
    living_meta_analysis_id: str,
    today: date,
    retriever: Retriever,
    llm: LlmClient,
    tracker: IssueTracker,
) -> tuple[str | None, dict[str, str]]:
    """Include every eligible record that isn't an Included Study yet, as one update.

    Everything is worked out before anything is written, and then written in one call,
    so a failure leaves the store as it was and the records waiting for the next run
    (ADR-0011). A record with no source text, a source that fails, an extraction the
    model won't give, or a study that clashes with one already included waits too; the
    others go ahead. An eligible drug new to the network becomes a new Treatment in the
    same update, and later records of this run map to it. Returns the published version
    (None if nothing was included) and the records left waiting, by record id, with why.

    Two checks look at the update as a whole (#18). New significant inconsistency holds
    it: nothing is written but one Escalation on each record it would have included, which
    share one issue; a record the Maintainer already let in waits for the next run. A
    Conclusion Flip publishes, with its Update Note marked as pending a human check, and
    opens an issue for that check.
    """
    state = store.load(living_meta_analysis_id)
    if state.definition.search is None:
        return None, {}  # Not searched daily, so nothing is ever waiting.
    version = state.next_version(today)
    after_state = state
    extracted: list[tuple[LedgerEntry, IncludedStudy]] = []
    new_treatments: list[Treatment] = []
    waiting: dict[str, str] = {}
    for entry in state.awaiting_inclusion:
        try:
            source = retriever.retrieve(entry.record)
            found = extraction.extract(entry.record, source, after_state.definition, llm, today)
            added = tuple(
                replace(t, added=TreatmentAddition(version, found.study.id))
                for t in found.new_treatments
            )
            after_state = after_state.with_treatments(added).with_studies([found.study])
        except _WAITS as error:
            waiting[entry.record.id] = str(error)
        else:
            extracted.append((entry, found.study))
            new_treatments += added
    if not extracted:
        return None, waiting

    before, after = analyse(state), analyse(after_state)
    definition = after_state.definition
    difference = reporting.difference(before, after, _accepted(state, extracted, new_treatments))
    if difference.review.held:
        evidence_seen = reporting.describe_new_inconsistency(difference.review, definition)
        held = []
        for entry, _ in extracted:
            if escalations.accepted_despite_inconsistency(state, entry.record.id):
                waiting[entry.record.id] = "the rest of this update is held for new inconsistency"
            else:
                held.append(entry)
        store.add_escalations(
            living_meta_analysis_id,
            escalations.from_inconsistency(held, evidence_seen, state, today),
        )
        return None, waiting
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
        ),
    )
    if note.pending_human_check:
        flips = reporting.conclusion_flip_facts(difference.review, definition)
        tracker.open(escalations.conclusion_flip_issue(definition, version, flips))
    return version, waiting


def _accepted(
    state: EvidenceState,
    extracted: list[tuple[LedgerEntry, IncludedStudy]],
    new_treatments: list[Treatment],
) -> reporting.AnalysedLivingMetaAnalysis | None:
    """The analysis with only the new studies the Maintainer has let in despite the
    inconsistency they bring (and the Treatments made for them), or None when there are
    none."""
    accepted = [
        study
        for entry, study in extracted
        if escalations.accepted_despite_inconsistency(state, entry.record.id)
    ]
    if not accepted:
        return None
    ids = {study.id for study in accepted}
    treatments = [t for t in new_treatments if t.added is not None and t.added.study in ids]
    return analyse(state.with_treatments(treatments).with_studies(accepted))
