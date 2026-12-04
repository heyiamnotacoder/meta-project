"""One day's search and screening of one Living Meta-analysis:
evidence -> search -> screening -> evidence (the Screening Ledger)."""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Protocol

from meta_project import escalations, screening, search
from meta_project.evidence import DateRange, Escalation, EvidenceState, LedgerEntry
from meta_project.llm import LlmClient

MAX_RECORDS_PER_RUN = 500
"""A long backlog (the first search after a Seed) is spread over several daily runs, so no
single run grows long or costly. Each window is saved before the next is searched."""


class ScreeningStore(Protocol):
    """What the daily search needs from a store: the real `EvidenceStore`, or the Benchmark's
    blind in-memory copy (ADR-0008)."""

    def load(self, living_meta_analysis_id: str) -> EvidenceState: ...

    def append_to_screening_ledger(
        self, living_meta_analysis_id: str, entries: Sequence[LedgerEntry]
    ) -> None: ...

    def add_escalations(
        self, living_meta_analysis_id: str, escalations: Sequence[Escalation]
    ) -> None: ...


def daily_search(
    store: ScreeningStore,
    living_meta_analysis_id: str,
    today: date,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
    max_records: int = MAX_RECORDS_PER_RUN,
) -> int:
    """Search for records not yet screened, screen them, and add them to the ledger.

    Windows are searched oldest first, and each window's records are added to the ledger
    before the next window is searched, so a failed run keeps what it finished, down to
    the last record it screened. Returns the number of records screened. A record that
    needs the Maintainer is recorded as an Escalation alongside its ledger entry (#17). A
    day with nothing new writes nothing, and so does a Living Meta-analysis that has no
    Search Strategy yet.
    """
    state = store.load(living_meta_analysis_id)
    strategy, rule = state.definition.search, state.definition.eligibility_rule
    if strategy is None or rule is None:
        return 0
    already_screened = search.SeenRecords(
        search.RecordIdentity(
            key=e.record.id,
            kind=e.record.kind,
            pmid=e.record.pmid,
            doi=e.record.doi,
            registry_ids=e.record.registry_ids,
            excluded=e.final_decision == "exclude",
        )
        for e in state.screening_ledger
    )
    screened = 0
    for window in search.search_windows(strategy.seed_last_search, state.searched_through, today):
        if screened >= max_records:
            break
        records = search.find_new_records(strategy.queries, sources, window, already_screened)
        if not records:
            continue
        found_in = DateRange(start=window.start, end=window.end)
        entries: list[LedgerEntry] = []
        try:
            for record in records:
                entries.extend(screening.screen((record,), rule, llm, today, found_in))
        finally:
            # Even if the run stops partway (a failure, or the spending cap), keep what was
            # screened and paid for. The next search reaches a full window back from this
            # window's end, so it finds the records left unscreened here (ADR-0005).
            # Uncertain or possibly duplicate records are held from now on (#17). The hold
            # is saved first: if the ledger write then fails, the record is screened again
            # and its Escalation, already raised, is not raised twice.
            store.add_escalations(
                living_meta_analysis_id, escalations.from_screening(entries, state, today)
            )
            store.append_to_screening_ledger(living_meta_analysis_id, entries)
        for record in records:
            already_screened.add(record.identity)
        screened += len(entries)
    return screened
