"""Which entry dates a day's search covers."""

from datetime import date, timedelta

from meta_project.search._types import SearchWindow

WINDOW_DAYS = 30
"""How far back each search reaches, so records whose RCT tags appear late are still caught.
Also the longest single query: a long backlog is searched in windows of this size."""


def search_windows(
    seed_last_search: date, searched_through: date | None, today: date
) -> tuple[SearchWindow, ...]:
    """The windows to search on `today`, oldest first, each at most `WINDOW_DAYS` long.

    The first search starts at the Seed's last search. After that, the search reaches
    `WINDOW_DAYS` before the end of the last window that found a new record. Quiet days
    leave no trace in the repository (ADR-0005), so on a quiet stretch the search widens
    rather than lose days. Records already in the ledger are skipped, so a wider search
    costs a little time and nothing else. Short windows keep each query under the
    source's result limit and let a long backlog be saved one window at a time.
    """
    start = (
        seed_last_search
        if searched_through is None
        else max(seed_last_search, min(searched_through, today) - timedelta(days=WINDOW_DAYS))
    )
    windows = []
    while start <= today:
        end = min(start + timedelta(days=WINDOW_DAYS - 1), today)
        windows.append(SearchWindow(start=start, end=end))
        start = end + timedelta(days=1)
    return tuple(windows)
