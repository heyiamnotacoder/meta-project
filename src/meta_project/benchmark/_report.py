"""Benchmark reports and the site's `benchmark.json` that collects them, all checked against
the shared schema: back-tests, one file per Living Meta-analysis and Pipeline Version, and
Benchmark runs (Dummy Studies and statistics), one file per Pipeline Version."""

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, TypedDict

import jsonschema

from meta_project.benchmark._back_test import BackTestResult
from meta_project.benchmark._blind_extraction import NotExtracted
from meta_project.benchmark._extraction_agreement import (
    ExtractionAgreementScore,
    OutcomeComparison,
    OutcomeVerdict,
)
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._rob_agreement import Agreement, RobAgreementScore
from meta_project.benchmark._run import BenchmarkRun
from meta_project.benchmark._run_report import BenchmarkRunJson, benchmark_run_json
from meta_project.benchmark._scoring import (
    Disagreement,
    DisagreementKind,
    Rate,
    RecordDecision,
    RecordVerdict,
    Stage,
    StageRates,
)
from meta_project.benchmark._versions import PipelineVersionJson, pipeline_version_json
from meta_project.evidence import ArmCount, ArmMean, ContrastData, OutcomeData
from meta_project.pipeline import PipelineVersion

# At the repository root, beside the snapshot schema: the site's types come from it too.
SCHEMA_PATH = REPO_ROOT / "schema" / "benchmark.schema.json"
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
    kind: Literal["missed_included_study", "kept_record_seed_did_not_include"]
    study: str | None
    stage: Stage
    seedDecision: Literal["include", "exclude"] | None
    seedReason: str | None
    records: list[RecordVerdictJson]


class CountArmJson(TypedDict):
    treatment: str
    events: int
    total: int


class MeanArmJson(TypedDict):
    treatment: str
    mean: float
    sd: float
    total: int


class ContrastJson(TypedDict):
    treatment: str
    versus: str
    """The baseline arm the estimate is against."""
    estimate: float
    standardError: float
    versusStandardError: float | None
    """The baseline arm's own standard error (the contrasts' covariance), where given."""


DataRowJson = CountArmJson | MeanArmJson | ContrastJson


class NotExtractedJson(TypedDict):
    study: str
    record: str | None
    """None when the study had no record to extract it from."""
    reason: str


class ExtractionDisagreementJson(TypedDict):
    study: str
    record: str
    outcome: str
    verdict: OutcomeVerdict
    reference: list[DataRowJson]
    pipeline: list[DataRowJson]
    note: str | None
    referenceNote: str | None


class ExtractionAgreementJson(TypedDict):
    studies: int
    outcomes: RateJson
    arms: RateJson
    notExtracted: list[NotExtractedJson]
    disagreements: list[ExtractionDisagreementJson]


class AgreementJson(TypedDict):
    agreed: int
    total: int
    kappa: float | None


class DomainAgreementJson(AgreementJson):
    domain: str


class RobDisagreementJson(TypedDict):
    study: str
    outcome: str
    domain: str
    reference: str
    pipeline: str
    support: str | None


class RobAgreementJson(TypedDict):
    overall: AgreementJson
    domains: list[DomainAgreementJson]
    disagreements: list[RobDisagreementJson]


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
    searchQueries: dict[str, str]
    recordsScreened: int
    recordsHeldForHuman: int
    screening: ScreeningScoreJson
    disagreements: list[DisagreementJson]
    extraction: ExtractionAgreementJson
    rob: RobAgreementJson


class BenchmarkJson(TypedDict):
    schemaVersion: Literal[1]
    backTests: list[BackTestJson]
    benchmarkRuns: list[BenchmarkRunJson]


class BenchmarkSchemaError(ValueError):
    """A Benchmark report does not match the shared JSON Schema, so it is not written."""


def write_back_test_report(result: BackTestResult, results_dir: Path) -> Path:
    """Write the report, replacing any earlier one for the same Living Meta-analysis and
    Pipeline Version (git keeps the old one)."""
    report = back_test_json(result)
    validate_against_schema({"schemaVersion": 1, "backTests": [report], "benchmarkRuns": []})
    name = (
        f"back-test--{result.back_test.living_meta_analysis_id}--{_slug(result.pipeline_version)}"
    )
    return _write(report, results_dir / f"{name}.json")


def write_benchmark_run_report(run: BenchmarkRun, results_dir: Path) -> Path:
    """Write the Dummy Study and statistics report, replacing any earlier one for the same
    Pipeline Version (git keeps the old one)."""
    report = benchmark_run_json(run)
    validate_against_schema({"schemaVersion": 1, "backTests": [], "benchmarkRuns": [report]})
    return _write(report, results_dir / f"benchmark-run--{_slug(run.pipeline_version)}.json")


def _slug(version: PipelineVersion) -> str:
    return re.sub(r"[^a-z0-9]+", "-", version.label.lower()).strip("-")


def _write(report: Mapping[str, object], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def build_benchmark_site_data(results_dir: Path, out_dir: Path) -> Path:
    """Collect every report into the site's `benchmark.json`."""
    back_tests = _read_all(results_dir, "back-test--*.json")
    # By Living Meta-analysis, then newest run first.
    back_tests.sort(key=lambda r: r["ranOn"], reverse=True)
    back_tests.sort(key=lambda r: r["livingMetaAnalysis"]["id"])
    runs = _read_all(results_dir, "benchmark-run--*.json")
    runs.sort(key=lambda r: (r["ranOn"], r["pipelineVersion"]["label"]), reverse=True)
    data: BenchmarkJson = {"schemaVersion": 1, "backTests": back_tests, "benchmarkRuns": runs}
    validate_against_schema(data)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / BENCHMARK_FILE
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _read_all(results_dir: Path, pattern: str) -> list[Any]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(results_dir.glob(pattern))]


def back_test_json(result: BackTestResult) -> BackTestJson:
    version, score = result.pipeline_version, result.score
    return {
        "livingMetaAnalysis": {"id": result.definition.id, "title": result.definition.title},
        "seed": result.back_test.seed,
        "asOf": result.back_test.as_of.isoformat(),
        "through": result.back_test.through.isoformat(),
        "ranOn": result.ran_on.isoformat(),
        "pipelineVersion": pipeline_version_json(version),
        "searchQueries": dict(result.queries),
        "recordsScreened": score.records_screened,
        "recordsHeldForHuman": score.records_held_for_human,
        "screening": {
            "sensitivity": stage_rates_json(score.sensitivity),
            "specificity": stage_rates_json(score.specificity),
        },
        "disagreements": [_disagreement(d) for d in score.disagreements],
        "extraction": extraction_agreement_json(result.extraction, result.not_extracted),
        "rob": rob_agreement_json(result.rob),
    }


def extraction_agreement_json(
    score: ExtractionAgreementScore, not_extracted: Sequence[NotExtracted]
) -> ExtractionAgreementJson:
    return {
        "studies": score.studies,
        "outcomes": rate_json(score.outcomes),
        "arms": rate_json(score.arms),
        "notExtracted": [
            {"study": n.study, "record": n.record or None, "reason": n.reason}
            for n in not_extracted
        ],
        "disagreements": [_outcome_comparison(c) for c in score.disagreements],
    }


def _outcome_comparison(c: OutcomeComparison) -> ExtractionDisagreementJson:
    return {
        "study": c.study,
        "record": c.record,
        "outcome": c.outcome,
        "verdict": c.verdict,
        "reference": _rows(c.reference),
        "pipeline": _rows(c.pipeline),
        "note": c.note,
        "referenceNote": c.reference_note,
    }


def _rows(data: OutcomeData | None) -> list[DataRowJson]:
    """One row per arm, or per contrast for contrast-level data; none without data."""
    if data is None:
        return []
    if isinstance(data, ContrastData):
        return [
            {
                "treatment": c.treatment,
                "versus": data.baseline.treatment,
                "estimate": c.estimate,
                "standardError": c.standard_error,
                "versusStandardError": data.baseline.standard_error,
            }
            for c in data.contrasts
        ]
    return [_arm(arm) for arm in data]


def _arm(arm: ArmCount | ArmMean) -> CountArmJson | MeanArmJson:
    if isinstance(arm, ArmCount):
        return {"treatment": arm.treatment, "events": arm.events, "total": arm.total}
    return {"treatment": arm.treatment, "mean": arm.mean, "sd": arm.sd, "total": arm.total}


def rob_agreement_json(score: RobAgreementScore) -> RobAgreementJson:
    return {
        "overall": _agreement(score.overall),
        "domains": [
            {"domain": domain, **_agreement(agreement)}
            for domain, agreement in score.domains.items()
        ],
        "disagreements": [
            {
                "study": d.study,
                "outcome": d.outcome,
                "domain": d.domain,
                "reference": d.reference,
                "pipeline": d.pipeline,
                "support": d.support,
            }
            for d in score.disagreements
        ],
    }


def _agreement(agreement: Agreement) -> AgreementJson:
    return {"agreed": agreement.agreed, "total": agreement.total, "kappa": agreement.kappa}


def stage_rates_json(rates: StageRates) -> StageRatesJson:
    return {
        "triage": rate_json(rates.triage),
        "eligibility": rate_json(rates.eligibility),
        "overall": rate_json(rates.overall),
    }


def rate_json(rate: Rate) -> RateJson:
    return {"agreed": rate.agreed, "total": rate.total}


_BACK_TEST_KIND: dict[
    DisagreementKind, Literal["missed_included_study", "kept_record_seed_did_not_include"]
] = {
    "missed_included_study": "missed_included_study",
    "kept_record_not_included": "kept_record_seed_did_not_include",
}
"""A back-test's reference standard is the Seed, and its report says so."""


def _disagreement(d: Disagreement) -> DisagreementJson:
    return {
        "kind": _BACK_TEST_KIND[d.kind],
        "study": d.study,
        "stage": d.stage,
        "seedDecision": d.reference_decision,
        "seedReason": d.reference_reason,
        "records": record_verdicts_json(d.records),
    }


def record_verdicts_json(records: Sequence[RecordVerdict]) -> list[RecordVerdictJson]:
    return [
        {"id": r.record_id, "title": r.title, "decision": r.decision, "reason": r.reason}
        for r in records
    ]


def validate_against_schema(data: Mapping[str, Any], definition: str | None = None) -> None:
    """Check `data` against the Benchmark schema, or against one of its `$defs`."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    if definition is not None:
        schema = {"$ref": f"#/$defs/{definition}", "$defs": schema["$defs"]}
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as error:
        raise BenchmarkSchemaError(error.message) from error
