"""Which studies the Reference Extraction holds, and from which record (#98, ADR-0030).

The plan is made once from the signed-off Reference Set (#93) and its Batches, before anyone
extracts: one study for each trial the Reference Set includes that is new to the network,
extracted from the record the daily run would end up extracting it from, and tuning or
held-out as its Batch is. `extraction.json` holds it, beside the Record Snapshot, in the
format the extraction Tuning Run reads (ADR-0025):

    {"livingMetaAnalysis": ...,
     "studies": [{"study", "trial", "record", "split", "source": {"kind", "ref", "sha256"}}],
     "leftOut": [{"trial", "reason"}],
     "signedOff": {"by", "date"} | null}

`source` is the source text the extractors read, stamped once (`write_source_texts`);
`signedOff` is set when the settled studies are written (`write_settled_extraction`).
"""

import hashlib
import json
import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any, cast

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._batches import Batches
from meta_project.benchmark._extraction_tuning import SPLITS, Split
from meta_project.benchmark._record_snapshot import RecordSnapshot, SnapshotRecord
from meta_project.benchmark._reference_set import (
    STUDY_LABEL_SEPARATOR,
    ReferenceSet,
    SignOff,
    by_key,
)
from meta_project.benchmark._reference_standard import ledger_key
from meta_project.evidence import SOURCE_KINDS, IncludedStudy, SourceKind
from meta_project.retrieval import NoSourceTextError, RetrievalError, Retriever
from meta_project.search import SourceError

REFERENCE_EXTRACTION_FILE = "extraction.json"
REFERENCE_STUDIES_DIR = "studies"
TREATMENTS_FILE = "treatments.yaml"
"""New Treatments, in the evidence store's `added-treatments.yaml` format: each extractor's,
and the settled studies' beside the plan."""

SEED_TRIAL = "a Seed trial"
JOINT_ONLY = "only in a joint report"


@dataclass(frozen=True)
class SourceStamp:
    """The source text a study was extracted from: where it is, and a hash of it."""

    kind: SourceKind
    ref: str
    sha256: str


@dataclass(frozen=True)
class PlannedStudy:
    study: str
    """The study's file id in `studies/`: its trial label as a slug (`NCT01` -> `nct01`)."""
    trial: str
    """The trial's label in the Reference Set: its registry ID when it has one."""
    record: str
    """The Record Snapshot record to extract it from."""
    split: Split
    source: SourceStamp | None = None
    note: str | None = None
    """Why the record is not the one the rule picks, when the Maintainer chose another: the
    rule's record gives none of the trial's results on the pilot's Outcomes."""


@dataclass(frozen=True)
class LeftOut:
    """A trial the Reference Set includes that has no study, and why."""

    trial: str
    reason: str


@dataclass(frozen=True)
class ExtractionPlan:
    living_meta_analysis_id: str
    studies: tuple[PlannedStudy, ...]
    left_out: tuple[LeftOut, ...]
    signed_off: SignOff | None = None
    """Set once the settled studies are written: only then does a Tuning Run read them."""


def trials_in_network(store: Iterable[IncludedStudy], listed: Path | None = None) -> frozenset[str]:
    """The trials already in the network: every registry ID of an evidence-store study, and
    those `listed` one per line (`#` starts a comment) for a Seed whose study files carry
    none (`benchmark/reference/topical-ad/seed-trials.txt`, ADR-0030)."""
    ids = {i for study in store for i in study.registry_ids}
    if listed is not None:
        lines = listed.read_text(encoding="utf-8").splitlines()
        ids |= {line.split("#")[0].strip() for line in lines} - {""}
    return frozenset(ids)


def plan_reference_extraction(
    reference: ReferenceSet,
    batches: Batches,
    snapshot: RecordSnapshot,
    seed_trials: Collection[str],
) -> ExtractionPlan:
    """One study per trial the Reference Set includes, unless it is a Seed trial (its
    registry ID is in `seed_trials`): the daily run never extracts a report of a trial
    already in the network, it raises it to the Maintainer (#17), and the Seed back-tests
    cover the Seed's trials.

    A trial is extracted from its first included journal article (by entry date), or its
    Registry Result when it has none: the daily run extracts the first report it includes
    and a journal article replaces a Registry Result (ADR-0007). A joint report of several
    trials gives one study per record, so each of its trials is extracted from a report of
    its own, and a trial with none is left out. A study is held out when its record's Batch
    is: Batches keep every record of a study together, and were fixed by a seed before any
    tuning (#93)."""
    if reference.signed_off is None:
        raise BenchmarkError("only a signed-off Reference Set is planned for extraction")
    decided = by_key(reference.decisions)
    in_network = {_trial_key(t) for t in seed_trials}
    records = {r.key: r for r in snapshot.records}
    held_out = {key for b in batches.batches if b.held_out for key in b.records}
    studies: list[PlannedStudy] = []
    left_out: list[LeftOut] = []
    for group in reference.included_studies:
        trials = group.label.split(STUDY_LABEL_SEPARATOR) if group.label else []
        included = [
            records[k]
            for k in sorted(decided)
            if ledger_key(k) in group.identifiers and decided[k].decision == "include"
        ]
        for trial in trials:
            if _trial_key(trial) in in_network:
                left_out.append(LeftOut(trial, f"{SEED_TRIAL}: already in the evidence store"))
                continue
            own = [
                r
                for r in included
                if len(trials) == 1 or _trial_key(decided[r.key].study or "") == _trial_key(trial)
            ]
            if not own:
                left_out.append(
                    LeftOut(trial, f"{JOINT_ONLY}: extraction gives one study per record")
                )
                continue
            record = _first_report(own)
            split: Split = "held-out" if record.key in held_out else "tuning"
            studies.append(PlannedStudy(study_id(trial), trial, record.key, split))
    return ExtractionPlan(reference.living_meta_analysis_id, tuple(studies), tuple(left_out))


def study_id(trial: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", trial.casefold()).strip("-")


def _trial_key(trial: str) -> str:
    return trial.strip().casefold()


def _first_report(records: list[SnapshotRecord]) -> SnapshotRecord:
    """The first journal article, else the first Registry Result, else the first record."""
    for kind in ("journal_article", "registry_result", None):
        of_kind = [r for r in records if kind is None or r.kind == kind]
        if of_kind:
            return min(of_kind, key=lambda r: (r.entry_date, r.key))
    raise BenchmarkError("a trial with no record")


def write_extraction_plan(plan: ExtractionPlan, folder: Path) -> Path:
    """The plan fixes the studies and their split before anyone extracts, so a plan
    already there is never replaced."""
    path = folder / REFERENCE_EXTRACTION_FILE
    if path.exists():
        raise BenchmarkError(f"{path} already holds a Reference Extraction plan")
    return rewrite_extraction_plan(plan, folder)


def rewrite_extraction_plan(plan: ExtractionPlan, folder: Path) -> Path:
    """Write `plan` over the one on file: to stamp its sources, or sign it off."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / REFERENCE_EXTRACTION_FILE
    data = {
        "livingMetaAnalysis": plan.living_meta_analysis_id,
        "studies": [_study_line(s) for s in plan.studies],
        "leftOut": [{"trial": o.trial, "reason": o.reason} for o in plan.left_out],
        "signedOff": None
        if plan.signed_off is None
        else {"by": plan.signed_off.by, "date": plan.signed_off.on.isoformat()},
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _study_line(study: PlannedStudy) -> dict[str, Any]:
    line: dict[str, Any] = {
        "study": study.study,
        "trial": study.trial,
        "record": study.record,
        "split": study.split,
    }
    if study.note is not None:
        line["note"] = study.note
    if study.source is not None:
        line["source"] = {
            "kind": study.source.kind,
            "ref": study.source.ref,
            "sha256": study.source.sha256,
        }
    return line


def read_extraction_plan(folder: Path) -> ExtractionPlan:
    path = folder / REFERENCE_EXTRACTION_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        studies = tuple(_planned(s) for s in data["studies"])
        left_out = tuple(
            LeftOut(str(o["trial"]), str(o["reason"])) for o in data.get("leftOut", [])
        )
        signed = data.get("signedOff")
        plan = ExtractionPlan(
            str(data["livingMetaAnalysis"]),
            studies,
            left_out,
            None if signed is None else _sign_off(signed),
        )
    except (OSError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, BenchmarkError):
            raise BenchmarkError(f"{path}: {error}") from error
        raise BenchmarkError(f"{path}: not a readable Reference Extraction ({error!r})") from error
    for key in ("study", "record"):
        seen: set[str] = set()
        for study in plan.studies:
            value = getattr(study, key)
            if value in seen:
                raise BenchmarkError(f"{path}: a {key} is listed twice: {value}")
            seen.add(value)
    return plan


def _sign_off(data: Mapping[str, Any]) -> SignOff:
    return SignOff(str(data["by"]), date.fromisoformat(data["date"]))


def _planned(data: Mapping[str, Any]) -> PlannedStudy:
    for key in ("study", "record"):
        if not (isinstance(data.get(key), str) and data[key]):
            raise BenchmarkError(f"every study needs a {key} (text), got {data.get(key)!r}")
    if data.get("split") not in SPLITS:
        raise BenchmarkError(f"{data['study']}: split must be one of {SPLITS}")
    source = data.get("source")
    if source is not None and source.get("kind") not in SOURCE_KINDS:
        raise BenchmarkError(f"{data['study']}: source kind must be one of {SOURCE_KINDS}")
    return PlannedStudy(
        study=data["study"],
        trial=str(data.get("trial") or data["study"]),
        record=data["record"],
        split=cast(Split, data["split"]),
        note=None if data.get("note") is None else str(data["note"]),
        source=None
        if source is None
        else SourceStamp(
            cast(SourceKind, source["kind"]), str(source["ref"]), str(source["sha256"])
        ),
    )


@dataclass(frozen=True)
class ChangedSource:
    """A study whose source text is not the one stamped in the plan, or that has none."""

    study: str
    now: str


_NOT_FOUND = (NoSourceTextError, RetrievalError, SourceError)


def write_source_texts(
    folder: Path, snapshot: RecordSnapshot, retriever: Retriever, out: Path
) -> tuple[ChangedSource, ...]:
    """Each planned study's source text, as `retriever` finds it for its record (the daily
    run's `retrieval.best_open_source`), written to `out/<study>.md` for the extractors.
    A study's first text is stamped in the plan. A text that differs from the stamp later
    is listed, and neither the stamp nor the file the extractors read is replaced: the
    reference is checked data for one text. `out` is not committed (it can hold full text)."""
    plan = read_extraction_plan(folder)
    if plan.signed_off is not None:
        raise BenchmarkError(f"{folder}: the Reference Extraction is signed off")
    records = {r.key: r for r in snapshot.records}
    out.mkdir(parents=True, exist_ok=True)
    stamped: list[PlannedStudy] = []
    changed: list[ChangedSource] = []
    for study in plan.studies:
        record = records.get(study.record)
        if record is None:
            raise BenchmarkError(f"{study.study}'s record {study.record} is not in the snapshot")
        try:
            found = retriever.retrieve(record.screened())
        except _NOT_FOUND as error:
            changed.append(ChangedSource(study.study, f"no source text ({error})"))
            stamped.append(study)
            continue
        stamp = SourceStamp(found.kind, found.ref, _sha256(found.text))
        if study.source is not None and study.source != stamp:
            changed.append(ChangedSource(study.study, f"{stamp.kind} {stamp.ref} {stamp.sha256}"))
        page = out / f"{study.study}.md"
        if study.source is None or (study.source == stamp and not page.exists()):
            page.write_text(_source_page(study, record, stamp, found.text), encoding="utf-8")
            study = replace(study, source=stamp)
        stamped.append(study)
    rewrite_extraction_plan(replace(plan, studies=tuple(stamped)), folder)
    return tuple(changed)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _source_page(study: PlannedStudy, record: SnapshotRecord, stamp: SourceStamp, text: str) -> str:
    return (
        f"# {study.study}: extract from this text only\n\n"
        f"- Trial: {study.trial}\n"
        f"- Record: {record.key} ({record.kind}, {record.entry_date}): {record.title}\n"
        f"- Source: {stamp.kind} {stamp.ref} (sha256 {stamp.sha256})\n\n"
        f"---\n\n{text}\n"
    )
