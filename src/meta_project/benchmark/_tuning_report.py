"""Tuning Run reports (#94): one file per Living Meta-analysis, Prompt Set and set of
Batches in `benchmark/results/tuning/`, checked against the Benchmark schema's `TuningRun`.

The site's `benchmark.json` never collects them: tuning results stay off the public site
until the protocol is registered (ADR-0021).
"""

import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, TypedDict

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._report import (
    RecordVerdictJson,
    ScreeningScoreJson,
    StageRatesJson,
    record_verdicts_json,
    stage_rates_json,
    validate_against_schema,
)
from meta_project.benchmark._scoring import Disagreement, DisagreementKind, Stage
from meta_project.benchmark._tuning_run import KindScore, TuningResult
from meta_project.search import RecordKind

_PREFIX = "tuning--"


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


class TuningDisagreementJson(TypedDict):
    kind: DisagreementKind
    study: str | None
    stage: Stage
    referenceDecision: Literal["include", "exclude"] | None
    referenceReason: str | None
    records: list[RecordVerdictJson]


class TuningRunJson(TypedDict):
    livingMetaAnalysis: str
    promptSet: ScreeningPromptSetJson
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
    disagreements: list[TuningDisagreementJson]


class TuningReports:
    """The folder of Tuning Run reports, and the one place that knows whether a Living
    Meta-analysis's Held-out Batches have been scored."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def write(self, result: TuningResult) -> Path:
        """Write the report, replacing an earlier run of the same Prompt Set on the same
        Batches (git keeps the old one). The held-out report is never replaced."""
        report = tuning_run_json(result)
        validate_against_schema(report, "TuningRun")
        name = run_name(result.living_meta_analysis_id, result.prompt_set.id, result.batches)
        path = self.folder / f"{name}.json"
        earlier = self.held_out_report(result.living_meta_analysis_id)
        if result.held_out and earlier is not None:
            raise BenchmarkError(f"{earlier} already holds the held-out run; it is made once")
        self.folder.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def held_out_report(self, living_meta_analysis_id: str) -> Path | None:
        for path in sorted(self.folder.glob(f"{_PREFIX}{living_meta_analysis_id}--*.json")):
            if json.loads(path.read_text(encoding="utf-8")).get("heldOut") is True:
                return path
        return None


def run_name(living_meta_analysis_id: str, prompt_set_id: str, batches: Iterable[int]) -> str:
    """`tuning--<living meta-analysis>--<prompt set>--batches-<n>-<n>`: what names a Tuning
    Run's report and, by default, its run folder."""
    numbers = "-".join(str(n) for n in sorted(set(batches)))
    prompt_set = re.sub(r"[^a-z0-9]+", "-", prompt_set_id.lower()).strip("-")
    return f"{_PREFIX}{living_meta_analysis_id}--{prompt_set}--batches-{numbers}"


def tuning_run_json(result: TuningResult) -> TuningRunJson:
    prompt_set, score = result.prompt_set, result.score
    version = prompt_set.version
    signed_off = result.reference_signed_off
    return {
        "livingMetaAnalysis": result.living_meta_analysis_id,
        "promptSet": {
            "id": prompt_set.id,
            "fingerprint": prompt_set.fingerprint(),
            "locked": result.prompt_set_locked,
            "label": version.label,
            "triageModel": version.triage_model,
            "eligibilityModel": version.eligibility_model,
        },
        "batches": list(result.batches),
        "heldOut": result.held_out,
        "ranOn": result.ran_on.isoformat(),
        "codeVersion": result.code_version,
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


def _kind(score: KindScore) -> RecordKindScoreJson:
    return {
        "kind": score.kind,
        "recordsScreened": score.records_screened,
        "recordsHeldForHuman": score.records_held_for_human,
        "specificity": stage_rates_json(score.specificity),
    }


def _disagreement(d: Disagreement) -> TuningDisagreementJson:
    return {
        "kind": d.kind,
        "study": d.study,
        "stage": d.stage,
        "referenceDecision": d.reference_decision,
        "referenceReason": d.reference_reason,
        "records": record_verdicts_json(d.records),
    }
