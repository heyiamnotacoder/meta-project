"""Seam 1 under the Benchmark (#22): the real daily search, run blind on a past window.

The search source and LLM are in-memory fakes; the Living Meta-analysis definition is real
evidence-store YAML. The back-test must never touch that store (ADR-0008).
"""

import hashlib
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import jsonschema
import pytest

from meta_project import extraction, pipeline, screening
from meta_project.benchmark import (
    BENCHMARK_FILE,
    BackTestSet,
    BenchmarkError,
    Checkpoint,
    SeedStudy,
    build_benchmark_site_data,
    load_back_test_set,
    run_back_test,
    write_back_test_report,
)
from meta_project.evidence import EvidenceStore, ScreenedRecord
from meta_project.llm import LlmReply, LlmRequest, UsageLimitReached
from meta_project.retrieval import Retriever, SourceText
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
  - id: alfa
    name: Alfadrug
outcomes:
  - id: responder
    name: Treatment response
    kind: binary
    effect_measure: OR
    better: higher
eligibility_rule: Randomised trials of any topical drug in people with the condition.
"""
SEARCH = f"""\
search:
  seed_last_search: {SEED_LAST_SEARCH.isoformat()}
  queries:
    pubmed: test condition AND randomized[tiab]
    clinicaltrials.gov: test condition
"""
# The Seed's own data for "Found 2022", as Seed loading writes it (#9).
SEED_STUDY = """\
id: found-2022
label: Found 2022
design: parallel
outcomes:
  responder:
  - {treatment: alfa, events: 30, total: 100}
  - {treatment: placebo, events: 10, total: 100}
rob2:
  responder:
    overall: some-concerns
    domains:
      randomisation: low
      deviations_from_intended_interventions: some-concerns
      missing_outcome_data: low
      measurement_of_the_outcome: low
      selection_of_the_reported_result: low
"""
ROB2 = {
    "overall": "high",
    "overall_support": "Half the participants left.",
    "domains": {
        "randomisation": {"level": "low", "support": "Computer list."},
        "deviations_from_intended_interventions": {"level": "low", "support": "Blinded."},
        "missing_outcome_data": {"level": "high", "support": "Half the participants left."},
        "measurement_of_the_outcome": {"level": "low", "support": "Blinded assessors."},
        "selection_of_the_reported_result": {"level": "low", "support": "As registered."},
    },
}


def _store(tmp_path: Path, searched: bool = True) -> EvidenceStore:
    folder = tmp_path / "evidence" / LMA
    (folder / "studies").mkdir(parents=True)
    definition = DEFINITION + (SEARCH if searched else "")
    (folder / "living-meta-analysis.yaml").write_text(definition, encoding="utf-8")
    (folder / "studies" / "found-2022.yaml").write_text(SEED_STUDY, encoding="utf-8")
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
    """Passes every record at triage and includes it, except PMID 3, which it excludes.
    Extracts 31 of 100 responders on Alfadrug (the Seed has 30), and judges RoB 2 high."""

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if request.model == screening.SCREENING_VERSION.triage_model:
            return LlmReply({"decision": "pass", "reason": "Could be eligible."}, request.model)
        if request.system.startswith("You extract"):
            return LlmReply(_extraction_reply(), request.model)
        if request.subject == "pubmed:3":
            data = {"decision": "exclude", "exclusion_category": "other", "reason": "Pilot only."}
        else:
            data = {"decision": "include", "exclusion_category": "none", "reason": "Eligible."}
        return LlmReply(data, request.model)


def _extraction_reply() -> dict[str, object]:
    as_reported = {"first_period_arms": None, "estimate": None}
    arms = [
        {"arm": "Alfadrug", "treatment": "alfa", "events": 31, "total": 100},
        {"arm": "Vehicle", "treatment": "placebo", "events": 10, "total": 100},
    ]
    return {
        "study_label": "Found 2022",
        "age_group": "adults",
        "ages": None,
        "design": {"kind": "parallel", "mean_cluster_size": None, "icc": None},
        "outcomes": [{"outcome": "responder", "arms": arms, "rob2": ROB2} | as_reported],
        "reported_without_numbers": [],
        "unmapped_arms": [],
    }


class FakeAbstracts:
    """Has the abstract of every record except those in `missing`."""

    def __init__(self, missing: frozenset[str]) -> None:
        self.missing = missing

    def find(self, record: ScreenedRecord) -> SourceText | None:
        if record.id in self.missing:
            return None
        return SourceText("abstract", record.id, f"Abstract of {record.title}.")


def _retriever(missing: frozenset[str] = frozenset()) -> Retriever:
    return Retriever([FakeAbstracts(missing)])


BACK_TEST = BackTestSet(
    living_meta_analysis_id=LMA,
    seed="Test Seed 2024",
    as_of=AS_OF,
    through=SEED_LAST_SEARCH,
    studies=(
        SeedStudy("Found 2022", "include", None, pmids=("2",), evidence_study="found-2022"),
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
        store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), _retriever(), ran_on=date(2026, 12, 3)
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
        result = run_back_test(
            store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), _retriever(), ran_on=ran_on
        )
        write_back_test_report(result, results_dir)

    site_file = build_benchmark_site_data(results_dir, tmp_path / "site")

    assert site_file.name == BENCHMARK_FILE
    data = json.loads(site_file.read_text(encoding="utf-8"))
    jsonschema.validate(data, json.loads(SCHEMA.read_text(encoding="utf-8")))
    # A re-run under the same Pipeline Version replaces that version's report.
    [report] = data["backTests"]
    assert report["ranOn"] == "2026-12-04"
    assert report["livingMetaAnalysis"] == {"id": LMA, "title": "Test Living Meta-analysis"}
    assert report["pipelineVersion"]["label"] == pipeline.PIPELINE_VERSION.label
    # Only the sources the back-test runs are searched: ClinicalTrials.gov isn't blind.
    assert report["searchQueries"] == {"pubmed": "test condition AND randomized[tiab]"}
    assert (
        report["pipelineVersion"]["extractionPromptSet"] == extraction.EXTRACTION_VERSION.prompt_set
    )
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


def test_a_back_test_set_may_give_two_trials_the_report_they_share(tmp_path: Path) -> None:
    path = tmp_path / "set.json"
    path.write_text(
        json.dumps(
            {
                "livingMetaAnalysis": LMA,
                "seed": "Test Seed 2024",
                "asOf": "2021-06-29",
                "through": "2023-06-29",
                "studies": [
                    {"label": "Trial one", "seedDecision": "include", "pmids": ["9"]},
                    {"label": "Trial two", "seedDecision": "include", "pmids": ["9"]},
                ],
            }
        ),
        encoding="utf-8",
    )

    assert len(load_back_test_set(path).studies) == 2


def test_a_back_test_set_gives_each_registration_to_one_trial(tmp_path: Path) -> None:
    path = tmp_path / "set.json"
    path.write_text(
        json.dumps(
            {
                "livingMetaAnalysis": LMA,
                "seed": "Test Seed 2024",
                "asOf": "2021-06-29",
                "through": "2023-06-29",
                "studies": [
                    {"label": "Trial one", "seedDecision": "include", "registryIds": ["NCT1"]},
                    {"label": "Trial two", "seedDecision": "include", "registryIds": ["nct1"]},
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(BenchmarkError, match="NCT1"):
        load_back_test_set(path)


def test_each_kept_seed_study_is_extracted_blind_and_scored_against_the_seeds_data(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    before = _digest(tmp_path / "evidence")
    pubmed = FakePubMed([_record("2", AS_OF), _record("3", SEED_LAST_SEARCH)])

    result = run_back_test(
        store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), _retriever(), date(2026, 12, 5)
    )

    assert result.extraction.studies == 1
    assert (result.extraction.outcomes.agreed, result.extraction.outcomes.total) == (0, 1)
    assert (result.extraction.arms.agreed, result.extraction.arms.total) == (1, 2)
    [different] = result.extraction.disagreements
    assert (different.study, different.record, different.verdict) == (
        "Found 2022",
        "pubmed:2",
        "different_numbers",
    )
    assert (result.rob.overall.agreed, result.rob.overall.total) == (0, 1)
    overall = next(d for d in result.rob.disagreements if d.domain == "overall")
    assert (overall.reference, overall.pipeline, overall.support) == (
        "some-concerns",
        "high",
        "Half the participants left.",
    )
    assert _digest(tmp_path / "evidence") == before


def test_a_kept_seed_study_with_no_source_text_is_listed_as_not_extracted(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    pubmed = FakePubMed([_record("2", AS_OF)])

    result = run_back_test(
        store,
        BACK_TEST,
        {"pubmed": pubmed},
        FakeLlm(),
        _retriever(missing=frozenset({"pubmed:2"})),
        date(2026, 12, 5),
    )

    assert result.extraction.studies == 0
    [missing] = result.not_extracted
    assert (missing.study, missing.record) == ("Found 2022", "pubmed:2")
    assert "no source text" in missing.reason


def test_a_joint_report_of_two_trials_is_not_extracted_for_either(tmp_path: Path) -> None:
    # Extraction gives one study per record, so a paper reporting two trials can't be scored
    # against either trial's Seed data; it is listed instead.
    twins = replace(
        BACK_TEST,
        studies=(
            SeedStudy("Found 2022", "include", None, pmids=("2",), evidence_study="found-2022"),
            SeedStudy("Twin 2022", "include", None, pmids=("2",), evidence_study="found-2022"),
        ),
    )

    result = run_back_test(
        _store(tmp_path),
        twins,
        {"pubmed": FakePubMed([_record("2", AS_OF)])},
        FakeLlm(),
        _retriever(),
        date(2026, 12, 5),
    )

    assert result.score.sensitivity.overall.agreed == 2
    assert result.extraction.studies == 0
    assert [(n.study, n.record) for n in result.not_extracted] == [
        ("Found 2022", "pubmed:2"),
        ("Twin 2022", "pubmed:2"),
    ]
    assert all("several trials" in n.reason for n in result.not_extracted)


def test_a_living_meta_analysis_not_yet_searched_daily_is_back_tested_with_the_sets_queries(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path, searched=False)
    pubmed = FakePubMed([_record("2", AS_OF)])
    back_test = replace(BACK_TEST, queries={"pubmed": "the set's own query"})

    result = run_back_test(
        store, back_test, {"pubmed": pubmed}, FakeLlm(), _retriever(), date(2026, 12, 5)
    )

    assert result.queries == {"pubmed": "the set's own query"}
    assert [e.record.id for e in result.ledger] == ["pubmed:2"]
    with pytest.raises(BenchmarkError, match="Search Strategy"):
        run_back_test(
            _store(tmp_path / "searched"),
            back_test,
            {"pubmed": pubmed},
            FakeLlm(),
            _retriever(),
            date(2026, 12, 5),
        )


class StopsAt(FakeLlm):
    """Answers like FakeLlm until it is asked about `record`, then hits the plan's limit.
    Records which records it triaged."""

    def __init__(self, record: str | None = None) -> None:
        self.record = record
        self.triaged: list[str] = []

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if request.subject == self.record:
            raise UsageLimitReached("usage limit reached")
        if request.model == screening.SCREENING_VERSION.triage_model:
            self.triaged.append(request.subject)
        return super().complete_json(request)


def test_a_back_test_stopped_partway_resumes_from_its_checkpoint(tmp_path: Path) -> None:
    store = _store(tmp_path)
    before = _digest(tmp_path / "evidence")
    checkpoint = tmp_path / "checkpoints" / "test"
    pubmed = FakePubMed([_record("2", AS_OF), _record("3", SEED_LAST_SEARCH)])
    uninterrupted = run_back_test(
        store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), _retriever(), date(2026, 12, 6)
    )

    with pytest.raises(UsageLimitReached):
        run_back_test(
            store, BACK_TEST, {"pubmed": pubmed}, StopsAt("pubmed:3"), _retriever(),
            date(2026, 12, 6), checkpoint=Checkpoint(checkpoint),
        )  # fmt: skip
    resumed = StopsAt()
    result = run_back_test(
        store, BACK_TEST, {"pubmed": pubmed}, resumed, _retriever(), date(2026, 12, 6),
        checkpoint=Checkpoint(checkpoint),
    )  # fmt: skip

    assert resumed.triaged == ["pubmed:3"]  # pubmed:2 was screened before the stop
    assert (result.score, result.extraction, result.rob) == (
        uninterrupted.score,
        uninterrupted.extraction,
        uninterrupted.rob,
    )
    assert _digest(tmp_path / "evidence") == before


@pytest.mark.parametrize("changed", ["Pipeline Version", "window"])
def test_a_checkpoint_from_another_back_test_is_refused(tmp_path: Path, changed: str) -> None:
    store = _store(tmp_path)
    checkpoint = tmp_path / "checkpoint"
    pubmed = FakePubMed([_record("2", AS_OF)])
    run_back_test(
        store, BACK_TEST, {"pubmed": pubmed}, FakeLlm(), _retriever(), date(2026, 12, 6),
        checkpoint=Checkpoint(checkpoint),
    )  # fmt: skip
    back_test = BACK_TEST
    if changed == "window":
        back_test = replace(BACK_TEST, as_of=date(2022, 1, 1))
    else:
        for file in checkpoint.iterdir():
            label = screening.SCREENING_VERSION.label
            file.write_text(file.read_text().replace(label, "an older prompt set"))

    with pytest.raises(BenchmarkError, match="another back-test"):
        run_back_test(
            store, back_test, {"pubmed": pubmed}, FakeLlm(), _retriever(), date(2026, 12, 6),
            checkpoint=Checkpoint(checkpoint),
        )  # fmt: skip


def test_a_folder_that_is_not_a_checkpoint_is_never_written(tmp_path: Path) -> None:
    store = _store(tmp_path)
    before = _digest(tmp_path / "evidence")

    with pytest.raises(BenchmarkError, match="not a back-test checkpoint"):
        run_back_test(
            store, BACK_TEST, {"pubmed": FakePubMed([])}, FakeLlm(), _retriever(),
            date(2026, 12, 6), checkpoint=Checkpoint(tmp_path / "evidence" / LMA),
        )  # fmt: skip
    assert _digest(tmp_path / "evidence") == before


GOLDEN_REPORT = Path(__file__).resolve().parent / "fixtures" / "back-test" / "report.json"


def test_the_back_test_report_keeps_its_shape(tmp_path: Path) -> None:
    """The screening part of the report as it was before scoring was generalised to any
    reference standard (#94): a lost study, a kept record the Seed excluded and one the
    Seed never named."""
    back_test = replace(
        BACK_TEST,
        studies=(
            *BACK_TEST.studies,
            SeedStudy("Excluded 2022", "exclude", "A systemic drug.", pmids=("4",)),
        ),
    )
    pubmed = FakePubMed(
        [
            _record("2", AS_OF),
            _record("3", SEED_LAST_SEARCH),
            _record("4", date(2022, 1, 1)),
            _record("5", date(2022, 2, 1)),
        ]
    )
    result = run_back_test(
        _store(tmp_path), back_test, {"pubmed": pubmed}, FakeLlm(), _retriever(),
        ran_on=date(2026, 12, 7),
    )  # fmt: skip

    written = write_back_test_report(result, tmp_path / "results")

    report = json.loads(written.read_text(encoding="utf-8"))
    screening_part = ("recordsScreened", "recordsHeldForHuman", "screening", "disagreements")
    assert {k: report[k] for k in screening_part} == json.loads(
        GOLDEN_REPORT.read_text(encoding="utf-8")
    )
