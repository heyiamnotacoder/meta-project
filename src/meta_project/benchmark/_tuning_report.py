"""Tuning Run reports (ADR-0025): one file per Living Meta-analysis, stage, Prompt Set and
set of studies in `benchmark/results/tuning/`, checked against the shared schema. They stay
off the site until registration (ADR-0021): `build_benchmark_site_data` reads only the
results folder itself, never this one."""

import json
from pathlib import Path
from typing import Literal, TypedDict

import jsonschema

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_tuning import ExtractionTuningResult, ReferenceKind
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

Studies = Literal["tuning", "held-out"]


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
    studies: Studies
    ranOn: str
    codeVersion: str | None
    references: list[ReferenceScoreJson]


def extraction_tuning_report_path(
    results_dir: Path, living_meta_analysis_id: str, prompt_set_id: str, held_out: bool
) -> Path:
    studies: Studies = "held-out" if held_out else "tuning"
    name = f"extraction--{living_meta_analysis_id}--{prompt_set_id}--{studies}.json"
    return results_dir / TUNING_DIR / name


def held_out_extraction_reports(results_dir: Path, living_meta_analysis_id: str) -> list[Path]:
    """The held-out extraction reports of a Living Meta-analysis already written: there is
    to be one at most, so the held-out score is never tuned on (#89)."""
    pattern = f"extraction--{living_meta_analysis_id}--*--held-out.json"
    return sorted((results_dir / TUNING_DIR).glob(pattern))


def write_extraction_tuning_report(
    result: ExtractionTuningResult, results_dir: Path, code_version: str | None
) -> Path:
    """Write the report, replacing an earlier tuning report of the same Prompt Set (git keeps
    the old one). A held-out report is written once: a second is refused."""
    definition = result.definition
    path = extraction_tuning_report_path(
        results_dir, definition.id, result.prompt_set.prompt_set, result.held_out
    )
    if result.held_out and (earlier := held_out_extraction_reports(results_dir, definition.id)):
        raise BenchmarkError(
            f"{definition.id}'s held-out studies were already scored ({earlier[0].name}): "
            "they are scored once"
        )
    report: ExtractionTuningRunJson = {
        "livingMetaAnalysis": {"id": definition.id, "title": definition.title},
        "promptSet": {
            "id": result.prompt_set.prompt_set,
            "model": result.prompt_set.model,
            "locked": result.locked,
        },
        "studies": "held-out" if result.held_out else "tuning",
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
