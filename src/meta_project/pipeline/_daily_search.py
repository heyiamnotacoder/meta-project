"""One day's search and screening of one Living Meta-analysis:
evidence -> search -> screening -> evidence (the Screening Ledger)."""

from collections.abc import Mapping
from datetime import date

from meta_project import escalations, screening, search
from meta_project.evidence import DateRange, EvidenceStore, LedgerEntry
from meta_project.llm import LlmClient

MAX_RECORDS_PER_RUN = 500
"""A long backlog (the first search after a Seed) is spread over several daily runs, so no
single run grows long or costly. Each window is saved before the next is searched."""


def daily_search(
    store: EvidenceStore,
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
    already_screened = {entry.record.id for entry in state.screening_ledger}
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
        already_screened.update(record.id for record in records)
        screened += len(entries)
    return screened
