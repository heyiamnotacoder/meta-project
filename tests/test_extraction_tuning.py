"""The extraction Tuning Run (#99, ADR-0025): a chosen extraction Prompt Set, run on fixed
studies and scored against checked data (a reference extraction, and the Seeds' own data).

Seam 1: the definition and reference studies are real evidence-format YAML, the model is a
scripted fake, and the source text comes from a fake provider.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from meta_project import extraction
from meta_project.benchmark import (
    BackTestSet,
    BenchmarkError,
    ExtractionReference,
    RecordedReplies,
    RecordSnapshot,
    SeedStudy,
    SnapshotRecord,
    build_benchmark_site_data,
    load_reference_extraction,
    run_extraction_tuning,
    seed_reference,
    write_extraction_tuning_report,
)
from meta_project.evidence import EvidenceStore, LivingMetaAnalysisDefinition, ScreenedRecord
from meta_project.llm import LlmReply, LlmRequest, UsageLimitReached
from meta_project.retrieval import Retriever, SourceText
from meta_project.search import Record

LMA = "tuning-lma"
TODAY = date(2026, 12, 7)
DEFINITION = f"""\
id: {LMA}
title: Tuning test
condition: Test condition
framework: frequentist
model:
  effects: common
reference_treatment: vehicle
treatments:
  - id: vehicle
    name: Vehicle
  - id: cream
    name: Cream 1%
outcomes:
  - id: clear
    name: Clear skin
    kind: binary
    effect_measure: OR
    better: higher
  - id: itch
    name: Itch NRS, change from baseline at week 16
    kind: continuous
    effect_measure: MD
    better: lower
eligibility_rule: Any topical drug vs vehicle.
"""
ROB2_LOW = {
    "overall": "low",
    "overall_support": "Every domain is low.",
    "domains": {
        d: {"level": "low", "support": "As reported."}
        for d in (
            "randomisation",
            "deviations_from_intended_interventions",
            "missing_outcome_data",
            "measurement_of_the_outcome",
            "selection_of_the_reported_result",
        )
    },
}
# Checked data, as the reference extraction (#98) keeps it: one file per study.
REFERENCE_STUDIES = {
    "binary-2025": """\
id: binary-2025
label: Binary 2025
design: parallel
outcomes:
  clear:
  - {treatment: cream, events: 30, total: 100}
  - {treatment: vehicle, events: 10, total: 100}
rob2:
  clear:
    overall: some-concerns
    domains:
      randomisation: low
      deviations_from_intended_interventions: some-concerns
      missing_outcome_data: low
      measurement_of_the_outcome: low
      selection_of_the_reported_result: low
""",
    "means-2025": """\
id: means-2025
label: Means 2025
design: parallel
outcomes:
  itch:
  - {treatment: cream, mean: -3.1, sd: 2.2, total: 150}
  - {treatment: vehicle, mean: -1.2, sd: 2.0, total: 148}
""",
    "cluster-2025": """\
id: cluster-2025
label: Cluster 2025
design: cluster
outcomes:
  itch:
    baseline: {treatment: vehicle}
    contrasts:
    - {treatment: cream, estimate: -1.9, se: 0.153}
""",
    "held-2025": """\
id: held-2025
label: Held 2025
design: parallel
outcomes:
  clear:
  - {treatment: cream, events: 12, total: 50}
  - {treatment: vehicle, events: 4, total: 50}
""",
}
SIGNED = {"by": "Maintainer", "date": "2026-12-10"}
"""Only a signed-off reference extraction is scored against (#98)."""
SPLIT = [
    {"study": "binary-2025", "record": "pubmed:1", "split": "tuning"},
    {"study": "means-2025", "record": "pubmed:2", "split": "tuning"},
    {"study": "cluster-2025", "record": "pubmed:3", "split": "tuning"},
    {"study": "held-2025", "record": "pubmed:4", "split": "held-out"},
]


def _snapshot_record(pmid: str) -> SnapshotRecord:
    return SnapshotRecord(
        key=f"pubmed:{pmid}",
        source="pubmed",
        native_id=pmid,
        kind="journal_article",
        title=f"Trial {pmid}",
        entry_date=date(2025, 3, 1),
        pmid=pmid,
        doi=None,
        registry_ids=(),
        abstract_sha256="0" * 64,
    )


SNAPSHOT = RecordSnapshot(
    living_meta_analysis_id=LMA,
    searched_from=date(2024, 1, 1),
    through=date(2026, 12, 5),
    taken_on=date(2026, 12, 6),
    queries={"pubmed": "test"},
    records=tuple(_snapshot_record(p) for p in "12345"),
)


def _binary(cream: int) -> dict[str, Any]:
    def arm(name: str, treatment: str, events: int) -> dict[str, Any]:
        return {
            "arm": name,
            "treatment": treatment,
            "new_treatment_name": "",
            "events": events,
            "total": 100,
        }

    return {
        "outcome": "clear",
        "arms": [arm("Cream", "cream", cream), arm("Vehicle", "vehicle", 10)],
        "first_period_arms": None,
        "estimate": None,
        "rob2": ROB2_LOW,
    }


def _means(cream: float, vehicle: float) -> dict[str, Any]:
    def arm(treatment: str, mean: float, sd: float, total: int) -> dict[str, Any]:
        return {
            "arm": treatment,
            "treatment": treatment,
            "new_treatment_name": "",
            "mean": mean,
            "sd": sd,
            "se": None,
            "ci_lower": None,
            "ci_upper": None,
            "total": total,
        }

    return {
        "outcome": "itch",
        "arms": [arm("cream", cream, 2.2, 150), arm("vehicle", vehicle, 2.0, 148)],
        "first_period_arms": None,
        "estimate": None,
        "rob2": ROB2_LOW,
        "score": "change_from_baseline",
        "score_differs": False,
    }


def _cluster_estimate() -> dict[str, Any]:
    return {
        "outcome": "itch",
        "arms": [],
        "first_period_arms": None,
        "estimate": {
            "treatment": "cream",
            "new_treatment_name": "",
            "versus": "vehicle",
            "versus_new_treatment_name": "",
            "measure": "mean_difference",
            "value": -1.9,
            "ci_lower": -2.2,
            "ci_upper": -1.6,
            "standard_error": None,
        },
        "rob2": ROB2_LOW,
        "score": "change_from_baseline",
        "score_differs": False,
    }


def _answer(design: str, outcome: dict[str, Any]) -> dict[str, Any]:
    return {
        "study_label": "A trial",
        "age_group": "adults",
        "ages": None,
        "design": {"kind": design, "mean_cluster_size": None, "icc": None},
        "outcomes": [outcome],
        "outcome_mismatches": [],
        "reported_without_numbers": [],
        "unmapped_arms": [],
    }


ANSWERS = {
    # The same counts as the reference: agrees.
    "pubmed:1": _answer("parallel", _binary(30)),
    # Cream within rounding, vehicle off by 0.3: different numbers.
    "pubmed:2": _answer("parallel", _means(-3.14, -1.5)),
    # A cluster-adjusted MD: SE (2.2 - 1.6) / 3.92 = 0.15306, within the reference's 0.153.
    "pubmed:3": _answer("cluster", _cluster_estimate()),
    "pubmed:4": _answer("parallel", _binary(12)),
    "pubmed:9": _answer("parallel", _binary(30)),
}


@dataclass
class ScriptedModel:
    """Answers each record from `ANSWERS`; stops (the plan's usage limit) after `limit`
    calls when given one. Records what it was asked."""

    limit: int | None = None
    asked: list[str] = field(default_factory=list)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if self.limit is not None and len(self.asked) >= self.limit:
            raise UsageLimitReached("The plan's usage limit is reached.")
        self.asked.append(request.subject)
        return LlmReply(ANSWERS[request.subject], request.model)


class FakeAbstracts:
    def find(self, record: ScreenedRecord) -> SourceText | None:
        return SourceText("abstract", record.id, f"Abstract of {record.title}.")


RETRIEVER = Retriever([FakeAbstracts()])


@pytest.fixture
def definition(tmp_path: Path) -> LivingMetaAnalysisDefinition:
    folder = tmp_path / "evidence" / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    return EvidenceStore(tmp_path / "evidence").load(LMA).definition


@pytest.fixture
def reference_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "reference" / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "extraction.json").write_text(
        json.dumps({"livingMetaAnalysis": LMA, "studies": SPLIT, "signedOff": SIGNED}),
        encoding="utf-8",
    )
    for study_id, text in REFERENCE_STUDIES.items():
        (folder / "studies" / f"{study_id}.yaml").write_text(text, encoding="utf-8")
    return folder


def _tuning(definition: LivingMetaAnalysisDefinition, folder: Path) -> list[ExtractionReference]:
    return [load_reference_extraction(folder, definition, SNAPSHOT, "tuning")]


def test_binary_continuous_and_contrast_level_data_are_scored_against_the_reference(
    definition: LivingMetaAnalysisDefinition, reference_folder: Path
) -> None:
    result = run_extraction_tuning(
        definition,
        _tuning(definition, reference_folder),
        extraction.LIVE_PROMPT_SET,
        ScriptedModel(),
        RETRIEVER,
        TODAY,
    )

    [score] = result.scores
    assert score.kind == "reference_extraction"
    assert score.extraction.studies == 3
    assert (score.extraction.outcomes.agreed, score.extraction.outcomes.total) == (2, 3)
    assert [(d.study, d.outcome, d.verdict) for d in score.extraction.disagreements] == [
        ("Means 2025", "itch", "different_numbers")
    ]
    # RoB 2 is reported where the reference judged it too.
    assert (score.rob.overall.agreed, score.rob.overall.total) == (0, 1)
    assert result.locked and result.studies == "tuning"
    assert result.version == extraction.EXTRACTION_VERSION


def test_a_stopped_run_resumes_without_extracting_any_study_twice(
    definition: LivingMetaAnalysisDefinition, reference_folder: Path, tmp_path: Path
) -> None:
    replies = tmp_path / "replies.jsonl"
    stopped = ScriptedModel(limit=2)
    with pytest.raises(UsageLimitReached):
        run_extraction_tuning(
            definition,
            _tuning(definition, reference_folder),
            extraction.LIVE_PROMPT_SET,
            RecordedReplies(replies, stopped),
            RETRIEVER,
            TODAY,
        )

    resumed = ScriptedModel()
    result = run_extraction_tuning(
        definition,
        _tuning(definition, reference_folder),
        extraction.LIVE_PROMPT_SET,
        RecordedReplies(replies, resumed),
        RETRIEVER,
        TODAY,
    )

    assert stopped.asked == ["pubmed:1", "pubmed:2"]
    assert resumed.asked == ["pubmed:3"]
    # A run killed while writing a reply loses only that reply.
    whole = replies.read_text(encoding="utf-8")
    replies.write_text(whole[: whole.rindex("{") + 20], encoding="utf-8")
    killed = ScriptedModel()
    run_extraction_tuning(
        definition,
        _tuning(definition, reference_folder),
        extraction.LIVE_PROMPT_SET,
        RecordedReplies(replies, killed),
        RETRIEVER,
        TODAY,
    )
    assert killed.asked == ["pubmed:3"]
    [score] = result.scores
    assert (score.extraction.outcomes.agreed, score.extraction.outcomes.total) == (2, 3)


def test_held_out_studies_are_refused_for_an_unlocked_prompt_set(
    definition: LivingMetaAnalysisDefinition, reference_folder: Path
) -> None:
    held_out = [load_reference_extraction(reference_folder, definition, SNAPSHOT, "held-out")]
    candidate = replace(extraction.LIVE_PROMPT_SET, id="extraction-candidate")
    model = ScriptedModel()

    with pytest.raises(BenchmarkError, match="not locked"):
        run_extraction_tuning(
            definition, held_out, candidate, model, RETRIEVER, TODAY, studies="held-out"
        )
    assert model.asked == []

    result = run_extraction_tuning(
        definition,
        held_out,
        extraction.LIVE_PROMPT_SET,
        model,
        RETRIEVER,
        TODAY,
        studies="held-out",
    )
    assert result.studies == "held-out"
    assert [s.label for s in held_out[0].studies] == ["Held 2025"]


def test_a_reference_extraction_must_name_snapshot_records(
    definition: LivingMetaAnalysisDefinition, reference_folder: Path
) -> None:
    split = [*SPLIT, {"study": "binary-2025", "record": "pubmed:77", "split": "tuning"}]
    (reference_folder / "extraction.json").write_text(
        json.dumps({"livingMetaAnalysis": LMA, "studies": split[1:], "signedOff": SIGNED}),
        encoding="utf-8",
    )

    with pytest.raises(BenchmarkError, match="pubmed:77 is not in the Record Snapshot"):
        load_reference_extraction(reference_folder, definition, SNAPSHOT, "tuning")


@dataclass
class FakePubMed:
    records: Mapping[str, Record]

    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        return [self.records[i] for i in native_ids if i in self.records]


def test_seed_studies_are_extracted_from_their_own_report_fetched_by_pmid(
    definition: LivingMetaAnalysisDefinition, tmp_path: Path
) -> None:
    studies = tmp_path / "evidence" / LMA / "studies"
    (studies / "binary-2025.yaml").write_text(REFERENCE_STUDIES["binary-2025"], encoding="utf-8")
    state = EvidenceStore(tmp_path / "evidence").load(LMA)
    back_test = BackTestSet(
        living_meta_analysis_id=LMA,
        seed="Test Seed 2024",
        as_of=date(2022, 1, 1),
        through=date(2024, 1, 1),
        studies=(
            SeedStudy("Own report", "include", None, pmids=("9",), evidence_study="binary-2025"),
            SeedStudy("Joint A", "include", None, pmids=("8",), evidence_study="binary-2025"),
            SeedStudy("Joint B", "include", None, pmids=("8",)),
            SeedStudy("Gone", "include", None, pmids=("7",), evidence_study="binary-2025"),
            SeedStudy("No data", "include", None, pmids=("6",)),
            SeedStudy("Excluded", "exclude", "Not randomised.", pmids=("5",)),
        ),
    )
    pubmed = FakePubMed(
        {"9": Record("pubmed", "9", "Trial 9", "Abstract.", date(2023, 1, 1), pmid="9")}
    )

    reference = seed_reference(back_test, state, pubmed)
    result = run_extraction_tuning(
        definition, [reference], extraction.LIVE_PROMPT_SET, ScriptedModel(), RETRIEVER, TODAY
    )

    [score] = result.scores
    assert (score.kind, score.source) == ("seed", "Test Seed 2024")
    assert score.extraction.studies == 1
    assert (score.extraction.outcomes.agreed, score.extraction.outcomes.total) == (1, 1)
    assert [(n.study, n.reason) for n in score.not_extracted] == [
        (
            "Joint A",
            "Only a joint report of several trials was included, and extraction gives "
            "one study per record.",
        ),
        ("Gone", "PubMed no longer has PMID 7."),
    ]
    report = json.loads(
        write_extraction_tuning_report(result, tmp_path / "results", "abc123").read_text()
    )
    assert [n["record"] for n in report["references"][0]["extraction"]["notExtracted"]] == [
        None,  # no record of its own to extract it from
        None,
    ]


def test_reports_go_to_the_tuning_folder_stay_off_the_site_and_held_out_is_written_once(
    definition: LivingMetaAnalysisDefinition, reference_folder: Path, tmp_path: Path
) -> None:
    results = tmp_path / "results"
    tuning = run_extraction_tuning(
        definition,
        _tuning(definition, reference_folder),
        extraction.LIVE_PROMPT_SET,
        ScriptedModel(),
        RETRIEVER,
        TODAY,
    )
    held_out = run_extraction_tuning(
        definition,
        [load_reference_extraction(reference_folder, definition, SNAPSHOT, "held-out")],
        extraction.LIVE_PROMPT_SET,
        ScriptedModel(),
        RETRIEVER,
        TODAY,
        studies="held-out",
    )

    path = write_extraction_tuning_report(tuning, results, "abc123")
    write_extraction_tuning_report(held_out, results, "abc123")

    live = extraction.LIVE_PROMPT_SET.id
    assert path == results / "tuning" / f"extraction--{LMA}--{live}--tuning.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["promptSet"] == {
        "id": live,
        "model": extraction.EXTRACTION_VERSION.model,
        "locked": True,
    }
    assert report["extractionRule"] == definition.extraction_rule
    [reference] = report["references"]
    assert reference["extraction"]["outcomes"] == {"agreed": 2, "total": 3}
    site = json.loads(build_benchmark_site_data(results, tmp_path / "site").read_text())
    assert site["backTests"] == [] and site["benchmarkRuns"] == []
    with pytest.raises(BenchmarkError, match="already scored"):
        write_extraction_tuning_report(held_out, results, "abc123")
