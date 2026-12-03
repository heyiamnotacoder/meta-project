"""Seam 1 under the Benchmark (#22): the real daily search, run blind on a past window.

The search source and LLM are in-memory fakes; the Living Meta-analysis definition is real
evidence-store YAML. The back-test must never touch that store (ADR-0006).
"""

import hashlib
import json
from datetime import date
from pathlib import Path

import jsonschema
import pytest

from meta_project import screening
from meta_project.benchmark import (
    BENCHMARK_FILE,
    BackTestSet,
    BenchmarkError,
    SeedStudy,
    build_benchmark_site_data,
    load_back_test_set,
    run_back_test,
    write_back_test_report,
)
from meta_project.evidence import EvidenceStore
from meta_project.llm import LlmReply, LlmRequest
from meta_project.search import Record, SearchWindow

LMA = "test-lma"
SEED_LAST_SEARCH = date(2023, 6, 29)
AS_OF = date(2021, 6, 29)
SCHEMA = Path(__file__).resolve().parents[1] / "schema" / "benchmark.schema.json"

DEFINITION = f"""\
id: {LMA}
title: Test Living Meta-analysis
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - id: placebo
    name: Placebo
outcomes:
  - id: responder
    name: Treatment response
    kind: binary
    effect_measure: OR
    better: higher
eligibility_rule: Randomised trials of any topical drug in people with the condition.
search:
  seed_last_search: {SEED_LAST_SEARCH.isoformat()}
  queries:
    pubmed: test condition AND randomized[tiab]
"""


def _store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / "evidence" / LMA
    folder.mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    return EvidenceStore(tmp_path / "evidence")


def _record(pmid: str, entry_date: date) -> Record:
    return Record(
        source="pubmed",
        native_id=pmid,
        title=f"Trial {pmid}",
        abstract=f"Abstract of trial {pmid}.",
        entry_date=entry_date,
        pmid=pmid,
    )


class FakePubMed:
    def __init__(self, records: list[Record]) -> None:
        self.records = records
        self.windows: list[SearchWindow] = []

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        self.windows.append(window)
        return [r for r in self.records if window.start <= r.entry_date <= window.end]


class FakeLlm:
    """Passes every record at triage and includes it, except PMID 3, which it excludes."""

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if request.model == screening.PIPELINE_VERSION.triage_model:
            return LlmReply({"decision": "pass", "reason": "Could be eligible."}, request.model)
        if request.subject == "pubmed:3":
            data = {"decision": "exclude", "exclusion_category": "other", "reason": "Pilot only."}
        else:
            data = {"decision": "include", "exclusion_category": "none", "reason": "Eligible."}
        return LlmReply(data, request.model)


BACK_TEST = BackTestSet(
    living_meta_analysis_id=LMA,
    seed="Test Seed 2024",
    as_of=AS_OF,
    through=SEED_LAST_SEARCH,
    studies=(
        SeedStudy("Found 2022", "include", None, pmids=("2",)),
        SeedStudy("Lost 2023", "include", None, pmids=("3",)),
    ),
)


def _digest(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_back_test_searches_only_the_blind_window_and_never_writes_the_real_store(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    before = _digest(tmp_path / "evidence")
    pubmed = FakePubMed(
        [
            _record("1", date(2021, 6, 28)),  # before the as-of date
            _record("2", AS_OF),
            _record("3", SEED_LAST_SEARCH),
            _record("4", date(2023, 6, 30)),  # after the Seed's last search
        ]
    )

    result = run_back_test(
        store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), ran_on=date(2026, 12, 3)
    )

    assert [e.record.id for e in result.ledger] == ["pubmed:2", "pubmed:3"]
    assert pubmed.windows[0].start == AS_OF
    assert pubmed.windows[-1].end == SEED_LAST_SEARCH
    assert result.score.sensitivity.overall.agreed == 1
    assert _digest(tmp_path / "evidence") == before


def test_reports_are_kept_per_pipeline_version_and_collected_for_the_site(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    results_dir = tmp_path / "benchmark" / "results"
    pubmed = FakePubMed([_record("2", AS_OF), _record("3", SEED_LAST_SEARCH)])
    for ran_on in (date(2026, 12, 3), date(2026, 12, 4)):
        result = run_back_test(store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), ran_on=ran_on)
        write_back_test_report(result, results_dir)

    site_file = build_benchmark_site_data(results_dir, tmp_path / "site")

    assert site_file.name == BENCHMARK_FILE
    data = json.loads(site_file.read_text(encoding="utf-8"))
    jsonschema.validate(data, json.loads(SCHEMA.read_text(encoding="utf-8")))
    # A re-run under the same Pipeline Version replaces that version's report.
    [report] = data["backTests"]
    assert report["ranOn"] == "2026-12-04"
    assert report["livingMetaAnalysis"] == {"id": LMA, "title": "Test Living Meta-analysis"}
    assert report["pipelineVersion"]["label"] == screening.PIPELINE_VERSION.label
    assert report["screening"]["sensitivity"]["overall"] == {"agreed": 1, "total": 2}
    assert [d["study"] for d in report["disagreements"]] == ["Lost 2023"]
    assert report["disagreements"][0]["records"] == [
        {
            "id": "pubmed:3",
            "title": "Trial 3",
            "decision": "excluded_at_eligibility",
            "reason": "Pilot only.",
        }
    ]


def test_a_back_test_set_must_give_the_seeds_reason_for_each_exclusion(tmp_path: Path) -> None:
    path = tmp_path / "set.json"
    path.write_text(
        json.dumps(
            {
                "livingMetaAnalysis": LMA,
                "seed": "Test Seed 2024",
                "asOf": "2021-06-29",
                "through": "2023-06-29",
                "studies": [{"label": "Excluded 2022", "seedDecision": "exclude", "pmids": ["9"]}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(BenchmarkError, match="reason"):
        load_back_test_set(path)
