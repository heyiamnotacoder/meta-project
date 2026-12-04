"""Plain-text (YAML) evidence files (ADR-0001). Nothing outside `evidence` reads them.

Layout of one Living Meta-analysis:

    <root>/<id>/living-meta-analysis.yaml   the definition
    <root>/<id>/studies/<study>.yaml        one file per Included Study
    <root>/<id>/screening-ledger.jsonl      the Screening Ledger (ADR-0005)
    <root>/<id>/escalations/<escalation>.yaml  one file per Escalation (ADR-0009)
    <root>/<id>/update-notes/<version>.yaml  one Update Note per published version (ADR-0011)
    <root>/<id>/versions/<version>.json      the frozen site snapshot of that version

A study file holds arm-level data under `outcomes`, one entry per arm, of the Outcome's
kind:

    binary:      {treatment: <id>, events: <int>, total: <int>}
    continuous:  {treatment: <id>, mean: <number>, sd: <number>, total: <int>}

It may list Outcomes it reports without usable data, each with one sentence for the reader:

    not_extractable: {<outcome>: <why>}     reported, but no numbers could be extracted
    unusable_design: {<outcome>: <why>}     e.g. a crossover trial without paired data
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Literal, cast

import yaml

from meta_project.evidence._escalations import ESCALATIONS_DIR, read_escalations
from meta_project.evidence._ledger import LEDGER_FILE, read_ledger
from meta_project.evidence._types import (
    EFFECT_MEASURES,
    PURPOSES,
    SOURCE_KINDS,
    STUDY_REPORTS,
    ArmCount,
    ArmData,
    ArmMean,
    Direction,
    EffectMeasure,
    Effects,
    EvidenceError,
    EvidenceState,
    EvidenceUpdate,
    ExtractionProvenance,
    FrequentistStyle,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    Outcome,
    OutcomeKind,
    Purpose,
    ReportedWithoutData,
    SearchStrategy,
    SourceKind,
    StudyReport,
    Treatment,
    UpdateNote,
    without_superseded_registry_results,
)

DEFINITION_FILE = "living-meta-analysis.yaml"
STUDIES_DIR = "studies"
NO_DATA_KEYS: dict[str, NoDataReason] = {
    "not_extractable": "data-not-extractable",
    "unusable_design": "unusable-design",
}
NOTES_DIR = "update-notes"
VERSIONS_DIR = "versions"


def list_ids(root: Path) -> tuple[str, ...]:
    return tuple(sorted(p.parent.name for p in root.glob(f"*/{DEFINITION_FILE}")))


def read_state(root: Path, living_meta_analysis_id: str) -> EvidenceState:
    folder = root / living_meta_analysis_id
    with _malformed_as_evidence_error(folder):
        return _read_state(folder, living_meta_analysis_id)


def read_definition(root: Path, living_meta_analysis_id: str) -> LivingMetaAnalysisDefinition:
    folder = root / living_meta_analysis_id
    with _malformed_as_evidence_error(folder):
        return _read_definition(folder, living_meta_analysis_id)


@contextmanager
def _malformed_as_evidence_error(folder: Path) -> Iterator[None]:
    try:
        yield
    except EvidenceError:
        raise
    except (KeyError, TypeError, ValueError) as error:
        raise EvidenceError(f"{folder}: malformed evidence ({error!r})") from error


def _read_definition(folder: Path, living_meta_analysis_id: str) -> LivingMetaAnalysisDefinition:
    definition = _parse_definition(_read_yaml(folder / DEFINITION_FILE))
    if definition.id != living_meta_analysis_id:
        raise EvidenceError(f"{folder}: id {definition.id!r} does not match its folder")
    return definition


def _read_state(folder: Path, living_meta_analysis_id: str) -> EvidenceState:
    definition = _read_definition(folder, living_meta_analysis_id)
    # A Registry Result whose journal publication is also on file is replaced by it
    # (ADR-0007), even if its file has not been removed yet.
    studies = without_superseded_registry_results(
        _parse_study(data, definition, path) for path, data in _study_files(folder)
    )
    notes = sorted(
        (_parse_note(_read_yaml(path)) for path in (folder / NOTES_DIR).glob("*.yaml")),
        key=lambda note: (note.date, _version_order(note.version)),
    )
    return EvidenceState(
        definition=definition,
        studies=studies,
        screening_ledger=read_ledger(folder / LEDGER_FILE),
        update_notes=tuple(notes),
        escalations=read_escalations(folder / ESCALATIONS_DIR),
    )


def write_update(root: Path, living_meta_analysis_id: str, update: EvidenceUpdate) -> None:
    """Write one update: its studies, Update Note and frozen version, after checking all of
    them, so that a bad update writes nothing (ADR-0011)."""
    folder = root / living_meta_analysis_id
    before = read_state(root, living_meta_analysis_id)
    after = before.with_studies(update.studies)
    version = update.note.version
    if version in {note.version for note in before.update_notes}:
        raise EvidenceError(f"{folder}: version {version} is already published")
    new_ids = {s.id for s in after.studies} - {s.id for s in before.studies}
    new_files = {
        folder / STUDIES_DIR / f"{study.id}.yaml": _serialise_study(study)
        for study in after.studies
        if study.id in new_ids
    }
    for path, data in new_files.items():
        if path.exists():
            raise EvidenceError(f"{path}: a study file with this name already exists")
        _parse_study(data, before.definition, path)
    kept_ids = {s.id for s in after.studies}
    removed = [path for path, data in _study_files(folder) if str(data["id"]) not in kept_ids]

    for path, data in new_files.items():
        _write_yaml(path, data)
    for path in removed:
        path.unlink()
    _write_yaml(folder / NOTES_DIR / f"{version}.yaml", _serialise_note(update.note))
    versions = folder / VERSIONS_DIR
    versions.mkdir(exist_ok=True)
    (versions / f"{version}.json").write_text(
        json.dumps(update.snapshot, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def read_version(root: Path, living_meta_analysis_id: str, version: str) -> dict[str, Any]:
    path = root / living_meta_analysis_id / VERSIONS_DIR / f"{version}.json"
    if not path.is_file():
        raise EvidenceError(f"missing version file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvidenceError(f"{path}: expected a JSON object")
    return data


def _study_files(folder: Path) -> list[tuple[Path, dict[str, Any]]]:
    return [(path, _read_yaml(path)) for path in sorted((folder / STUDIES_DIR).glob("*.yaml"))]


def _write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8"
    )


def _version_order(version: str) -> int:
    """`2026-12-03` is the first update of the day, `2026-12-03-2` the second."""
    suffix = version[len("YYYY-MM-DD") + 1 :]
    return int(suffix) if suffix else 1


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EvidenceError(f"missing evidence file: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvidenceError(f"{path}: expected a mapping at the top level")
    return data


def _parse_definition(data: dict[str, Any]) -> LivingMetaAnalysisDefinition:
    framework = _one_of(data["framework"], ("frequentist",), "framework")
    effects = _one_of(data["model"]["effects"], ("common", "random"), "model.effects")
    style = _one_of(data["model"].get("style", "netmeta"), ("netmeta", "stata-reml"), "model.style")
    treatments = tuple(Treatment(id=str(t["id"]), name=str(t["name"])) for t in data["treatments"])
    outcomes = tuple(_parse_outcome(o) for o in data["outcomes"])
    reference = str(data["reference_treatment"])
    if reference not in {t.id for t in treatments}:
        raise EvidenceError(f"reference treatment {reference!r} is not a Treatment")
    eligibility_rule = data.get("eligibility_rule")
    search = _parse_search(data["search"]) if "search" in data else None
    if search is not None and not eligibility_rule:
        raise EvidenceError(
            "a Living Meta-analysis with a Search Strategy needs an eligibility_rule"
        )
    return LivingMetaAnalysisDefinition(
        id=str(data["id"]),
        title=str(data["title"]),
        condition=str(data["condition"]),
        framework=cast(Literal["frequentist"], framework),
        effects=cast(Effects, effects),
        reference_treatment=reference,
        treatments=treatments,
        outcomes=outcomes,
        eligibility_rule=None if eligibility_rule is None else str(eligibility_rule).strip(),
        search=search,
        style=cast(FrequentistStyle, style),
        purpose=cast(Purpose, _one_of(data.get("purpose", "live"), PURPOSES, "purpose")),
    )


def _parse_outcome(data: dict[str, Any]) -> Outcome:
    kind = cast(OutcomeKind, _one_of(data["kind"], tuple(EFFECT_MEASURES), "kind"))
    all_measures = tuple(m for measures in EFFECT_MEASURES.values() for m in measures)
    return Outcome(
        id=str(data["id"]),
        name=str(data["name"]),
        kind=kind,
        effect_measure=cast(
            EffectMeasure, _one_of(data["effect_measure"], all_measures, "effect_measure")
        ),
        better=cast(Direction, _one_of(data["better"], ("higher", "lower"), "better")),
    )


def _parse_search(data: dict[str, Any]) -> SearchStrategy:
    seed_last_search = data["seed_last_search"]
    if not isinstance(seed_last_search, date):
        raise EvidenceError("search.seed_last_search must be a date (YYYY-MM-DD)")
    queries = {str(source): str(query).strip() for source, query in data["queries"].items()}
    if not queries:
        raise EvidenceError("search.queries must name at least one source")
    return SearchStrategy(seed_last_search=seed_last_search, queries=queries)


def _parse_study(
    data: dict[str, Any], definition: LivingMetaAnalysisDefinition, path: Path
) -> IncludedStudy:
    treatment_ids = {t.id for t in definition.treatments}
    kinds = {o.id: o.kind for o in definition.outcomes}
    outcomes: dict[str, ArmData] = {}
    for outcome_id, arms in (data.get("outcomes") or {}).items():
        if outcome_id not in kinds:
            raise EvidenceError(f"{path}: unknown Outcome {outcome_id!r}")
        try:
            parsed = _parse_arms(kinds[outcome_id], arms)
        except EvidenceError as error:
            raise EvidenceError(f"{path}: Outcome {outcome_id!r}: {error}") from error
        for arm in parsed:
            if arm.treatment not in treatment_ids:
                raise EvidenceError(f"{path}: unknown Treatment {arm.treatment!r}")
        outcomes[str(outcome_id)] = parsed
    provenance = data.get("extraction")
    pmid = data.get("pmid")
    return IncludedStudy(
        id=str(data["id"]),
        label=str(data["label"]),
        outcomes=outcomes,
        pmid=_optional(pmid),
        registry_ids=_registry_ids(data.get("registry_ids", []), path),
        report=cast(
            StudyReport, _one_of(data.get("report", "journal_publication"), STUDY_REPORTS, "report")
        ),
        reported_without_data=_parse_without_data(data, outcomes, set(kinds), path),
        doi=_optional(data.get("doi")),
        extraction=None if provenance is None else _parse_provenance(provenance),
    )


_ARM_FIELDS: dict[OutcomeKind, set[str]] = {
    "binary": {"treatment", "events", "total"},
    "continuous": {"treatment", "mean", "sd", "total"},
}


def _parse_arms(kind: OutcomeKind, arms: list[dict[str, Any]]) -> ArmData:
    for arm in arms:
        if set(arm) != _ARM_FIELDS[kind]:
            raise EvidenceError(
                f"a {kind} Outcome's arms have exactly {sorted(_ARM_FIELDS[kind])}, "
                f"got {sorted(arm)}"
            )
    if kind == "binary":
        return tuple(_arm_count(a) for a in arms)
    return tuple(_arm_mean(a) for a in arms)


def _arm_count(data: dict[str, Any]) -> ArmCount:
    arm = ArmCount(str(data["treatment"]), int(data["events"]), int(data["total"]))
    if not 0 <= arm.events <= arm.total:
        raise EvidenceError("events must be between 0 and total")
    return arm


def _arm_mean(data: dict[str, Any]) -> ArmMean:
    arm = ArmMean(
        str(data["treatment"]), float(data["mean"]), float(data["sd"]), int(data["total"])
    )
    if not arm.sd > 0:
        raise EvidenceError(f"arm {arm.treatment!r}: the SD must be above 0, got {arm.sd}")
    if arm.total < 2:
        raise EvidenceError(f"arm {arm.treatment!r}: total must be at least 2, got {arm.total}")
    return arm


def _registry_ids(value: object, path: Path) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise EvidenceError(f"{path}: registry_ids must be a list")
    return tuple(str(i) for i in value)


def _parse_without_data(
    data: dict[str, Any],
    with_data: dict[str, ArmData],
    outcome_ids: set[str],
    path: Path,
) -> dict[str, ReportedWithoutData]:
    without: dict[str, ReportedWithoutData] = {}
    for key, reason in NO_DATA_KEYS.items():
        for outcome_id, detail in (data.get(key) or {}).items():
            if outcome_id not in outcome_ids:
                raise EvidenceError(f"{path}: unknown Outcome {outcome_id!r} in {key}")
            if outcome_id in with_data or outcome_id in without:
                raise EvidenceError(f"{path}: Outcome {outcome_id!r} is recorded twice")
            if not isinstance(detail, str) or not detail.strip():
                raise EvidenceError(f"{path}: {key}.{outcome_id} needs a sentence for the reader")
            without[str(outcome_id)] = ReportedWithoutData(reason, detail.strip())
    return without


def _parse_provenance(data: dict[str, Any]) -> ExtractionProvenance:
    extracted_on = data["extracted_on"]
    if not isinstance(extracted_on, date):
        raise EvidenceError("extraction.extracted_on must be a date (YYYY-MM-DD)")
    return ExtractionProvenance(
        record=str(data["record"]),
        source_kind=cast(SourceKind, _one_of(data["source_kind"], SOURCE_KINDS, "source_kind")),
        source_ref=str(data["source_ref"]),
        extracted_on=extracted_on,
        pipeline_version=str(data["pipeline_version"]),
        model=str(data["model"]),
    )


def _serialise_study(study: IncludedStudy) -> dict[str, Any]:
    data: dict[str, Any] = {"id": study.id, "label": study.label}
    for key, value in (("pmid", study.pmid), ("doi", study.doi)):
        if value is not None:
            data[key] = value
    if study.registry_ids:
        data["registry_ids"] = list(study.registry_ids)
    if study.report != "journal_publication":
        data["report"] = study.report
    data["outcomes"] = {
        outcome_id: [_serialise_arm(arm) for arm in arms]
        for outcome_id, arms in study.outcomes.items()
    }
    for key, reason in NO_DATA_KEYS.items():
        if without := {
            o: r.detail for o, r in study.reported_without_data.items() if r.reason == reason
        }:
            data[key] = without
    if (provenance := study.extraction) is not None:
        data["extraction"] = {
            "record": provenance.record,
            "source_kind": provenance.source_kind,
            "source_ref": provenance.source_ref,
            "extracted_on": provenance.extracted_on,
            "pipeline_version": provenance.pipeline_version,
            "model": provenance.model,
        }
    return data


def _parse_note(data: dict[str, Any]) -> UpdateNote:
    note_date = data["date"]
    if not isinstance(note_date, date):
        raise EvidenceError("an Update Note's date must be a date (YYYY-MM-DD)")
    return UpdateNote(
        version=str(data["version"]),
        date=note_date,
        facts=tuple(str(fact) for fact in data["facts"]),
        prose=str(data["prose"]),
        prose_by=str(data["prose_by"]),
        pipeline_version=str(data["pipeline_version"]),
    )


def _serialise_note(note: UpdateNote) -> dict[str, Any]:
    return {
        "version": note.version,
        "date": note.date,
        "facts": list(note.facts),
        "prose": note.prose,
        "prose_by": note.prose_by,
        "pipeline_version": note.pipeline_version,
    }


def _optional(value: object) -> str | None:
    return None if value is None else str(value)


def _one_of(value: object, allowed: tuple[str, ...], field: str) -> str:
    if value not in allowed:
        raise EvidenceError(f"{field} must be one of {allowed}, got {value!r}")
    return str(value)


def _serialise_arm(arm: ArmCount | ArmMean) -> dict[str, Any]:
    match arm:
        case ArmCount():
            return {"treatment": arm.treatment, "events": arm.events, "total": arm.total}
        case ArmMean():
            return {"treatment": arm.treatment, "mean": arm.mean, "sd": arm.sd, "total": arm.total}
