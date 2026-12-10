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
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any, Literal, cast, get_args

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._record_snapshot import RecordSnapshot
from meta_project.benchmark._reference_standard import ReferenceStudy, ledger_key

Decision = Literal["include", "exclude"]
Read = Literal["title", "abstract", "full_text"]
"""What a decision was made on. `title` only when the record has no abstract."""

EXCLUSION_REASONS = (
    "not a trial report",
    "not randomised",
    "population",
    "intervention",
    "comparator",
    "no results",
    "preprint",
    "other",
)
"""What an exclusion's reason starts with (`docs/reference-review.md`), before a colon and
the detail, so prompt tuning can count exclusions by reason."""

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
class SignOff:
    by: str
    on: date


@dataclass(frozen=True)
class ReferenceSet:
    living_meta_analysis_id: str
    decisions: tuple[ReferenceDecision, ...]
    """One per snapshot record, in the snapshot's order."""
    signed_off: SignOff | None
    """None until the Maintainer signs it off (#93)."""

    @property
    def reference_studies(self) -> tuple[ReferenceStudy, ...]:
        """The Reference Set as a reference standard to score screening against (ADR-0027).
        Records sharing a study label are one study (`group_into_studies`). A study with an
        included record is an included study, and all its records are its reports; every
        other record is judged on its own, with its own reason."""
        decided = by_key(self.decisions)
        studies: list[ReferenceStudy] = []
        for group in group_into_studies(list(decided), [lambda k: decided[k].study]):
            records = [decided[k] for k in group]
            if any(d.decision == "include" for d in records):
                studies.append(
                    ReferenceStudy(
                        _joint_label(d.study for d in records),
                        "include",
                        None,
                        frozenset(ledger_key(d.key) for d in records),
                    )
                )
            else:
                studies.extend(
                    ReferenceStudy(d.study, "exclude", d.reason, frozenset({ledger_key(d.key)}))
                    for d in records
                )
        return tuple(studies)

    @property
    def included_studies(self) -> tuple[ReferenceStudy, ...]:
        return tuple(s for s in self.reference_studies if s.decision == "include")

    def only(self, keys: Collection[str]) -> "ReferenceSet":
        """The decisions on these records alone, as a run on some Batches is scored."""
        wanted = set(keys)
        return replace(self, decisions=tuple(d for d in self.decisions if d.key in wanted))


def read_decisions(path: Path) -> tuple[ReferenceDecision, ...]:
    """A decision file, or every `*.jsonl` part in a reviewer's folder, in name order."""
    parts = sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    if not parts:
        raise BenchmarkError(f"{path} holds no decision files (*.jsonl)")
    return tuple(d for part in parts for d in read_json_lines(part, parse_decision))


def read_json_lines[T](path: Path, parse: Callable[[Mapping[str, Any]], T]) -> tuple[T, ...]:
    """Every non-blank line of a JSON Lines file, parsed; a bad line names its file and line."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise BenchmarkError(f"cannot read {path}: {error}") from error
    parsed: list[T] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            try:
                parsed.append(parse(json.loads(line)))
            except (ValueError, TypeError, KeyError) as error:
                raise BenchmarkError(f"{path}:{number}: {error}") from error
    return tuple(parsed)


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
        if d.decision == "exclude":
            if not (d.reason or "").strip():
                problems.append(f"{d.key}: an exclusion needs a reason")
            elif reason_category(d.reason) not in EXCLUSION_REASONS:
                problems.append(
                    f"{d.key}: an exclusion's reason starts with one of "
                    f"{', '.join(EXCLUSION_REASONS)}, then a colon, not {d.reason!r}"
                )
        if d.decision == "include" and not d.study:
            problems.append(f"{d.key}: an inclusion needs the study it belongs to")
        if d.read is None:
            problems.append(f"{d.key}: says nothing of what was read")
    return tuple(problems)


def reason_category(reason: str | None) -> str:
    """The category an exclusion's reason starts with: the text before its first colon."""
    return (reason or "").split(":", 1)[0].strip()


def read_reference_set(folder: Path) -> ReferenceSet:
    try:
        about = json.loads((folder / REFERENCE_SET_FILE).read_text(encoding="utf-8"))
        signed = about.get("signedOff")
        living_meta_analysis_id = str(about["livingMetaAnalysis"])
        signed_off = (
            None
            if signed is None
            else SignOff(str(signed["by"]), date.fromisoformat(signed["date"]))
        )
        expected = int(about["records"])
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise BenchmarkError(f"{folder} holds no readable Reference Set: {error!r}") from error
    reference = ReferenceSet(
        living_meta_analysis_id, read_decisions(folder / REFERENCE_DECISIONS_FILE), signed_off
    )
    if len(reference.decisions) != expected:
        raise BenchmarkError(
            f"{folder}: {REFERENCE_DECISIONS_FILE} holds {len(reference.decisions)} decisions, "
            f"{REFERENCE_SET_FILE} says {expected}"
        )
    return reference


def write_reference_set(reference: ReferenceSet, folder: Path) -> Path:
    """A signed-off Reference Set is the answer key every Tuning Run is scored against, so a
    Reference Set already there is never replaced."""
    if reference.signed_off is None:
        raise BenchmarkError("only a signed-off Reference Set is written")
    about = folder / REFERENCE_SET_FILE
    if about.exists() or (folder / REFERENCE_DECISIONS_FILE).exists():
        raise BenchmarkError(f"{folder} already holds a Reference Set; it is not replaced")
    (folder / REFERENCE_DECISIONS_FILE).write_text(
        "".join(
            json.dumps(decision_line(d), ensure_ascii=False) + "\n" for d in reference.decisions
        ),
        encoding="utf-8",
    )
    about.write_text(
        json.dumps(
            {
                "livingMetaAnalysis": reference.living_meta_analysis_id,
                "records": len(reference.decisions),
                "signedOff": {
                    "by": reference.signed_off.by,
                    "date": reference.signed_off.on.isoformat(),
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return about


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


def by_key(decisions: Sequence[ReferenceDecision]) -> dict[str, ReferenceDecision]:
    return {d.key: d for d in decisions}


def _joint_label(labels: Iterable[str | None]) -> str:
    """One study's label from its records' (`NCT01` and `NCT01+NCT02` make `NCT01+NCT02`)."""
    parts = (p.strip() for label in labels for p in (label or "").split(STUDY_LABEL_SEPARATOR))
    return STUDY_LABEL_SEPARATOR.join(dict.fromkeys(p for p in parts if p))


def _text(value: object) -> str | None:
    return None if value is None else str(value)
