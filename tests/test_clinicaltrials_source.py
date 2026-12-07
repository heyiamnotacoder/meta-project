"""The ClinicalTrials.gov adapter, against made-up API v2 answers (no network)."""

from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project.search import ClinicalTrialsGovSource, Record, SearchWindow

FIXTURES = Path(__file__).parent / "fixtures" / "clinicaltrials"


def test_searches_studies_with_results_by_last_update_date_page_by_page() -> None:
    requests: list[Mapping[str, str]] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        requests.append(params)
        page = (
            "studies-page-2.json" if params.get("pageToken") == "PAGE-2" else "studies-page-1.json"
        )
        return (FIXTURES / page).read_bytes()

    source = ClinicalTrialsGovSource(fetch=fetch, min_interval=0)
    window = SearchWindow(start=date(2026, 11, 1), end=date(2026, 12, 3))

    records = source.search("AREA[Condition]test condition", window)

    first = requests[0]
    assert first["query.term"] == "AREA[Condition]test condition"
    assert first["filter.advanced"] == "AREA[LastUpdatePostDate]RANGE[2026-11-01,2026-12-03]"
    assert first["aggFilters"] == "results:with"
    assert [r.get("pageToken") for r in requests] == [None, "PAGE-2"]
    # The study without posted results on page 2 is not a Registry Result.
    assert records == [
        Record(
            source="clinicaltrials.gov",
            native_id="NCT90000002",
            title=(
                "A Randomized, Double-blind, Placebo-controlled Trial of Alfadrug in Adults "
                "With Test Condition"
            ),
            abstract=(
                "This study tests alfadrug against placebo.\n"
                "Conditions: Test Condition\n"
                "Interventions: Alfadrug; Placebo\n"
                "Design: interventional, randomized, phase 3"
            ),
            entry_date=date(2026, 11, 27),
            registry_ids=("NCT90000002",),
            kind="registry_result",
        )
    ]


def test_looks_registry_results_up_by_nct_id_for_a_snapshot() -> None:
    requests: list[Mapping[str, str]] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        requests.append(params)
        page = (
            "studies-page-2.json" if params.get("pageToken") == "PAGE-2" else "studies-page-1.json"
        )
        return (FIXTURES / page).read_bytes()

    source = ClinicalTrialsGovSource(fetch=fetch, min_interval=0)

    records = source.fetch(["NCT90000002"])

    assert requests[0]["filter.ids"] == "NCT90000002"
    assert "query.term" not in requests[0]
    assert [r.native_id for r in records] == ["NCT90000002"]
