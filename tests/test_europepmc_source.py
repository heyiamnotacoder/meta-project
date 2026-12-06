"""The Europe PMC adapter, against made-up REST answers (no network)."""

from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project.search import EuropePmcSource, Record, SearchWindow

FIXTURES = Path(__file__).parent / "fixtures" / "europepmc"


def test_searches_by_first_index_date_page_by_page_and_marks_preprints() -> None:
    requests: list[Mapping[str, str]] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        requests.append(params)
        page = "search-page-1.json" if params["cursorMark"] == "*" else "search-page-2.json"
        return (FIXTURES / page).read_bytes()

    source = EuropePmcSource(fetch=fetch, min_interval=0)
    window = SearchWindow(start=date(2026, 11, 1), end=date(2026, 12, 3))

    records = source.search('"test condition" AND randomized', window)

    assert requests[0]["query"] == (
        '("test condition" AND randomized) AND FIRST_IDATE:[2026-11-01 TO 2026-12-03]'
    )
    assert [r["cursorMark"] for r in requests] == ["*", "CURSOR-2"]
    assert records == [
        Record(
            source="europepmc",
            native_id="MED/90000001",
            title=(
                "Alfadrug versus placebo in moderate-to-severe test condition: a randomised trial."
            ),
            abstract=(
                "Background: Alfadrug blocks a made-up pathway.\n"
                "Methods: A double-blind trial (NCT90000002) of alfadrug & placebo."
            ),
            entry_date=date(2026, 11, 29),
            pmid="90000001",
            doi="10.9999/alfa.1",
            registry_ids=("NCT90000002",),
        ),
        Record(
            source="europepmc",
            native_id="PPR/PPR900004",
            title="Betadrug in the test condition: a randomised trial",
            abstract="Not yet peer reviewed.",
            entry_date=date(2026, 11, 30),
            doi="10.21203/rs.3.rs-900004/v1",
            kind="preprint",
        ),
        Record(
            source="europepmc",
            native_id="AGR/AGR900005",
            title="Gammadrug in the test condition",
            abstract="",
            entry_date=date(2026, 12, 1),
        ),
    ]


def test_looks_records_up_by_their_own_ids_for_a_snapshot() -> None:
    requests: list[Mapping[str, str]] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        requests.append(params)
        page = "search-page-1.json" if params["cursorMark"] == "*" else "search-page-2.json"
        return (FIXTURES / page).read_bytes()

    source = EuropePmcSource(fetch=fetch, min_interval=0)

    records = source.fetch(["PPR/PPR900004", "AGR/AGR900005"])

    assert requests[0]["query"] == (
        "(EXT_ID:PPR900004 AND SRC:PPR) OR (EXT_ID:AGR900005 AND SRC:AGR)"
    )
    # Only the records asked for, whatever else the answer holds.
    assert sorted(r.native_id for r in records) == ["AGR/AGR900005", "PPR/PPR900004"]
