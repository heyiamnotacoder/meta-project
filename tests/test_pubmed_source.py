"""The PubMed adapter, against made-up E-utilities answers (no network)."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project.search import PubMedSource, Record, SearchWindow

EFETCH = (Path(__file__).parent / "fixtures" / "pubmed" / "efetch.xml").read_bytes()


def test_searches_by_entry_date_and_reads_each_record() -> None:
    requests: list[tuple[str, Mapping[str, str]]] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        requests.append((url, params))
        if url.endswith("esearch.fcgi"):
            answer = {"esearchresult": {"count": "2", "idlist": ["90000001", "90000003"]}}
            return json.dumps(answer).encode()
        return EFETCH

    source = PubMedSource(fetch=fetch, min_interval=0)
    window = SearchWindow(start=date(2026, 11, 1), end=date(2026, 12, 3))

    records = source.search("test condition AND randomized[tiab]", window)

    search_params = requests[0][1]
    assert (search_params["datetype"], search_params["mindate"], search_params["maxdate"]) == (
        "edat",
        "2026/11/01",
        "2026/12/03",
    )
    assert requests[1][1]["id"] == "90000001,90000003"
    assert records == [
        Record(
            source="pubmed",
            native_id="90000001",
            title=(
                "Alfadrug versus placebo in moderate-to-severe test condition: a randomised trial."
            ),
            abstract=(
                "BACKGROUND: Alfadrug blocks a made-up pathway.\n"
                "METHODS: A double-blind, placebo-controlled trial (NCT90000002)."
            ),
            entry_date=date(2026, 11, 29),
            pmid="90000001",
            doi="10.9999/alfa.1",
            registry_ids=("NCT90000001", "NCT90000002"),
        ),
        Record(
            source="pubmed",
            native_id="90000003",
            title="A narrative review of the test condition.",
            abstract="",
            entry_date=date(2026, 12, 1),
            pmid="90000003",
        ),
    ]
