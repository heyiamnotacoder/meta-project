"""Where an extraction Tuning Run's studies and their checked data come from (ADR-0025).

- **Reference extraction** (#98): `benchmark/reference/<living-meta-analysis>/extraction.json`
  names each reference-included study, the Record Snapshot record (#91) to extract it from,
  and whether it is a tuning or a held-out study; its checked data is a study file in the
  evidence store's format in `studies/` beside it.
- **Seed studies** of a back-test set (#22): each included study with the Seed's data in the
  evidence store, extracted from its journal report, fetched from PubMed by PMID.
"""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from meta_project.benchmark._back_test_set import (
    BackTestSet,
    BenchmarkError,
    SeedStudy,
    load_back_test_set,
)
from meta_project.benchmark._blind_extraction import JOINT_REPORT
from meta_project.benchmark._extraction_plan import (
    REFERENCE_EXTRACTION_FILE,
    REFERENCE_STUDIES_DIR,
    TREATMENTS_FILE,
    read_extraction_plan,
)
from meta_project.benchmark._extraction_tuning import (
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
    Treatment,
    read_added_treatments,
    read_study,
)
from meta_project.search import Record, RecordFetcher


def load_reference_extraction(
    folder: Path,
    definition: LivingMetaAnalysisDefinition,
    snapshot: RecordSnapshot,
    split: Split,
) -> ExtractionReference:
    """The signed-off reference extraction's studies of one split, each with its snapshot
    record, read on the Living Meta-analysis's network (`definition`) plus the reference's
    new Treatments."""
    plan = read_extraction_plan(folder)
    path = folder / REFERENCE_EXTRACTION_FILE
    if plan.living_meta_analysis_id != definition.id:
        raise BenchmarkError(f"{path} is for {plan.living_meta_analysis_id}, not {definition.id}")
    if plan.signed_off is None:
        raise BenchmarkError(f"{path}: the Reference Extraction is not signed off yet")
    network = _with_reference_treatments(definition, folder)
    records = {r.key: r for r in snapshot.records}
    studies = []
    for entry in plan.studies:
        if entry.split != split:
            continue
        frozen = records.get(entry.record)
        if frozen is None:
            raise BenchmarkError(
                f"{path}: {entry.study}'s record {entry.record} is not in the Record Snapshot"
            )
        study = _reference_study(folder / REFERENCE_STUDIES_DIR, entry.study, network)
        studies.append(TuningStudy(study.label, study, _screened(frozen)))
    return ExtractionReference("reference_extraction", str(folder), tuple(studies))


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


def reference_treatments(folder: Path) -> tuple[Treatment, ...]:
    """The new Treatments a Reference Extraction's settled studies use (none until it is
    signed off). A Tuning Run extracts on the network with them, as the daily run would
    once the first report of each new drug had added it (ADR-0030)."""
    try:
        return read_added_treatments(folder / TREATMENTS_FILE)
    except EvidenceError as error:
        raise BenchmarkError(str(error)) from error


def tuning_network(
    definition: LivingMetaAnalysisDefinition, reference_root: Path
) -> LivingMetaAnalysisDefinition:
    """The network an extraction Tuning Run extracts on: the Living Meta-analysis's, plus
    the new Treatments of its signed-off Reference Extraction in `reference_root/<id>/`."""
    folder = reference_root / definition.id
    if not signed_off_reference_extraction(folder):
        return definition
    return _with_reference_treatments(definition, folder)


def _with_reference_treatments(
    definition: LivingMetaAnalysisDefinition, folder: Path
) -> LivingMetaAnalysisDefinition:
    try:
        return definition.with_treatments(reference_treatments(folder))
    except EvidenceError as error:
        raise BenchmarkError(f"{folder / TREATMENTS_FILE}: {error}") from error


def signed_off_reference_extraction(folder: Path) -> bool:
    """Whether `folder` holds a signed-off Reference Extraction. Until then (while it is
    planned and extracted) a Tuning Run scores the Seed studies alone."""
    return (folder / REFERENCE_EXTRACTION_FILE).is_file() and (
        read_extraction_plan(folder).signed_off is not None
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
    if signed_off_reference_extraction(folder):
        snapshot = read_record_snapshot(folder)
        references.append(load_reference_extraction(folder, definition, snapshot, split))
    elif split == "held-out":
        raise BenchmarkError(f"{definition.id} has no signed-off reference extraction ({folder})")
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
