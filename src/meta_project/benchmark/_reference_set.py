"""Reference decisions (#92) and the Reference Set they become (#93).

Two reviewers each decide every record of a Living Meta-analysis's Record Snapshot (ADR-0024)
and write one line per record: the decision, the reason, the study the record belongs to and
what was read. The Maintainer settles their differences, and the signed-off result, the
**Reference Set**, has the same lines. Prompt tuning (#89) scores against it.

Files, beside the snapshot in `benchmark/reference/<living-meta-analysis>/`:

- `reviewers/<reviewer>/*.jsonl`: one reviewer's decisions, in parts (one per worklist chunk).
- `reference-set.jsonl`: the signed-off decisions, one line per snapshot record.
- `reference-set.json`: `{"livingMetaAnalysis", "records", "signedOff": {"by", "date"} | null}`.
"""

import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal, cast, get_args

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._record_snapshot import RecordSnapshot

Decision = Literal["include", "exclude"]
Read = Literal["title", "abstract", "full_text"]
"""What a decision was made on. `title` only when the record has no abstract."""

REFERENCE_SET_FILE = "reference-set.json"
REFERENCE_DECISIONS_FILE = "reference-set.jsonl"


@dataclass(frozen=True)
class ReferenceDecision:
    """One record's decision, by a reviewer or, once signed off, the Reference Set's."""

    key: str
    """The record's ledger key in the Record Snapshot."""
    decision: Decision
    reason: str | None
    """Why; required for an exclusion."""
    study: str | None
    """A label for the trial the record reports, shared by every record of that trial: its
    registry ID when it has one. A joint report of several trials joins their labels with
    `+` (`NCT01+NCT02`), and records sharing any one label are one study
    (`group_into_studies`). Required for an inclusion; None for a record that reports no
    trial, such as a review."""
    read: Read | None
    """What the decision was made on."""


@dataclass(frozen=True)
class ReferenceSet:
    living_meta_analysis_id: str
    decisions: tuple[ReferenceDecision, ...]
    """One per snapshot record, in the snapshot's order."""
    signed_off_by: str | None
    signed_off_on: date | None

    @property
    def signed_off(self) -> bool:
        return self.signed_off_by is not None and self.signed_off_on is not None


def read_decisions(path: Path) -> tuple[ReferenceDecision, ...]:
    """A decision file, or every `*.jsonl` part in a reviewer's folder, in name order."""
    parts = sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    if not parts:
        raise BenchmarkError(f"{path} holds no decision files (*.jsonl)")
    decisions: list[ReferenceDecision] = []
    for part in parts:
        for number, line in enumerate(part.read_text(encoding="utf-8").splitlines(), start=1):
            if line.strip():
                try:
                    decisions.append(parse_decision(json.loads(line)))
                except (ValueError, TypeError, KeyError) as error:
                    raise BenchmarkError(f"{part}:{number}: {error}") from error
    return tuple(decisions)


def parse_decision(line: Mapping[str, Any]) -> ReferenceDecision:
    """One decision line. Fields other than these are ignored."""
    decision = line["decision"]
    if decision not in get_args(Decision):
        raise ValueError(f"decision must be include or exclude, not {decision!r}")
    read = line.get("read")
    if read is not None and read not in get_args(Read):
        raise ValueError(f"read must be one of {', '.join(get_args(Read))}, not {read!r}")
    return ReferenceDecision(
        key=str(line["key"]),
        decision=cast(Decision, decision),
        reason=_text(line.get("reason")),
        study=_text(line.get("study")),
        read=cast(Read | None, read),
    )


def decision_line(decision: ReferenceDecision) -> dict[str, Any]:
    return {
        "key": decision.key,
        "decision": decision.decision,
        "reason": decision.reason,
        "study": decision.study,
        "read": decision.read,
    }


def check_decisions(
    snapshot: RecordSnapshot, decisions: Iterable[ReferenceDecision], partial: bool = False
) -> tuple[str, ...]:
    """Every problem with a decision file, empty when it is complete: each snapshot record
    decided exactly once, no record the snapshot doesn't hold, a reason for every exclusion,
    a study for every inclusion, and what was read. `partial` leaves out the records not
    decided yet, to check a reviewer's work so far."""
    decisions = tuple(decisions)
    known = {r.key for r in snapshot.records}
    counts = Counter(d.key for d in decisions)
    problems = (
        []
        if partial
        else [f"{r.key}: never decided" for r in snapshot.records if r.key not in counts]
    )
    problems += [f"{key}: decided {n} times" for key, n in counts.items() if n > 1]
    for d in decisions:
        if d.key not in known:
            problems.append(
                f"{d.key}: not a record of {snapshot.living_meta_analysis_id}'s Record Snapshot"
            )
        if d.decision == "exclude" and not d.reason:
            problems.append(f"{d.key}: an exclusion needs a reason")
        if d.decision == "include" and not d.study:
            problems.append(f"{d.key}: an inclusion needs the study it belongs to")
        if d.read is None:
            problems.append(f"{d.key}: says nothing of what was read")
    return tuple(problems)


def read_reference_set(folder: Path) -> ReferenceSet:
    try:
        about = json.loads((folder / REFERENCE_SET_FILE).read_text(encoding="utf-8"))
        signed = about.get("signedOff")
        reference = ReferenceSet(
            living_meta_analysis_id=str(about["livingMetaAnalysis"]),
            decisions=read_decisions(folder / REFERENCE_DECISIONS_FILE),
            signed_off_by=None if signed is None else str(signed["by"]),
            signed_off_on=None if signed is None else date.fromisoformat(signed["date"]),
        )
        expected = int(about["records"])
    except (OSError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, BenchmarkError):
            raise
        raise BenchmarkError(f"{folder} holds no readable Reference Set: {error!r}") from error
    if len(reference.decisions) != expected:
        raise BenchmarkError(
            f"{folder}: {REFERENCE_DECISIONS_FILE} holds {len(reference.decisions)} decisions, "
            f"{REFERENCE_SET_FILE} says {expected}"
        )
    return reference


STUDY_LABEL_SEPARATOR = "+"


def group_into_studies(
    keys: Sequence[str], labellings: Sequence[Callable[[str], str | None]]
) -> list[list[str]]:
    """The records as studies, in first-seen order: two records are one study when any
    labelling gives them a label in common (a joint report's `NCT01+NCT02` shares `NCT01`
    with a report of that trial alone). A record without a label is a study of its own."""
    parent = {k: k for k in keys}

    def root(k: str) -> str:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for label_of in labellings:
        first_with: dict[str, str] = {}
        for k in keys:
            for label in (label_of(k) or "").split(STUDY_LABEL_SEPARATOR):
                if label := label.strip():
                    parent[root(k)] = root(first_with.setdefault(label, k))
    studies: dict[str, list[str]] = {}
    for k in keys:
        studies.setdefault(root(k), []).append(k)
    return list(studies.values())


def snapshot_order(snapshot: RecordSnapshot) -> dict[str, int]:
    return {r.key: i for i, r in enumerate(snapshot.records)}


def by_key(decisions: Sequence[ReferenceDecision]) -> dict[str, ReferenceDecision]:
    return {d.key: d for d in decisions}


def _text(value: object) -> str | None:
    return None if value is None else str(value)
