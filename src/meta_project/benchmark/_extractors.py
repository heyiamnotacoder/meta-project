"""A reference extractor's work, read and checked (#98, ADR-0030).

Each extractor writes, on its own, one study file per planned study in the evidence
store's format, plus the Treatments new to the network its studies use:

    benchmark/reference/<living-meta-analysis>/extractors/<name>/studies/<study>.yaml
    benchmark/reference/<living-meta-analysis>/extractors/<name>/treatments.yaml

The two extractors' folders are named `extractor-1` and `extractor-2`: a verdict takes one
of them by that name (`_extraction_settling`).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_plan import (
    REFERENCE_STUDIES_DIR,
    TREATMENTS_FILE,
    ExtractionPlan,
)
from meta_project.benchmark._record_snapshot import RecordSnapshot
from meta_project.evidence import (
    EvidenceError,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    Treatment,
    parse_study,
    read_added_treatments,
    read_study_data,
    study_report,
    treatments_of,
)

ExtractorName = Literal["extractor-1", "extractor-2"]
EXTRACTOR_NAMES: tuple[ExtractorName, ...] = get_args(ExtractorName)
EXTRACTORS_DIR = "extractors"


def extractor_folder(reference: Path, name: ExtractorName) -> Path:
    return reference / EXTRACTORS_DIR / name


@dataclass(frozen=True)
class Extractor:
    """One extractor's work, read against the network plus its own new Treatments."""

    name: ExtractorName
    definition: LivingMetaAnalysisDefinition
    """The network the studies were read against, before the extractor's new Treatments."""
    studies: Mapping[str, IncludedStudy]
    raw: Mapping[str, Mapping[str, Any]]
    """Each study file as written."""
    treatments: tuple[Treatment, ...]


def check_extractions(
    plan: ExtractionPlan,
    definition: LivingMetaAnalysisDefinition,
    snapshot: RecordSnapshot,
    folder: Path,
    partial: bool = False,
) -> tuple[str, ...]:
    """Every problem with an extractor's work, empty when it is complete: a study file for
    each planned study (`partial` leaves out those not written yet) and for no other, each
    readable against the network plus the extractor's new Treatments, named for its id,
    with RoB 2 for every Outcome it gives data for and the report its record is (as the
    daily run sets it, whatever the source text), and every new Treatment used."""
    try:
        network, treatments = _network(definition, folder)
    except BenchmarkError as error:
        return (str(error),)
    kinds = {r.key: r.kind for r in snapshot.records}
    missing = [s.record for s in plan.studies if s.record not in kinds]
    if missing:
        return (f"records not in the Record Snapshot: {', '.join(missing)}",)
    reports = {s.study: study_report(kinds[s.record]) for s in plan.studies}
    problems: list[str] = []
    written: set[str] = set()
    used: set[str] = set()
    for path in _study_files(folder):
        written.add(path.stem)
        if path.stem not in reports:
            problems.append(f"{path.stem}: not planned for extraction")
            continue
        try:
            study = parse_study_file(path, read_study_file(path), network)
        except BenchmarkError as error:
            problems.append(f"{path.stem}: {error}")
            continue
        used.update(t for data in study.outcomes.values() for t in treatments_of(data))
        problems += [f"{path.stem}: {p}" for p in rob2_missing(study)]
        if study.report != reports[path.stem]:
            problems.append(f"{path.stem}: report is {reports[path.stem]}, as its record is")
    if not partial:
        problems += [f"{s}: no study file" for s in sorted(set(reports) - written)]
        problems += [
            f"{t.id}: a new Treatment no study uses" for t in treatments if t.id not in used
        ]
    return tuple(problems)


def rob2_missing(study: IncludedStudy) -> list[str]:
    """RoB 2 is judged for every Outcome a reference study gives data for (#19)."""
    missing = [o for o in study.outcomes if o not in study.rob2]
    return [f"no RoB 2 for {', '.join(missing)}"] if missing else []


def read_extractor(
    folder: Path,
    plan: ExtractionPlan,
    definition: LivingMetaAnalysisDefinition,
    snapshot: RecordSnapshot,
) -> Extractor:
    """An extractor's complete work, from its folder (`extractor-1` or `extractor-2`).
    Refused while `check_extractions` finds any problem, so only checked work is compared
    and settled."""
    name = next((n for n in EXTRACTOR_NAMES if n == folder.name), None)
    if name is None:
        raise BenchmarkError(f"{folder}: an extractor's folder is {' or '.join(EXTRACTOR_NAMES)}")
    if problems := check_extractions(plan, definition, snapshot, folder):
        raise BenchmarkError(f"{folder} is not complete: {'; '.join(problems)}")
    network, treatments = _network(definition, folder)
    paths = _study_files(folder)
    raw = {path.stem: read_study_file(path) for path in paths}
    studies = {path.stem: parse_study_file(path, raw[path.stem], network) for path in paths}
    return Extractor(name, definition, studies, raw, treatments)


def read_study_file(path: Path) -> dict[str, Any]:
    try:
        return read_study_data(path)
    except EvidenceError as error:
        raise BenchmarkError(str(error)) from error


def parse_study_file(
    path: Path, data: Mapping[str, Any], network: LivingMetaAnalysisDefinition
) -> IncludedStudy:
    """A study file's content, checked against `network`; its file is named for its id."""
    try:
        study = parse_study(data, network, path)
    except EvidenceError as error:
        raise BenchmarkError(str(error)) from error
    if study.id != path.stem:
        raise BenchmarkError(f"{path} holds {study.id!r}: a study's file is named for its id")
    return study


def _network(
    definition: LivingMetaAnalysisDefinition, folder: Path
) -> tuple[LivingMetaAnalysisDefinition, tuple[Treatment, ...]]:
    try:
        treatments = read_added_treatments(folder / TREATMENTS_FILE)
        return definition.with_treatments(treatments), treatments
    except (EvidenceError, KeyError, TypeError) as error:
        raise BenchmarkError(f"{folder / TREATMENTS_FILE}: {error}") from error


def _study_files(folder: Path) -> list[Path]:
    return sorted((folder / REFERENCE_STUDIES_DIR).glob("*.yaml"))
