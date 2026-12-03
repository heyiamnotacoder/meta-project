"""One day's update of one Living Meta-analysis: the daily search, then every eligible
record not yet included goes evidence -> retrieval -> extraction -> stats (re-fit) ->
reporting (difference, Update Note, frozen version) -> evidence, written in one call."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date

from meta_project import extraction, reporting, search
from meta_project.evidence import EvidenceStore, EvidenceUpdate, IncludedStudy
from meta_project.llm import LlmClient, LlmError
from meta_project.pipeline._daily_search import MAX_RECORDS_PER_RUN, daily_search
from meta_project.pipeline._site import analyse
from meta_project.retrieval import NoSourceTextError, Retriever


@dataclass(frozen=True)
class DailyUpdate:
    screened: int
    """Records the search found and screened today."""
    version: str | None
    """The version this run published, or None when no study was included."""
    waiting: Mapping[str, str]
    """Eligible records left waiting, by record id, with why: the next run tries again."""


def daily_update(
    store: EvidenceStore,
    living_meta_analysis_id: str,
    today: date,
    sources: Mapping[str, search.SearchSource],
    retriever: Retriever,
    llm: LlmClient,
    max_records: int = MAX_RECORDS_PER_RUN,
) -> DailyUpdate:
    screened = daily_search(store, living_meta_analysis_id, today, sources, llm, max_records)
    version, waiting = include_eligible(store, living_meta_analysis_id, today, retriever, llm)
    return DailyUpdate(screened=screened, version=version, waiting=waiting)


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
    (ADR-0007). A record with no source text, or that the model won't extract, waits too;
    the others go ahead. Returns the published version (None if nothing was included)
    and the records left waiting.
    """
    state = store.load(living_meta_analysis_id)
    if state.definition.search is None:
        return None, {}  # Not searched daily, so nothing is ever waiting.
    extracted: list[IncludedStudy] = []
    waiting: dict[str, str] = {}
    for entry in state.awaiting_inclusion:
        try:
            source = retriever.retrieve(entry.record)
            extracted.append(
                extraction.extract(entry.record, source, state.definition, llm, today).study
            )
        except (NoSourceTextError, LlmError) as error:
            waiting[entry.record.id] = str(error)
    if not extracted:
        return None, waiting

    after_state = state.with_studies(extracted)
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
