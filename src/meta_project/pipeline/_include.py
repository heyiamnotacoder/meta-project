"""The inclusion step of a daily run: every eligible record not yet included goes
evidence -> retrieval -> extraction -> stats (re-fit) -> reporting (difference, Update
Note, frozen version) -> evidence, written in one call."""

from dataclasses import replace
from datetime import date

from meta_project import extraction, reporting, search
from meta_project.evidence import EvidenceError, EvidenceStore, EvidenceUpdate, IncludedStudy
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
) -> tuple[str | None, dict[str, str]]:
    """Include every eligible record that isn't an Included Study yet, as one update.

    Everything is worked out before anything is written, and then written in one call,
    so a failure leaves the store as it was and the records waiting for the next run
    (ADR-0010). A record with no source text, a source that fails, an extraction the
    model won't give, or a study that clashes with one already included waits too; the
    others go ahead. Returns the published version (None if nothing was included) and
    the records left waiting, by record id, with why.
    """
    state = store.load(living_meta_analysis_id)
    if state.definition.search is None:
        return None, {}  # Not searched daily, so nothing is ever waiting.
    after_state = state
    extracted: list[IncludedStudy] = []
    waiting: dict[str, str] = {}
    for entry in state.awaiting_inclusion:
        try:
            source = retriever.retrieve(entry.record)
            study = extraction.extract(entry.record, source, state.definition, llm, today).study
            after_state = after_state.with_studies([study])
        except _WAITS as error:
            waiting[entry.record.id] = str(error)
        else:
            extracted.append(study)
    if not extracted:
        return None, waiting

    before, after = analyse(state), analyse(after_state)
    version = state.next_version(today)
    difference = reporting.difference(before, after)
    note = reporting.write_update_note(difference, state.definition, version, today, llm)
    published = replace(after, update_notes=(*after.update_notes, note))
    snapshot = reporting.build_version_snapshot(published, version, today)
    store.record_update(
        living_meta_analysis_id,
        EvidenceUpdate(studies=tuple(extracted), note=note, snapshot=snapshot),
    )
    return version, waiting
