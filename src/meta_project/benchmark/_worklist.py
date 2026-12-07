"""Worklists for the reference reviewers (#92): the records of one or more Record Snapshots,
with their abstracts fetched again, in chunks a reviewer works through one at a time.

Both pilots' Search Strategies run the same queries, so most records are in both snapshots: a
worklist over both lists each record once, with the pilots it belongs to, so a reviewer judges
it against each pilot's eligibility criteria in one pass. Worklists hold abstracts, so they are
written outside the committed tree (`benchmark/worklists/`, ignored by git).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from meta_project.benchmark._batches import BATCH_SIZE
from meta_project.benchmark._record_snapshot import LoadedSnapshot
from meta_project.search import Record

WORKLIST_CHUNK = BATCH_SIZE
"""Records in a worklist chunk: a reviewer's unit of work, as many as a Batch holds."""


@dataclass(frozen=True)
class WorklistEntry:
    record: Record
    pilots: tuple[str, ...]
    """The ids of the Living Meta-analyses (the pilots) whose snapshots hold it."""
    abstract_changed: bool
    """The abstract no longer matches the snapshot's hash: the reviewer reads today's."""
    unavailable: bool
    """The source no longer has the record: it is judged on its title."""


@dataclass(frozen=True)
class WorklistChunk:
    number: int
    entries: tuple[WorklistEntry, ...]


def worklist_chunks(
    snapshots: Mapping[str, LoadedSnapshot], size: int = WORKLIST_CHUNK
) -> tuple[WorklistChunk, ...]:
    """Every record of the snapshots once, oldest entry date first, in chunks of `size`."""
    records: dict[str, Record] = {}
    pilots: dict[str, list[str]] = {}
    changed: set[str] = set()
    unavailable: set[str] = set()
    for name in sorted(snapshots):
        loaded = snapshots[name]
        changed.update(loaded.changed)
        unavailable.update(loaded.unavailable)
        for record in loaded.records:
            records.setdefault(record.id, record)
            pilots.setdefault(record.id, []).append(name)
    ordered = sorted(records.values(), key=lambda r: (r.entry_date, r.id))
    entries = [
        WorklistEntry(r, tuple(pilots[r.id]), r.id in changed, r.id in unavailable) for r in ordered
    ]
    return tuple(
        WorklistChunk(n, tuple(entries[start : start + size]))
        for n, start in enumerate(range(0, len(entries), size), start=1)
    )


def write_worklist(chunks: tuple[WorklistChunk, ...], out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for chunk in chunks:
        path = out / f"chunk-{chunk.number:03d}.md"
        path.write_text(render_chunk(chunk, len(chunks)), encoding="utf-8")
        written.append(path)
    return written


def render_chunk(chunk: WorklistChunk, of: int) -> str:
    lines = [
        f"# Worklist chunk {chunk.number} of {of} ({len(chunk.entries)} records)",
        "",
        "Follow docs/reference-review.md. Write this chunk's decisions to "
        f"`benchmark/reference/<pilot>/reviewers/<you>/chunk-{chunk.number:03d}.jsonl`, one "
        "file per pilot, one line per record listed for that pilot.",
        "",
    ]
    for n, entry in enumerate(chunk.entries, start=1):
        r = entry.record
        ids = [f"PMID {r.pmid}" if r.pmid else "", f"doi {r.doi}" if r.doi else "", *r.registry_ids]
        flags = [
            "SOURCE NO LONGER HAS IT: judge on the title" if entry.unavailable else "",
            "abstract changed since the snapshot" if entry.abstract_changed else "",
        ]
        lines += [
            f"## {n}. {r.id}",
            "",
            f"- pilots: {', '.join(entry.pilots)}",
            f"- kind: {r.kind}; entry date: {r.entry_date.isoformat()}",
            f"- ids: {'; '.join(i for i in ids if i) or 'none'}",
            *(f"- note: {f}" for f in flags if f),
            f"- title: {r.title}",
            "",
            r.abstract.strip() or "(no abstract)",
            "",
        ]
    return "\n".join(lines)
