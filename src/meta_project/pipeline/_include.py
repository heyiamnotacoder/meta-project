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
    others go ahead. Returns the published version (None if nothing was included) and
    the records left waiting, by record id, with why.

    Two checks look at the update as a whole (#18). New significant inconsistency holds
    it: nothing is written but one Escalation on each record it would have included, and
    the next run opens their shared issue. A Conclusion Flip publishes, with its Update
    Note marked as pending a human check, and opens an issue for that check.
    """
    state = store.load(living_meta_analysis_id)
    if state.definition.search is None:
        return None, {}  # Not searched daily, so nothing is ever waiting.
    after_state = state
    extracted: list[tuple[LedgerEntry, IncludedStudy]] = []
    waiting: dict[str, str] = {}
    for entry in state.awaiting_inclusion:
        try:
            source = retriever.retrieve(entry.record)
            study = extraction.extract(entry.record, source, state.definition, llm, today).study
            after_state = after_state.with_studies([study])
        except _WAITS as error:
            waiting[entry.record.id] = str(error)
        else:
            extracted.append((entry, study))
    if not extracted:
        return None, waiting

    before, after = analyse(state), analyse(after_state)
    difference = reporting.difference(before, after, _accepted(state, extracted))
    if difference.review.held:
        evidence_seen = reporting.inconsistency_facts(difference.review, state.definition)
        held = [entry for entry, _ in extracted]
        store.add_escalations(
            living_meta_analysis_id,
            escalations.from_inconsistency(held, evidence_seen, state, today),
        )
        return None, waiting
    version = state.next_version(today)
    note = reporting.write_update_note(difference, state.definition, version, today, llm)
    published = replace(after, update_notes=(*after.update_notes, note))
    snapshot = reporting.build_version_snapshot(published, version, today)
    store.record_update(
        living_meta_analysis_id,
        EvidenceUpdate(
            studies=tuple(study for _, study in extracted), note=note, snapshot=snapshot
        ),
    )
    if note.pending_human_check:
        flips = reporting.conclusion_flip_facts(difference.review, state.definition)
        tracker.open(escalations.conclusion_flip_issue(state.definition, version, flips))
    return version, waiting


def _accepted(
    state: EvidenceState, extracted: list[tuple[LedgerEntry, IncludedStudy]]
) -> reporting.AnalysedLivingMetaAnalysis | None:
    """The analysis with only the new studies the Maintainer has let in despite the
    inconsistency they bring, or None when there are none."""
    accepted = [
        study
        for entry, study in extracted
        if escalations.accepted_despite_inconsistency(state, entry.record.id)
    ]
    return analyse(state.with_studies(accepted)) if accepted else None
