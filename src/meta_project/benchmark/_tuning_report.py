"""Tuning Run reports (ADR-0025, ADR-0027): one file per Living Meta-analysis, stage, Prompt
Set and set of inputs in `benchmark/results/tuning/`, checked against the shared schema. They
stay off the site until registration (ADR-0021): `build_benchmark_site_data` reads only the
results folder itself, never this one. Each stage's held-out report is written once."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, TypedDict

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_tuning import (
    ExtractionTuningResult,
    ReferenceKind,
    Split,
)
from meta_project.benchmark._report import (
    ExtractionAgreementJson,
    LivingMetaAnalysisRefJson,
    RecordVerdictJson,
    RobAgreementJson,
    ScreeningScoreJson,
    StageRatesJson,
    extraction_agreement_json,
    record_verdicts_json,
    rob_agreement_json,
    stage_rates_json,
    validate_against_schema,
)
from meta_project.benchmark._scoring import Disagreement, DisagreementKind, Stage
from meta_project.benchmark._screening_tuning import KindScore, ScreeningTuningResult
from meta_project.benchmark._seed_study_check import SeedStudyCheck
from meta_project.screening import PromptSet
from meta_project.search import RecordKind

TUNING_DIR = "tuning"


class PromptSetJson(TypedDict):
    id: str
    model: str
    locked: bool


class ReferenceScoreJson(TypedDict):
    kind: ReferenceKind
    source: str
    extraction: ExtractionAgreementJson
    rob: RobAgreementJson


class ExtractionTuningRunJson(TypedDict):
    livingMetaAnalysis: LivingMetaAnalysisRefJson
    promptSet: PromptSetJson
    extractionRule: str | None
    studies: Split
    ranOn: str
    codeVersion: str | None
    references: list[ReferenceScoreJson]


def extraction_tuning_report_path(
    results_dir: Path, living_meta_analysis_id: str, prompt_set_id: str, studies: Split
) -> Path:
    name = f"extraction--{living_meta_analysis_id}--{prompt_set_id}--{studies}.json"
    return results_dir / TUNING_DIR / name


def refuse_second_held_out(results_dir: Path, living_meta_analysis_id: str) -> None:
    """A Living Meta-analysis's held-out studies are scored once, so the held-out score is
    never tuned on (#89): refused while a held-out report is in `results_dir`."""
    _refuse_second(results_dir, "extraction", living_meta_analysis_id, "studies")


def refuse_second_screening_held_out(results_dir: Path, living_meta_analysis_id: str) -> None:
    """The same for its Held-out Batches."""
    _refuse_second(results_dir, "screening", living_meta_analysis_id, "Batches")


def _refuse_second(results_dir: Path, stage: str, lma: str, what: str) -> None:
    if earlier := sorted((results_dir / TUNING_DIR).glob(f"{stage}--{lma}--*--held-out.json")):
        raise BenchmarkError(
            f"{lma}'s held-out {what} were already scored ({earlier[0]}): they are scored once"
        )


def write_extraction_tuning_report(
    result: ExtractionTuningResult, results_dir: Path, code_version: str | None
) -> Path:
    """Write the report, replacing an earlier tuning report of the same Prompt Set (git keeps
    the old one). A held-out report is written once: a second is refused."""
    definition = result.definition
    path = extraction_tuning_report_path(
        results_dir, definition.id, result.version.prompt_set, result.studies
    )
    if result.studies == "held-out":
        refuse_second_held_out(results_dir, definition.id)
    report: ExtractionTuningRunJson = {
        "livingMetaAnalysis": {"id": definition.id, "title": definition.title},
        "promptSet": {
            "id": result.version.prompt_set,
            "model": result.version.model,
            "locked": result.locked,
        },
        "extractionRule": definition.extraction_rule,
        "studies": result.studies,
        "ranOn": result.ran_on.isoformat(),
        "codeVersion": code_version,
        "references": [
            {
                "kind": score.kind,
                "source": score.source,
                "extraction": extraction_agreement_json(score.extraction, score.not_extracted),
                "rob": rob_agreement_json(score.rob),
            }
            for score in result.scores
        ],
    }
    validate_against_schema(report, "ExtractionTuningRun")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


class ScreeningPromptSetJson(TypedDict):
    id: str
    fingerprint: str
    locked: bool
    label: str
    triageModel: str
    eligibilityModel: str


class SnapshotWindowJson(TypedDict):
    searchedFrom: str
    through: str
    takenOn: str


class SignOffJson(TypedDict):
    by: str
    date: str


class RecordKindScoreJson(TypedDict):
    kind: RecordKind
    recordsScreened: int
    recordsHeldForHuman: int
    specificity: StageRatesJson


class ScreeningDisagreementJson(TypedDict):
    kind: DisagreementKind
    study: str | None
    stage: Stage
    referenceDecision: Literal["include", "exclude"] | None
    referenceReason: str | None
    records: list[RecordVerdictJson]


class ScreeningTuningRunJson(TypedDict):
    livingMetaAnalysis: str
    promptSet: ScreeningPromptSetJson
    eligibilityRule: str
    batches: list[int]
    heldOut: bool
    ranOn: str
    codeVersion: str | None
    snapshot: SnapshotWindowJson
    referenceSignedOff: SignOffJson | None
    recordsScreened: int
    recordsHeldForHuman: int
    screening: ScreeningScoreJson
    byRecordKind: list[RecordKindScoreJson]
    abstractsChanged: list[str]
    abstractsUnavailable: list[str]
    disagreements: list[ScreeningDisagreementJson]


def screening_tuning_report_path(
    results_dir: Path,
    living_meta_analysis_id: str,
    prompt_set_id: str,
    batches: Iterable[int],
    held_out: bool,
) -> Path:
    """`screening--<lma>--<prompt set>--batches-1-2.json`, or `...--held-out.json` for the
    one run of every Held-out Batch."""
    which = "held-out" if held_out else "batches-" + "-".join(str(n) for n in sorted(batches))
    name = f"screening--{living_meta_analysis_id}--{prompt_set_id}--{which}.json"
    return results_dir / TUNING_DIR / name


def write_screening_tuning_report(
    result: ScreeningTuningResult, results_dir: Path, code_version: str | None
) -> Path:
    """Write the report, replacing an earlier run of the same Prompt Set on the same Batches
    (git keeps the old one). The held-out report is written once: a second is refused."""
    lma = result.living_meta_analysis_id
    if result.held_out:
        refuse_second_screening_held_out(results_dir, lma)
    report = screening_tuning_run_json(result, code_version)
    validate_against_schema(report, "ScreeningTuningRun")
    path = screening_tuning_report_path(
        results_dir, lma, result.prompt_set.id, result.batches, result.held_out
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def screening_tuning_run_json(
    result: ScreeningTuningResult, code_version: str | None
) -> ScreeningTuningRunJson:
    prompt_set, score = result.prompt_set, result.score
    signed_off = result.reference_signed_off
    return {
        "livingMetaAnalysis": result.living_meta_analysis_id,
        "promptSet": _screening_prompt_set(prompt_set, result.prompt_set_locked),
        "eligibilityRule": result.eligibility_rule,
        "batches": list(result.batches),
        "heldOut": result.held_out,
        "ranOn": result.ran_on.isoformat(),
        "codeVersion": code_version,
        "snapshot": {
            "searchedFrom": result.snapshot_window.start.isoformat(),
            "through": result.snapshot_window.end.isoformat(),
            "takenOn": result.snapshot_taken_on.isoformat(),
        },
        "referenceSignedOff": (
            None if signed_off is None else {"by": signed_off.by, "date": signed_off.on.isoformat()}
        ),
        "recordsScreened": score.records_screened,
        "recordsHeldForHuman": score.records_held_for_human,
        "screening": {
            "sensitivity": stage_rates_json(score.sensitivity),
            "specificity": stage_rates_json(score.specificity),
        },
        "byRecordKind": [_kind(k) for k in result.by_record_kind],
        "abstractsChanged": list(result.abstracts_changed),
        "abstractsUnavailable": list(result.abstracts_unavailable),
        "disagreements": [_disagreement(d) for d in score.disagreements],
    }


def _screening_prompt_set(prompt_set: PromptSet, locked: bool) -> ScreeningPromptSetJson:
    version = prompt_set.version
    return {
        "id": prompt_set.id,
        "fingerprint": prompt_set.fingerprint(),
        "locked": locked,
        "label": version.label,
        "triageModel": version.triage_model,
        "eligibilityModel": version.eligibility_model,
    }


class SeedStudyCheckJson(TypedDict):
    livingMetaAnalysis: str
    seed: str
    promptSet: ScreeningPromptSetJson
    eligibilityRule: str
    ranOn: str
    codeVersion: str | None
    recordsScreened: int
    sensitivity: StageRatesJson
    notChecked: list[str]
    lost: list[ScreeningDisagreementJson]


def seed_study_check_report_path(
    results_dir: Path, living_meta_analysis_id: str, prompt_set_id: str
) -> Path:
    """`seed-studies--<lma>--<prompt set>.json`, beside the Tuning Run reports."""
    name = f"seed-studies--{living_meta_analysis_id}--{prompt_set_id}.json"
    return results_dir / TUNING_DIR / name


def write_seed_study_check_report(
    check: SeedStudyCheck, results_dir: Path, code_version: str | None
) -> Path:
    """Write the report, replacing an earlier check of the same Prompt Set (git keeps it)."""
    lma = check.back_test.living_meta_analysis_id
    report: SeedStudyCheckJson = {
        "livingMetaAnalysis": lma,
        "seed": check.back_test.seed,
        "promptSet": _screening_prompt_set(check.prompt_set, check.prompt_set_locked),
        "eligibilityRule": check.eligibility_rule,
        "ranOn": check.ran_on.isoformat(),
        "codeVersion": code_version,
        "recordsScreened": check.score.records_screened,
        "sensitivity": stage_rates_json(check.score.sensitivity),
        "notChecked": list(check.not_checked),
        "lost": [_disagreement(d) for d in check.lost],
    }
    validate_against_schema(report, "SeedStudyCheck")
    path = seed_study_check_report_path(results_dir, lma, check.prompt_set.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _kind(score: KindScore) -> RecordKindScoreJson:
    return {
        "kind": score.kind,
        "recordsScreened": score.records_screened,
        "recordsHeldForHuman": score.records_held_for_human,
        "specificity": stage_rates_json(score.specificity),
    }


def _disagreement(d: Disagreement) -> ScreeningDisagreementJson:
    return {
        "kind": d.kind,
        "study": d.study,
        "stage": d.stage,
        "referenceDecision": d.reference_decision,
        "referenceReason": d.reference_reason,
        "records": record_verdicts_json(d.records),
    }
