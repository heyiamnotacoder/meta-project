"""Where an extraction Tuning Run's studies and their checked data come from (ADR-0025).

- **Reference extraction** (#98): `benchmark/reference/<living-meta-analysis>/extraction.json`
  names each reference-included study, the Record Snapshot record (#91) to extract it from,
  and whether it is a tuning or a held-out study; its checked data is a study file in the
  evidence store's format in `studies/` beside it.
- **Seed studies** of a back-test set (#22): each included study with the Seed's data in the
  evidence store, extracted from its journal report, fetched from PubMed by PMID.
"""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from meta_project.benchmark._back_test_set import (
    BackTestSet,
    BenchmarkError,
    SeedStudy,
    load_back_test_set,
)
from meta_project.benchmark._blind_extraction import JOINT_REPORT
from meta_project.benchmark._extraction_tuning import (
    SPLITS,
    ExtractionReference,
    Split,
    TuningStudy,
    Unavailable,
)
from meta_project.benchmark._record_snapshot import (
    RecordSnapshot,
    SnapshotRecord,
    read_record_snapshot,
)
from meta_project.evidence import (
    EvidenceError,
    EvidenceState,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    ScreenedRecord,
    read_study,
)
from meta_project.search import Record, RecordFetcher

REFERENCE_EXTRACTION_FILE = "extraction.json"
REFERENCE_STUDIES_DIR = "studies"


def load_reference_extraction(
    folder: Path,
    definition: LivingMetaAnalysisDefinition,
    snapshot: RecordSnapshot,
    split: Split,
) -> ExtractionReference:
    """The reference extraction's studies of one split, each with its snapshot record."""
    path = folder / REFERENCE_EXTRACTION_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = [_entry(e) for e in data["studies"]]
        living_meta_analysis = str(data["livingMetaAnalysis"])
    except (OSError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, BenchmarkError):
            raise BenchmarkError(f"{path}: {error}") from error
        raise BenchmarkError(f"{path}: not a readable reference extraction ({error!r})") from error
    if living_meta_analysis != definition.id:
        raise BenchmarkError(f"{path} is for {living_meta_analysis}, not {definition.id}")
    for key in ("study", "record"):
        counts = Counter(e[key] for e in entries)
        if duplicates := sorted(v for v, n in counts.items() if n > 1):
            raise BenchmarkError(f"{path}: a {key} is listed twice: {', '.join(duplicates)}")
    records = {r.key: r for r in snapshot.records}
    studies = []
    for entry in entries:
        if entry["split"] != split:
            continue
        frozen = records.get(entry["record"])
        if frozen is None:
            raise BenchmarkError(
                f"{path}: {entry['study']}'s record {entry['record']} is not in the Record Snapshot"
            )
        study = _reference_study(folder / REFERENCE_STUDIES_DIR, entry["study"], definition)
        studies.append(TuningStudy(study.label, study, _screened(frozen)))
    return ExtractionReference("reference_extraction", str(folder), tuple(studies))


def _entry(data: Mapping[str, Any]) -> dict[str, str]:
    for key in ("study", "record"):
        if not (isinstance(data.get(key), str) and data[key]):
            raise BenchmarkError(f"every study needs a {key} (text), got {data.get(key)!r}")
    if data.get("split") not in SPLITS:
        raise BenchmarkError(f"{data['study']}: split must be one of {SPLITS}")
    return {"study": data["study"], "record": data["record"], "split": data["split"]}


def _reference_study(
    folder: Path, study_id: str, definition: LivingMetaAnalysisDefinition
) -> IncludedStudy:
    path = folder / f"{study_id}.yaml"
    try:
        study = read_study(path, definition)
    except (OSError, EvidenceError) as error:
        raise BenchmarkError(f"{path}: not a readable reference study ({error})") from error
    if study.id != study_id:
        raise BenchmarkError(f"{path} holds {study.id!r}: a study's file is named for its id")
    return study


def seed_reference(
    back_test: BackTestSet, state: EvidenceState, pubmed: RecordFetcher
) -> ExtractionReference:
    """Every Seed-included study of `back_test` with the Seed's data in `state`, each with its
    journal report from PubMed: the first PMID the set lists for it (its main report) that
    no other study of the set shares. A report shared with another study is a joint report,
    not used, as in the back-test: extraction gives one study per record."""
    loaded = {s.id: s for s in state.studies}
    shared = Counter(pmid for s in back_test.studies for pmid in set(s.pmids))
    scored: list[tuple[str, IncludedStudy, SeedStudy, str | None]] = []
    for seed_study in back_test.studies:
        if seed_study.evidence_study is None:
            continue  # Excluded, or the Seed's data isn't loaded: screening only.
        if seed_study.evidence_study not in loaded:
            raise BenchmarkError(
                f"{seed_study.label}: {state.definition.id} has no study "
                f"{seed_study.evidence_study!r}"
            )
        own = next((p for p in seed_study.pmids if shared[p] == 1), None)
        scored.append((seed_study.label, loaded[seed_study.evidence_study], seed_study, own))
    fetched = {r.native_id: r for r in _fetch(pubmed, [p for *_, p in scored if p])}
    studies = []
    for label, reference, seed_study, pmid in scored:
        record: ScreenedRecord | Unavailable
        if pmid is None:
            why = JOINT_REPORT if seed_study.pmids else "The set gives no PMID to fetch it by."
            record = Unavailable(why)
        elif pmid not in fetched:
            record = Unavailable(f"PubMed no longer has PMID {pmid}.")
        else:
            record = _screened(fetched[pmid])
        studies.append(TuningStudy(label, reference, record))
    return ExtractionReference("seed", back_test.seed, tuple(studies))


def _fetch(pubmed: RecordFetcher, pmids: Sequence[str]) -> list[Record]:
    return pubmed.fetch(pmids) if pmids else []


def _screened(record: Record | SnapshotRecord) -> ScreenedRecord:
    key = record.key if isinstance(record, SnapshotRecord) else record.id
    return ScreenedRecord(
        id=key,
        source=record.source,
        kind=record.kind,
        title=record.title,
        entry_date=record.entry_date,
        pmid=record.pmid,
        doi=record.doi,
        registry_ids=record.registry_ids,
    )


def extraction_references(
    state: EvidenceState,
    split: Split,
    reference_root: Path,
    back_tests: Path,
    pubmed: RecordFetcher,
) -> list[ExtractionReference]:
    """Every reference a Tuning Run of `split` scores against: the reference extraction in
    `reference_root/<id>/` (beside its Record Snapshot), when there is one, and for the
    tuning studies also every back-test set in `back_tests` for this Living Meta-analysis.
    The Seed studies are a check from another window, never held out."""
    definition = state.definition
    references = []
    folder = reference_root / definition.id
    if (folder / REFERENCE_EXTRACTION_FILE).is_file():
        snapshot = read_record_snapshot(folder)
        references.append(load_reference_extraction(folder, definition, snapshot, split))
    elif split == "held-out":
        raise BenchmarkError(f"{definition.id} has no reference extraction ({folder}) yet")
    if split == "tuning":
        sets = (load_back_test_set(path) for path in sorted(back_tests.glob("*.json")))
        references += [
            seed_reference(back_test, state, pubmed)
            for back_test in sets
            if back_test.living_meta_analysis_id == definition.id
        ]
    if not references:
        raise BenchmarkError(f"{definition.id} has no reference extraction or back-test set")
    return references
