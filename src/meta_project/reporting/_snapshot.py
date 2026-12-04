"""The site snapshot: built from evidence and fits, checked against the shared schema."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

import jsonschema

from meta_project.evidence import (
    EligibilityDecision,
    IncludedStudy,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    StudyReport,
)
from meta_project.reporting._certainty import RobJson, rob_json
from meta_project.reporting._outcome import (
    OutcomeAnalysis,
    OutcomeJson,
    StudyJson,
    TreatmentJson,
    outcome_json,
)
from meta_project.reporting._prisma import ScreeningJson, screening_summary

# The schema lives at the repository root because the site's TypeScript types are
# generated from the same file (spec #1, "Contracts"). The pipeline always runs from a
# checkout of this repository (the evidence store lives here too), so it is not packaged.
SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schema" / "snapshot.schema.json"
SNAPSHOT_FILE = "snapshot.json"


class SnapshotSchemaError(ValueError):
    """A snapshot does not match the shared JSON Schema, so it is not published."""


class IncludedStudyJson(TypedDict):
    id: str
    label: str
    report: StudyReport
    registryIds: list[str]
    rob: RobJson | None


class LivingMetaAnalysisJson(TypedDict):
    id: str
    title: str
    condition: str
    framework: Literal["frequentist", "bayesian"]
    outcomes: list[OutcomeJson]
    studies: list[IncludedStudyJson]
    screening: NotRequired[ScreeningJson]


class Snapshot(TypedDict):
    schemaVersion: Literal[1]
    livingMetaAnalyses: list[LivingMetaAnalysisJson]


@dataclass(frozen=True)
class AnalysedLivingMetaAnalysis:
    definition: LivingMetaAnalysisDefinition
    studies: tuple[IncludedStudy, ...]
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

    def treatment(treatment_id: str) -> TreatmentJson:
        found = definition.treatment(treatment_id)
        return {"id": found.id, "name": found.name}

    labels = {s.id: s.label for s in analysis.studies}

    def study(study_id: str) -> StudyJson:
        return {"id": study_id, "label": labels[study_id]}

    interval: Literal["confidence", "credible"] = (
        "confidence" if definition.framework == "frequentist" else "credible"
    )
    result: LivingMetaAnalysisJson = {
        "id": definition.id,
        "title": definition.title,
        "condition": definition.condition,
        "framework": definition.framework,
        "outcomes": [
            outcome_json(o, definition.effects, interval, treatment, study)
            for o in analysis.outcomes
        ],
        "studies": [
            {
                "id": study.id,
                "label": study.label,
                "report": study.report,
                "registryIds": list(study.registry_ids),
                "rob": None if study.rob is None else rob_json(study.rob),
            }
            for study in sorted(analysis.studies, key=lambda s: s.id)
        ],
    }
    # Shown once the Living Meta-analysis is searched, or has a ledger to show.
    if definition.search is not None or analysis.screening_ledger:
        result["screening"] = screening_summary(
            analysis.screening_ledger, analysis.screening_decisions
        )
    return result
