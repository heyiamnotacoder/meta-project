"""Tuning Run reports (ADR-0025): one file per Living Meta-analysis, stage, Prompt Set and
set of studies in `benchmark/results/tuning/`, checked against the shared schema. They stay
off the site until registration (ADR-0021): `build_benchmark_site_data` reads only the
results folder itself, never this one."""

import json
from pathlib import Path
from typing import TypedDict

import jsonschema

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_tuning import (
    ExtractionTuningResult,
    ReferenceKind,
    Split,
)
from meta_project.benchmark._report import (
    SCHEMA_PATH,
    BenchmarkSchemaError,
    ExtractionAgreementJson,
    LivingMetaAnalysisRefJson,
    RobAgreementJson,
    extraction_agreement_json,
    rob_agreement_json,
)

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
    pattern = f"extraction--{living_meta_analysis_id}--*--held-out.json"
    if earlier := sorted((results_dir / TUNING_DIR).glob(pattern)):
        raise BenchmarkError(
            f"{living_meta_analysis_id}'s held-out studies were already scored ({earlier[0]}): "
            "they are scored once"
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
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(
            report, {"$defs": schema["$defs"], "$ref": "#/$defs/ExtractionTuningRun"}
        )
    except jsonschema.ValidationError as error:
        raise BenchmarkSchemaError(error.message) from error
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
