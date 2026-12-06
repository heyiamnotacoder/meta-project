"""The site snapshot: built from evidence and fits, checked against the shared schema."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

import jsonschema

from meta_project.evidence import (
    EligibilityDecision,
    Escalation,
    IncludedStudy,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    SeedReproduction,
    StudyReport,
    UpdateNote,
)
from meta_project.reporting._outcome import (
    OutcomeAnalysis,
    OutcomeJson,
    TreatmentJson,
    outcome_json,
)
from meta_project.reporting._prisma import ScreeningJson, screening_summary
from meta_project.reporting._seed import SeedJson, seed_json
from meta_project.reporting._study_json import StudyJson

# The schema lives at the repository root because the site's TypeScript types are
# generated from the same file (spec #1, "Contracts"). The pipeline always runs from a
# checkout of this repository (the evidence store lives here too), so it is not packaged.
SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schema" / "snapshot.schema.json"
SNAPSHOT_FILE = "snapshot.json"
VERSIONS_DIR = "versions"


class SnapshotSchemaError(ValueError):
    """A snapshot does not match the shared JSON Schema, so it is not published."""


class UpdateNoteJson(TypedDict):
    version: str
    date: str
    facts: list[str]
    prose: str
    proseBy: str
    pipelineVersion: str
    pendingHumanCheck: NotRequired[Literal[True]]


class VersionJson(TypedDict):
    id: str
    date: str


class IncludedStudyJson(TypedDict):
    id: str
    label: str
    report: StudyReport
    registryIds: list[str]


class ProofOfConceptJson(TypedDict):
    since: str


class LivingMetaAnalysisJson(TypedDict):
    id: str
    title: str
    condition: str
    framework: Literal["frequentist", "bayesian"]
    outcomes: list[OutcomeJson]
    studies: list[IncludedStudyJson]
    screening: NotRequired[ScreeningJson]
    updates: list[UpdateNoteJson]
    version: NotRequired[VersionJson]
    seed: NotRequired[SeedJson]
    prospero: NotRequired[str]
    proofOfConcept: NotRequired[ProofOfConceptJson]


class Snapshot(TypedDict):
    schemaVersion: Literal[1]
    livingMetaAnalyses: list[LivingMetaAnalysisJson]


@dataclass(frozen=True)
class AnalysedLivingMetaAnalysis:
    definition: LivingMetaAnalysisDefinition
    studies: tuple[IncludedStudy, ...]
    outcomes: tuple[OutcomeAnalysis, ...]
    screening_ledger: tuple[LedgerEntry, ...] = ()
    update_notes: tuple[UpdateNote, ...] = ()
    """Oldest first."""
    screening_decisions: Mapping[str, EligibilityDecision] = field(default_factory=dict)
    """Each screened record's eligibility as it now stands, where an Escalation changed it
    (`EvidenceState.decision_for`). Records not listed keep their ledger decision."""
    seed_reproduction: SeedReproduction | None = None
    escalations: tuple[Escalation, ...] = ()
    """Every Escalation raised, open or resolved, so an Update Note can say who decided."""


def build_snapshot(analyses: tuple[AnalysedLivingMetaAnalysis, ...]) -> Snapshot:
    """The current snapshot: every Living Meta-analysis as the evidence and code give it now."""
    return {
        "schemaVersion": 1,
        "livingMetaAnalyses": [_living_meta_analysis(a) for a in analyses],
    }


def build_version_snapshot(
    analysis: AnalysedLivingMetaAnalysis, version: str, published: date
) -> Snapshot:
    """The frozen snapshot of one published version (ADR-0011), checked against the schema."""
    living_meta_analysis = _living_meta_analysis(analysis)
    living_meta_analysis["version"] = {"id": version, "date": published.isoformat()}
    snapshot: Snapshot = {"schemaVersion": 1, "livingMetaAnalyses": [living_meta_analysis]}
    check_snapshot(snapshot)
    return snapshot


def check_snapshot(snapshot: Mapping[str, Any]) -> None:
    """Raise `SnapshotSchemaError` unless `snapshot` matches the shared schema."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(snapshot, schema)
    except jsonschema.ValidationError as error:
        raise SnapshotSchemaError(error.message) from error


def write_snapshot(snapshot: Snapshot, out_dir: Path) -> Path:
    """Validate `snapshot` against the schema, then write it. Invalid snapshots are not written."""
    check_snapshot(snapshot)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / SNAPSHOT_FILE
    path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    return path


def write_version_snapshot(
    snapshot: Mapping[str, Any], living_meta_analysis_id: str, version: str, out_dir: Path
) -> Path:
    """Publish a frozen version as it was written, after checking it still matches the
    schema (ADR-0011: a schema change must keep every published version valid)."""
    check_snapshot(snapshot)
    path = out_dir / VERSIONS_DIR / living_meta_analysis_id / f"{version}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot, separators=(",", ":")) + "\n", encoding="utf-8")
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
        "updates": [_update_note(note) for note in reversed(analysis.update_notes)],
        "studies": [
            {
                "id": study.id,
                "label": study.label,
                "report": study.report,
                "registryIds": list(study.registry_ids),
            }
            for study in sorted(analysis.studies, key=lambda s: s.id)
        ],
    }
    if definition.prospero is not None:
        result["prospero"] = definition.prospero
    elif definition.proof_of_concept is not None:
        result["proofOfConcept"] = {"since": definition.proof_of_concept.on.isoformat()}
    if definition.seed is not None and analysis.seed_reproduction is not None:
        result["seed"] = seed_json(definition.seed, analysis.seed_reproduction)
    # Shown once the Living Meta-analysis is searched, or has a ledger to show.
    if definition.search is not None or analysis.screening_ledger:
        result["screening"] = screening_summary(
            analysis.screening_ledger, analysis.screening_decisions
        )
    return result


def _update_note(note: UpdateNote) -> UpdateNoteJson:
    result: UpdateNoteJson = {
        "version": note.version,
        "date": note.date.isoformat(),
        "facts": list(note.facts),
        "prose": note.prose,
        "proseBy": note.prose_by,
        "pipelineVersion": note.pipeline_version,
    }
    if note.pending_human_check:
        result["pendingHumanCheck"] = True
    return result
