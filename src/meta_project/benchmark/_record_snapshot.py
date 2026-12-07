"""Record Snapshot (#91, ADR-0024): every record a Living Meta-analysis's Search Strategy
finds over its Proof of Concept window, frozen once, so every screening run that tunes the
prompts (#89) sees the same records.

The repository is public, so a snapshot commits each record's identifiers, title, dates
and a hash of its abstract, never the abstract. Loading fetches each abstract again by
identifier and flags any that no longer matches its hash, or that its source no longer has.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from meta_project import search
from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.evidence import EvidenceState, ScreenedRecord
from meta_project.search import Record, RecordFetcher, RecordKind, SearchSource

SNAPSHOT_FILE = "snapshot.json"
"""What the snapshot is: its Living Meta-analysis, window, queries and when it was taken."""
RECORDS_FILE = "records.jsonl"
"""One line per record, oldest entry date first."""


@dataclass(frozen=True)
class SnapshotRecord:
    """One frozen record: everything about it but the abstract, which only has its hash."""

    key: str
    """`<source>:<native id>`, as in the Screening Ledger."""
    source: str
    native_id: str
    kind: RecordKind
    title: str
    entry_date: date
    pmid: str | None
    doi: str | None
    registry_ids: tuple[str, ...]
    abstract_sha256: str

    @classmethod
    def of(cls, record: Record) -> "SnapshotRecord":
        return cls(
            key=record.id,
            source=record.source,
            native_id=record.native_id,
            kind=record.kind,
            title=record.title,
            entry_date=record.entry_date,
            pmid=record.pmid,
            doi=record.doi,
            registry_ids=record.registry_ids,
            abstract_sha256=abstract_hash(record.abstract),
        )

    def screened(self) -> ScreenedRecord:
        """The record as the Screening Ledger names it, for retrieval to find its text."""
        return ScreenedRecord(
            id=self.key,
            source=self.source,
            title=self.title,
            entry_date=self.entry_date,
            pmid=self.pmid,
            doi=self.doi,
            registry_ids=self.registry_ids,
            kind=self.kind,
        )

    def with_abstract(self, abstract: str) -> Record:
        return Record(
            source=self.source,
            native_id=self.native_id,
            title=self.title,
            abstract=abstract,
            entry_date=self.entry_date,
            pmid=self.pmid,
            doi=self.doi,
            registry_ids=self.registry_ids,
            kind=self.kind,
        )


@dataclass(frozen=True)
class LoadedSnapshot:
    """A snapshot's records with their abstracts fetched again."""

    records: tuple[Record, ...]
    """Every record of the snapshot, in its order, as frozen, with today's abstract."""
    changed: tuple[str, ...]
    """Keys of the records whose abstract no longer matches the snapshot's hash."""
    unavailable: tuple[str, ...]
    """Keys of the records their source no longer has: their abstract is empty."""


@dataclass(frozen=True)
class RecordSnapshot:
    living_meta_analysis_id: str
    searched_from: date
    """The Seed's last search, where the Proof of Concept window starts."""
    through: date
    """The snapshot date: the last day searched."""
    taken_on: date
    queries: Mapping[str, str]
    """The Search Strategy's queries (source name -> query) that found the records."""
    records: tuple[SnapshotRecord, ...]
    code_version: str | None = None
    """The commit that took the snapshot."""

    def load(self, fetchers: Mapping[str, RecordFetcher]) -> LoadedSnapshot:
        """Every record with its abstract fetched again from its source."""
        current: dict[str, Record] = {}
        for source in sorted({r.source for r in self.records}):
            fetcher = fetchers.get(source)
            if fetcher is None:
                raise BenchmarkError(f"no adapter to fetch {source} records again")
            ids = [r.native_id for r in self.records if r.source == source]
            current.update((r.id, r) for r in fetcher.fetch(ids))
        records, changed, unavailable = [], [], []
        for frozen in self.records:
            now = current.get(frozen.key)
            if now is None:
                unavailable.append(frozen.key)
            elif abstract_hash(now.abstract) != frozen.abstract_sha256:
                changed.append(frozen.key)
            records.append(frozen.with_abstract(now.abstract if now else ""))
        return LoadedSnapshot(tuple(records), tuple(changed), tuple(unavailable))


class EvidenceReader(Protocol):
    """Where the Search Strategy is read from: the evidence store, read only."""

    def load(self, living_meta_analysis_id: str) -> EvidenceState: ...


def snapshot_living_meta_analysis(
    store: EvidenceReader,
    living_meta_analysis_id: str,
    sources: Mapping[str, SearchSource],
    through: date,
    taken_on: date,
    out: Path,
    code_version: str | None = None,
) -> RecordSnapshot:
    """Run the Living Meta-analysis's Search Strategy from the Seed's last search through
    `through`, in one sitting, and write the snapshot to `out/<id>/`. A snapshot already
    there is never replaced: the prompt-tuning stage (#89) is built on it."""
    folder = out / living_meta_analysis_id
    if (folder / SNAPSHOT_FILE).exists():
        raise BenchmarkError(
            f"{folder} already holds a Record Snapshot; it is frozen, so it is not replaced"
        )
    strategy = store.load(living_meta_analysis_id).definition.search
    if strategy is None:
        raise BenchmarkError(f"{living_meta_analysis_id} has no Search Strategy")
    if through >= taken_on:
        raise BenchmarkError(
            f"--through {through} is not before the day the snapshot is taken, {taken_on}: "
            "a snapshot freezes only days the sources have finished"
        )
    if through < strategy.seed_last_search:
        raise BenchmarkError(
            f"--through {through} is before the Seed's last search, {strategy.seed_last_search}"
        )
    windows = search.search_windows(strategy.seed_last_search, None, through)
    found = search.find_all_records(strategy.queries, sources, windows)
    snapshot = RecordSnapshot(
        living_meta_analysis_id=living_meta_analysis_id,
        searched_from=strategy.seed_last_search,
        through=through,
        taken_on=taken_on,
        queries=dict(strategy.queries),
        records=tuple(
            sorted((SnapshotRecord.of(r) for r in found), key=lambda r: (r.entry_date, r.key))
        ),
        code_version=code_version,
    )
    _write(snapshot, folder)
    return snapshot


def read_record_snapshot(folder: Path) -> RecordSnapshot:
    try:
        about = json.loads((folder / SNAPSHOT_FILE).read_text(encoding="utf-8"))
        lines = (folder / RECORDS_FILE).read_text(encoding="utf-8").splitlines()
        records = tuple(_record(json.loads(line)) for line in lines if line.strip())
        snapshot = RecordSnapshot(
            living_meta_analysis_id=str(about["living_meta_analysis"]),
            searched_from=date.fromisoformat(about["searched_from"]),
            through=date.fromisoformat(about["through"]),
            taken_on=date.fromisoformat(about["taken_on"]),
            queries={str(k): str(v) for k, v in about["queries"].items()},
            records=records,
            code_version=about.get("code_version"),
        )
        expected = int(about["records"])
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise BenchmarkError(f"{folder} is not a readable Record Snapshot: {error!r}") from error
    if len(records) != expected:
        raise BenchmarkError(
            f"{folder}: {RECORDS_FILE} holds {len(records)} records, {SNAPSHOT_FILE} says "
            f"{expected}"
        )
    return snapshot


def abstract_hash(abstract: str) -> str:
    return hashlib.sha256(abstract.encode("utf-8")).hexdigest()


def _write(snapshot: RecordSnapshot, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    by_source: dict[str, int] = {}
    for record in snapshot.records:
        by_source[record.source] = by_source.get(record.source, 0) + 1
    about = {
        "living_meta_analysis": snapshot.living_meta_analysis_id,
        "searched_from": snapshot.searched_from.isoformat(),
        "through": snapshot.through.isoformat(),
        "taken_on": snapshot.taken_on.isoformat(),
        "code_version": snapshot.code_version,
        "queries": dict(snapshot.queries),
        "records": len(snapshot.records),
        "records_by_source": dict(sorted(by_source.items())),
    }
    # Records first: a snapshot is only a snapshot once its description is written.
    (folder / RECORDS_FILE).write_text(
        "".join(json.dumps(_line(r), ensure_ascii=False) + "\n" for r in snapshot.records),
        encoding="utf-8",
    )
    (folder / SNAPSHOT_FILE).write_text(
        json.dumps(about, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _line(record: SnapshotRecord) -> dict[str, Any]:
    return {
        "key": record.key,
        "source": record.source,
        "native_id": record.native_id,
        "kind": record.kind,
        "title": record.title,
        "entry_date": record.entry_date.isoformat(),
        "pmid": record.pmid,
        "doi": record.doi,
        "registry_ids": list(record.registry_ids),
        "abstract_sha256": record.abstract_sha256,
    }


def _record(line: Mapping[str, Any]) -> SnapshotRecord:
    kind = str(line["kind"])
    if kind not in search.RECORD_KINDS:
        raise ValueError(f"unknown record kind {kind!r}")
    return SnapshotRecord(
        key=str(line["key"]),
        source=str(line["source"]),
        native_id=str(line["native_id"]),
        kind=kind,
        title=str(line["title"]),
        entry_date=date.fromisoformat(line["entry_date"]),
        pmid=_optional(line["pmid"]),
        doi=_optional(line["doi"]),
        registry_ids=tuple(str(i) for i in line["registry_ids"]),
        abstract_sha256=str(line["abstract_sha256"]),
    )


def _optional(value: object) -> str | None:
    return None if value is None else str(value)
