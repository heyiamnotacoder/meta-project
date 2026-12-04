"""The ClinicalTrials.gov results adapter, on a saved API v2 answer (SOLO 1, trimmed)."""

from datetime import date
from pathlib import Path

from meta_project.evidence import ScreenedRecord
from meta_project.retrieval import ClinicalTrialsGovResults

SOLO_1 = (Path(__file__).parent / "fixtures" / "ctgov" / "NCT02277743.json").read_bytes()


def _record(*registry_ids: str) -> ScreenedRecord:
    return ScreenedRecord(
        id="pubmed:1",
        source="pubmed",
        title="A trial",
        entry_date=date(2026, 11, 1),
        pmid="1",
        doi=None,
        registry_ids=registry_ids,
    )


def test_posted_results_are_found_by_registry_id_with_each_groups_counts() -> None:
    no_results = b'{"hasResults": false}'
    answers = {"NCT00000001": None, "NCT00000002": no_results, "NCT02277743": SOLO_1}
    requested: list[str] = []

    def fetch(url: str) -> bytes | None:
        requested.append(url)
        return answers[url.rsplit("/", 1)[-1]]

    registry = ClinicalTrialsGovResults(fetch)

    assert registry.find(_record("NCT00000001", "NCT00000002")) is None
    found = registry.find(_record("NCT00000001", "NCT02277743"))

    assert found is not None
    assert (found.kind, found.ref) == ("registry_results", "NCT02277743")
    # Group names, denominators and per-group values are what extraction needs.
    for expected in ("Dupilumab 300 mg q2w", '"224"', '"37.9"', "seriousNumAffected"):
        assert expected in found.text
    assert len(requested) == 4
