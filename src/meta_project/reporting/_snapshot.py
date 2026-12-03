"""The site snapshot: built from evidence and fits, checked against the shared schema."""

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

import jsonschema

from meta_project.evidence import (
    EligibilityDecision,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    Outcome,
)
from meta_project.reporting._prisma import ScreeningJson, screening_summary
from meta_project.stats import Effects, NetworkFit

# The schema lives at the repository root because the site's TypeScript types are
# generated from the same file (spec #1, "Contracts"). The pipeline always runs from a
# checkout of this repository (the evidence store lives here too), so it is not packaged.
SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schema" / "snapshot.schema.json"
SNAPSHOT_FILE = "snapshot.json"


class SnapshotSchemaError(ValueError):
    """A snapshot does not match the shared JSON Schema, so it is not published."""


class TreatmentJson(TypedDict):
    id: str
    name: str


class EstimateJson(TypedDict):
    treatment: TreatmentJson
    estimate: float
    lower: float
    upper: float


class ModelJson(TypedDict):
    effects: Effects
    tau2: float


class OutcomeJson(TypedDict):
    id: str
    name: str
    effectMeasure: Literal["OR"]
    interval: Literal["confidence", "credible"]
    model: ModelJson
    studyCount: int
    reference: TreatmentJson
    estimates: list[EstimateJson]


class LivingMetaAnalysisJson(TypedDict):
    id: str
    title: str
    condition: str
    framework: Literal["frequentist", "bayesian"]
    outcomes: list[OutcomeJson]
    screening: NotRequired[ScreeningJson]


class Snapshot(TypedDict):
    schemaVersion: Literal[1]
    livingMetaAnalyses: list[LivingMetaAnalysisJson]


@dataclass(frozen=True)
class OutcomeAnalysis:
    """One Outcome's fitted network."""

    outcome: Outcome
    study_count: int
    fit: NetworkFit


@dataclass(frozen=True)
class AnalysedLivingMetaAnalysis:
    definition: LivingMetaAnalysisDefinition
    outcomes: tuple[OutcomeAnalysis, ...]
    screening_ledger: tuple[LedgerEntry, ...] = ()
    screening_decisions: Mapping[str, EligibilityDecision] = field(default_factory=dict)
    """Each screened record's eligibility as it now stands, where an Escalation changed it
    (`EvidenceState.decision_for`). Records not listed keep their ledger decision."""


def build_snapshot(analyses: tuple[AnalysedLivingMetaAnalysis, ...]) -> Snapshot:
    return {
        "schemaVersion": 1,
        "livingMetaAnalyses": [_living_meta_analysis(a) for a in analyses],
    }


def write_snapshot(snapshot: Snapshot, out_dir: Path) -> Path:
    """Validate `snapshot` against the schema, then write it. Invalid snapshots are not written."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(snapshot, schema)
    except jsonschema.ValidationError as error:
        raise SnapshotSchemaError(error.message) from error
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / SNAPSHOT_FILE
    path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    return path


def _living_meta_analysis(analysis: AnalysedLivingMetaAnalysis) -> LivingMetaAnalysisJson:
    definition = analysis.definition
    result: LivingMetaAnalysisJson = {
        "id": definition.id,
        "title": definition.title,
        "condition": definition.condition,
        "framework": definition.framework,
        "outcomes": [_outcome(definition, o) for o in analysis.outcomes],
    }
    # Shown once the Living Meta-analysis is searched, or has a ledger to show.
    if definition.search is not None or analysis.screening_ledger:
        result["screening"] = screening_summary(
            analysis.screening_ledger, analysis.screening_decisions
        )
    return result


def _outcome(definition: LivingMetaAnalysisDefinition, analysis: OutcomeAnalysis) -> OutcomeJson:
    fit = analysis.fit
    return {
        "id": analysis.outcome.id,
        "name": analysis.outcome.name,
        "effectMeasure": analysis.outcome.effect_measure,
        "interval": "confidence" if definition.framework == "frequentist" else "credible",
        "model": {"effects": definition.effects, "tau2": fit.tau2},
        "studyCount": analysis.study_count,
        "reference": _treatment(definition, fit.reference),
        "estimates": [
            {
                "treatment": _treatment(definition, effect.treatment),
                "estimate": math.exp(effect.log_estimate),
                "lower": math.exp(effect.lower),
                "upper": math.exp(effect.upper),
            }
            for effect in fit.effects
        ],
    }


def _treatment(definition: LivingMetaAnalysisDefinition, treatment_id: str) -> TreatmentJson:
    treatment = definition.treatment(treatment_id)
    return {"id": treatment.id, "name": treatment.name}
