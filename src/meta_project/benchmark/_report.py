"""Back-test reports: one JSON file per Living Meta-analysis and Pipeline Version, and the
site's `benchmark.json` that collects them, both checked against the shared schema."""

import json
import re
from pathlib import Path
from typing import Literal, TypedDict

import jsonschema

from meta_project.benchmark._back_test import BackTestResult
from meta_project.benchmark._scoring import (
    Disagreement,
    DisagreementKind,
    Rate,
    RecordDecision,
    Stage,
    StageRates,
)

# At the repository root, beside the snapshot schema: the site's types come from it too.
SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schema" / "benchmark.schema.json"
BENCHMARK_FILE = "benchmark.json"


class RateJson(TypedDict):
    agreed: int
    total: int


class StageRatesJson(TypedDict):
    triage: RateJson
    eligibility: RateJson
    overall: RateJson


class ScreeningScoreJson(TypedDict):
    sensitivity: StageRatesJson
    specificity: StageRatesJson


class RecordVerdictJson(TypedDict):
    id: str
    title: str
    decision: RecordDecision
    reason: str


class DisagreementJson(TypedDict):
    kind: DisagreementKind
    study: str | None
    stage: Stage
    seedDecision: Literal["include", "exclude"] | None
    seedReason: str | None
    records: list[RecordVerdictJson]


class PipelineVersionJson(TypedDict):
    label: str
    promptSet: str
    triageModel: str
    eligibilityModel: str


class LivingMetaAnalysisRefJson(TypedDict):
    id: str
    title: str


class BackTestJson(TypedDict):
    livingMetaAnalysis: LivingMetaAnalysisRefJson
    seed: str
    asOf: str
    through: str
    ranOn: str
    pipelineVersion: PipelineVersionJson
    recordsScreened: int
    recordsHeldForHuman: int
    screening: ScreeningScoreJson
    disagreements: list[DisagreementJson]


class BenchmarkJson(TypedDict):
    schemaVersion: Literal[1]
    backTests: list[BackTestJson]


class BenchmarkSchemaError(ValueError):
    """A Benchmark report does not match the shared JSON Schema, so it is not written."""


def write_back_test_report(result: BackTestResult, results_dir: Path) -> Path:
    """Write the report, replacing any earlier one for the same Living Meta-analysis and
    Pipeline Version (git keeps the old one)."""
    report = back_test_json(result)
    _validate({"schemaVersion": 1, "backTests": [report]})
    version = re.sub(r"[^a-z0-9]+", "-", result.pipeline_version.label.lower()).strip("-")
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"back-test--{result.back_test.living_meta_analysis_id}--{version}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def build_benchmark_site_data(results_dir: Path, out_dir: Path) -> Path:
    """Collect every back-test report into the site's `benchmark.json`."""
    reports = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(results_dir.glob("back-test--*.json"))
    ]
    # By Living Meta-analysis, then newest run first.
    reports.sort(key=lambda r: r["ranOn"], reverse=True)
    reports.sort(key=lambda r: r["livingMetaAnalysis"]["id"])
    data: BenchmarkJson = {"schemaVersion": 1, "backTests": reports}
    _validate(data)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / BENCHMARK_FILE
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def back_test_json(result: BackTestResult) -> BackTestJson:
    version, score = result.pipeline_version, result.score
    return {
        "livingMetaAnalysis": {"id": result.definition.id, "title": result.definition.title},
        "seed": result.back_test.seed,
        "asOf": result.back_test.as_of.isoformat(),
        "through": result.back_test.through.isoformat(),
        "ranOn": result.ran_on.isoformat(),
        "pipelineVersion": {
            "label": version.label,
            "promptSet": version.prompt_set,
            "triageModel": version.triage_model,
            "eligibilityModel": version.eligibility_model,
        },
        "recordsScreened": score.records_screened,
        "recordsHeldForHuman": score.records_held_for_human,
        "screening": {
            "sensitivity": _stage_rates(score.sensitivity),
            "specificity": _stage_rates(score.specificity),
        },
        "disagreements": [_disagreement(d) for d in score.disagreements],
    }


def _stage_rates(rates: StageRates) -> StageRatesJson:
    return {
        "triage": _rate(rates.triage),
        "eligibility": _rate(rates.eligibility),
        "overall": _rate(rates.overall),
    }


def _rate(rate: Rate) -> RateJson:
    return {"agreed": rate.agreed, "total": rate.total}


def _disagreement(d: Disagreement) -> DisagreementJson:
    return {
        "kind": d.kind,
        "study": d.study,
        "stage": d.stage,
        "seedDecision": d.seed_decision,
        "seedReason": d.seed_reason,
        "records": [
            {"id": r.record_id, "title": r.title, "decision": r.decision, "reason": r.reason}
            for r in d.records
        ],
    }


def _validate(data: BenchmarkJson) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as error:
        raise BenchmarkSchemaError(error.message) from error
