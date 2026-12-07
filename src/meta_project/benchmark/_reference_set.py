"""A Reference Set: the reviewers' agreed decision on every record of a Record Snapshot, with
records grouped into studies, and its split into Batches (#89, #92, #93).

It sits beside its snapshot in `benchmark/reference/<living-meta-analysis>/`:

- `reference-set.jsonl`: one line per snapshot record: its ledger `key`, `decision`
  (include or exclude), `reason` (needed for an exclusion) and `study` (the label of the
  trial it reports; null for a record that reports none). Other fields are kept for the
  reviewers and ignored here.
- `reference-set.json`: its Living Meta-analysis, record count and sign-off.
- `batches.json`: the seeded split into Batches of about 200 records, some held out.
"""

import json
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._reference_standard import (
    ReferenceDecision,
    ReferenceStudy,
    ledger_key,
)

REFERENCE_SET_FILE = "reference-set.json"
REFERENCE_RECORDS_FILE = "reference-set.jsonl"
BATCHES_FILE = "batches.json"


@dataclass(frozen=True)
class ReferenceRecord:
    key: str
    """The record's Screening Ledger key, as in the Record Snapshot."""
    decision: ReferenceDecision
    reason: str | None
    study: str | None


@dataclass(frozen=True)
class SignOff:
    by: str
    on: date


@dataclass(frozen=True)
class Batch:
    number: int
    held_out: bool
    """Set aside before tuning starts: scored only once, and only with a locked Prompt Set."""
    records: tuple[str, ...]
    """Ledger keys, every record of a study in the same Batch."""


@dataclass(frozen=True)
class ReferenceSet:
    living_meta_analysis_id: str
    signed_off: SignOff | None
    records: tuple[ReferenceRecord, ...]
    batches: tuple[Batch, ...]

    def batch(self, number: int) -> Batch:
        for batch in self.batches:
            if batch.number == number:
                return batch
        known = ", ".join(str(b.number) for b in self.batches)
        raise BenchmarkError(f"{self.living_meta_analysis_id} has no Batch {number} ({known})")

    def only(self, keys: Collection[str]) -> "ReferenceSet":
        """The Reference Set of these records alone, as a run on some Batches is scored."""
        wanted = set(keys)
        return ReferenceSet(
            self.living_meta_analysis_id,
            self.signed_off,
            tuple(r for r in self.records if r.key in wanted),
            tuple(b for b in self.batches if wanted.issuperset(b.records)),
        )

    @property
    def reference_studies(self) -> tuple[ReferenceStudy, ...]:
        """A study with an included record is an included study, and all its records are
        its reports. Every other record is judged on its own, with its own reason."""
        included = {r.study for r in self.records if r.decision == "include"}
        studies = [
            ReferenceStudy(
                label,
                "include",
                None,
                frozenset(ledger_key(r.key) for r in self.records if r.study == label),
            )
            for label in dict.fromkeys(r.study for r in self.records if r.study in included)
        ]
        studies.extend(
            ReferenceStudy(r.study, "exclude", r.reason, frozenset({ledger_key(r.key)}))
            for r in self.records
            if r.study is None or r.study not in included
        )
        return tuple(studies)


def read_reference_set(folder: Path) -> ReferenceSet:
    try:
        about = json.loads((folder / REFERENCE_SET_FILE).read_text(encoding="utf-8"))
        lines = (folder / REFERENCE_RECORDS_FILE).read_text(encoding="utf-8").splitlines()
        records = tuple(_record(json.loads(line)) for line in lines if line.strip())
        split = json.loads((folder / BATCHES_FILE).read_text(encoding="utf-8"))
        reference = ReferenceSet(
            living_meta_analysis_id=str(about["livingMetaAnalysis"]),
            signed_off=_sign_off(about.get("signedOff")),
            records=records,
            batches=tuple(_batch(b) for b in split["batches"]),
        )
        expected = int(about["records"])
    except (OSError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, BenchmarkError):
            raise BenchmarkError(f"{folder}: {error}") from error
        raise BenchmarkError(f"{folder} is not a readable Reference Set: {error!r}") from error
    if len(records) != expected:
        raise BenchmarkError(
            f"{folder}: {REFERENCE_RECORDS_FILE} holds {len(records)} records, "
            f"{REFERENCE_SET_FILE} says {expected}"
        )
    _check(reference, folder)
    return reference


def _record(line: Mapping[str, Any]) -> ReferenceRecord:
    key, decision = str(line["key"]), line["decision"]
    if decision not in ("include", "exclude"):
        raise BenchmarkError(f"{key}: decision must be include or exclude")
    reason, study = line.get("reason"), line.get("study")
    if decision == "exclude" and not reason:
        raise BenchmarkError(f"{key}: an exclusion needs a reason")
    if decision == "include" and not study:
        raise BenchmarkError(f"{key}: an included record needs its study")
    return ReferenceRecord(
        key=key,
        decision=cast(ReferenceDecision, decision),
        reason=None if reason is None else str(reason),
        study=None if study is None else str(study),
    )


def _sign_off(data: Mapping[str, Any] | None) -> SignOff | None:
    if data is None:
        return None
    return SignOff(by=str(data["by"]), on=date.fromisoformat(data["date"]))


def _batch(data: Mapping[str, Any]) -> Batch:
    return Batch(
        number=int(data["number"]),
        held_out=bool(data["heldOut"]),
        records=tuple(str(k) for k in data["records"]),
    )


def _check(reference: ReferenceSet, folder: Path) -> None:
    keys = [r.key for r in reference.records]
    if duplicates := _repeated(keys):
        raise BenchmarkError(f"{folder}: decided more than once: {', '.join(duplicates)}")
    numbers = [b.number for b in reference.batches]
    if duplicates := _repeated(str(n) for n in numbers):
        raise BenchmarkError(f"{folder}: Batch numbers repeat: {', '.join(duplicates)}")
    batched = [k for b in reference.batches for k in b.records]
    if duplicates := _repeated(batched):
        raise BenchmarkError(f"{folder}: in more than one Batch: {', '.join(duplicates)}")
    if unknown := sorted(set(batched) - set(keys)):
        raise BenchmarkError(f"{folder}: Batches name records it never decided: {unknown[:5]}")
    batch_of = {k: b.number for b in reference.batches for k in b.records}
    spans: dict[str, set[int]] = {}
    for record in reference.records:
        if record.study is not None and record.key in batch_of:
            spans.setdefault(record.study, set()).add(batch_of[record.key])
    if split := sorted(study for study, batches in spans.items() if len(batches) > 1):
        raise BenchmarkError(f"{folder}: a study spans two Batches: {', '.join(split)}")


def _repeated(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for value in values:
        if value in seen and value not in repeated:
            repeated.append(value)
        seen.add(value)
    return repeated
