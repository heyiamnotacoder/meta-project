"""One day's search and screening of one Living Meta-analysis:
evidence -> search -> screening -> evidence (the Screening Ledger)."""

from collections.abc import Mapping
from datetime import date

from meta_project import screening, search
from meta_project.evidence import EvidenceStore
from meta_project.llm import LlmClient


def daily_search(
    store: EvidenceStore,
    living_meta_analysis_id: str,
    today: date,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
) -> int:
    """Search for records not yet screened, screen them, and add them to the ledger.

    Returns the number of records screened. A day with nothing new writes nothing,
    and so does a Living Meta-analysis that has no Search Strategy yet.
    """
    state = store.load(living_meta_analysis_id)
    strategy, rule = state.definition.search, state.definition.eligibility_rule
    if strategy is None or rule is None:
        return 0
    window = search.search_window(strategy.seed_last_search, state.last_ledger_change, today)
    records = search.find_new_records(
        strategy.queries,
        sources,
        window,
        already_screened={entry.record.id for entry in state.screening_ledger},
    )
    if not records:
        return 0
    entries = screening.screen(records, rule, llm, today)
    store.append_to_screening_ledger(living_meta_analysis_id, entries)
    return len(entries)
