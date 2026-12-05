"""The inclusion step of a daily run: every eligible record not yet included goes
evidence -> retrieval -> extraction -> stats (re-fit) -> reporting (difference, Update
Note, frozen version) -> evidence, written in one call, with the text each study was
extracted from."""

from dataclasses import replace
from datetime import date

from meta_project import extraction, reporting, search
from meta_project.evidence import (
    EvidenceError,
    EvidenceStore,
    EvidenceUpdate,
    IncludedStudy,
    Treatment,
    TreatmentAddition,
)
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
    (ADR-0011). A record with no source text, a source that fails, an extraction the
    model won't give, or a study that clashes with one already included waits too; the
    others go ahead. An eligible drug new to the network becomes a new Treatment in the
    same update, and later records of this run map to it. Returns the published version
    (None if nothing was included) and the records left waiting, by record id, with why.
    """
    state = store.load(living_meta_analysis_id)
    if state.definition.search is None:
        return None, {}  # Not searched daily, so nothing is ever waiting.
    version = state.next_version(today)
    after_state = state
    extracted: list[IncludedStudy] = []
    new_treatments: list[Treatment] = []
    source_texts: dict[str, str] = {}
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
            extracted.append(found.study)
            new_treatments += added
            source_texts[found.study.id] = source.text
    if not extracted:
        return None, waiting

    before, after = analyse(state), analyse(after_state)
    difference = reporting.difference(before, after)
    note = reporting.write_update_note(difference, after_state.definition, version, today, llm)
    published = replace(after, update_notes=(*after.update_notes, note))
    snapshot = reporting.build_version_snapshot(published, version, today)
    store.record_update(
        living_meta_analysis_id,
        EvidenceUpdate(
            studies=tuple(extracted),
            note=note,
            snapshot=snapshot,
            treatments=tuple(new_treatments),
            source_texts=source_texts,
        ),
    )
    return version, waiting
