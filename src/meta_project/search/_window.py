"""Which entry dates a day's search covers."""

from datetime import date, timedelta

from meta_project.search._types import SearchWindow

WINDOW_DAYS = 30
"""How far back each search looks, so records whose RCT tags appear late are still caught."""


def search_window(
    seed_last_search: date, last_ledger_change: date | None, today: date
) -> SearchWindow:
    """The window for a search run on `today`.

    The first window starts at the Seed's last search. After that, the window reaches
    `WINDOW_DAYS` before the last day the Screening Ledger changed. Quiet days leave no
    trace in the repository (ADR-0005), so on a quiet stretch the window widens rather
    than lose the days since the last change. Records already in the ledger are skipped,
    so a wider window costs a little search time and nothing else.
    """
    if last_ledger_change is None:
        return SearchWindow(start=seed_last_search, end=today)
    reach_back = min(last_ledger_change, today) - timedelta(days=WINDOW_DAYS)
    return SearchWindow(start=max(seed_last_search, reach_back), end=today)
