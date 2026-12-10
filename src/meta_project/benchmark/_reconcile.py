"""Reconcile two reviewers' decisions into one check list for the Maintainer (#92, #89).

The list holds what a human must see before a Reference Set is signed off: every record the
reviewers decided differently, every set of records they grouped into studies differently,
every agreed inclusion, and a seeded random sample of the agreed exclusions.
"""

import json
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._record_snapshot import RecordSnapshot, SnapshotRecord
from meta_project.benchmark._reference_set import (
    ReferenceDecision,
    by_key,
    check_decisions,
    decision_line,
    group_into_studies,
    read_decisions,
)

CHECK_LIST_MARKDOWN = "check-list.md"
CHECK_LIST_JSON = "check-list.json"
REVIEWERS_FOLDER = "reviewers"
"""Each reviewer's decisions are in `reviewers/<reviewer>/` beside the snapshot."""

ItemKind = Literal["disagreement", "grouped_differently", "agreed_include", "sampled_exclude"]
_PREFIX: dict[ItemKind, str] = {
    "disagreement": "D",
    "grouped_differently": "G",
    "agreed_include": "I",
    "sampled_exclude": "E",
}


@dataclass(frozen=True)
class Reviewer:
    name: str
    decisions: tuple[ReferenceDecision, ...]


@dataclass(frozen=True)
class Verdict:
    reviewer: str
    decision: ReferenceDecision


@dataclass(frozen=True)
class CheckItem:
    id: str
    """`D1`, `G1`, `I1`, `E1`...: what the Maintainer answers with."""
    kind: ItemKind
    keys: tuple[str, ...]
    """The records, in the snapshot's order."""
    verdicts: tuple[Verdict, ...]
    """Both reviewers' decision on each record."""


@dataclass(frozen=True)
class CheckList:
    living_meta_analysis_id: str
    reviewers: tuple[str, str]
    seed: int
    disagreements: tuple[CheckItem, ...]
    grouped_differently: tuple[CheckItem, ...]
    agreed_includes: tuple[CheckItem, ...]
    """One item per study, as either reviewer grouped it."""
    sampled_excludes: tuple[CheckItem, ...]
    agreed_excludes: int
    """How many agreed exclusions the sample was drawn from."""

    @property
    def items(self) -> tuple[CheckItem, ...]:
        return (
            *self.disagreements,
            *self.grouped_differently,
            *self.agreed_includes,
            *self.sampled_excludes,
        )


def reconcile(
    snapshot: RecordSnapshot,
    first: Reviewer,
    second: Reviewer,
    seed: int,
    excludes_sampled: int,
) -> CheckList:
    for reviewer in (first, second):
        if problems := check_decisions(snapshot, reviewer.decisions):
            raise BenchmarkError(
                f"{reviewer.name}'s decisions are not complete ({len(problems)} problems), "
                f"first: {problems[0]}"
            )
    a, b = by_key(first.decisions), by_key(second.decisions)
    keys = [r.key for r in snapshot.records]

    def item(kind: ItemKind, number: int, members: Sequence[str]) -> CheckItem:
        return CheckItem(
            id=f"{_PREFIX[kind]}{number}",
            kind=kind,
            keys=tuple(members),
            verdicts=tuple(
                Verdict(reviewer.name, decisions[key])
                for key in members
                for reviewer, decisions in ((first, a), (second, b))
            ),
        )

    differ = [k for k in keys if a[k].decision != b[k].decision]
    included = [k for k in keys if a[k].decision == b[k].decision == "include"]
    excluded = [k for k in keys if a[k].decision == b[k].decision == "exclude"]
    studies = group_into_studies(included, [lambda k: a[k].study, lambda k: b[k].study])
    grouped_differently = [
        s
        for s in studies
        if _partition(s, lambda k: a[k].study) != _partition(s, lambda k: b[k].study)
    ]
    sample = random.Random(seed).sample(excluded, min(excludes_sampled, len(excluded)))
    order = {k: i for i, k in enumerate(keys)}
    return CheckList(
        living_meta_analysis_id=snapshot.living_meta_analysis_id,
        reviewers=(first.name, second.name),
        seed=seed,
        disagreements=tuple(item("disagreement", n, [k]) for n, k in enumerate(differ, 1)),
        grouped_differently=tuple(
            item("grouped_differently", n, s) for n, s in enumerate(grouped_differently, 1)
        ),
        agreed_includes=tuple(item("agreed_include", n, s) for n, s in enumerate(studies, 1)),
        sampled_excludes=tuple(
            item("sampled_exclude", n, [k])
            for n, k in enumerate(sorted(sample, key=order.__getitem__), 1)
        ),
        agreed_excludes=len(excluded),
    )


def _partition(
    keys: Sequence[str], label: Callable[[str], str | None]
) -> frozenset[frozenset[str]]:
    return frozenset(frozenset(group) for group in group_into_studies(keys, [label]))


def write_check_list(check_list: CheckList, snapshot: RecordSnapshot, folder: Path) -> Path:
    """`check-list.md`, for the Maintainer to read (links, no abstracts: the repository is
    public), and `check-list.json`, the same items for a program to read. A check list
    already there is never replaced: its sample is the one the Maintainer checks."""
    if (folder / CHECK_LIST_JSON).exists():
        raise BenchmarkError(f"{folder} already holds a check list; it is not replaced")
    records = {r.key: r for r in snapshot.records}
    (folder / CHECK_LIST_JSON).write_text(
        json.dumps(check_list_json(check_list), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    markdown = folder / CHECK_LIST_MARKDOWN
    markdown.write_text(_markdown(check_list, records), encoding="utf-8")
    return markdown


def redraw_check_list(
    folder: Path, snapshot: RecordSnapshot
) -> tuple[CheckList, Reviewer, Reviewer]:
    """The check list on file in `folder`, drawn again from the reviewers and the seed it
    names, with the two reviewers. Refused if the draw no longer gives the list on file: the
    Maintainer answered the items on file."""
    try:
        on_file = json.loads((folder / CHECK_LIST_JSON).read_text(encoding="utf-8"))
        names = [str(n) for n in on_file["reviewers"]]
        seed = int(on_file["seed"])
        sampled = sum(1 for item in on_file["items"] if item["kind"] == "sampled_exclude")
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise BenchmarkError(f"{folder} holds no readable check list: {error!r}") from error
    first, second = (Reviewer(n, read_decisions(folder / REVIEWERS_FOLDER / n)) for n in names)
    check_list = reconcile(snapshot, first, second, seed=seed, excludes_sampled=sampled)
    if check_list_json(check_list) != on_file:
        raise BenchmarkError(
            f"{folder}: the reviewers' decisions no longer give the check list on file"
        )
    return check_list, first, second


def check_list_json(check_list: CheckList) -> dict[str, Any]:
    """The check list as `check-list.json` holds it."""
    return {
        "livingMetaAnalysis": check_list.living_meta_analysis_id,
        "reviewers": list(check_list.reviewers),
        "seed": check_list.seed,
        "agreedExcludes": check_list.agreed_excludes,
        "items": [
            {
                "id": item.id,
                "kind": item.kind,
                "keys": list(item.keys),
                "verdicts": [
                    {"reviewer": v.reviewer, **decision_line(v.decision)} for v in item.verdicts
                ],
            }
            for item in check_list.items
        ],
    }


def _markdown(check_list: CheckList, records: dict[str, SnapshotRecord]) -> str:
    first, second = check_list.reviewers
    grouped = {k for item in check_list.grouped_differently for k in item.keys}
    lines = [
        f"# Check list: {check_list.living_meta_analysis_id}",
        "",
        f"Two reviewers ({first} and {second}) screened every record of the Record Snapshot "
        "on their own, following `docs/reference-review.md`. Please check each item below and "
        "answer with its number and your call, for example `D3 include` or `E12 exclude`. "
        "For a study, say which records belong together if the reviewers differ.",
        "",
        "| Section | Items |",
        "| --- | ---: |",
        f"| D. Reviewers disagree | {len(check_list.disagreements)} |",
        f"| G. Grouped into studies differently | {len(check_list.grouped_differently)} |",
        f"| I. Both include (one item per study) | {len(check_list.agreed_includes)} |",
        f"| E. Both exclude: random sample (seed {check_list.seed}) "
        f"| {len(check_list.sampled_excludes)} of {check_list.agreed_excludes} |",
        "",
    ]
    sections: list[tuple[str, Sequence[CheckItem]]] = [
        ("D. Reviewers disagree", check_list.disagreements),
        ("G. Grouped into studies differently", check_list.grouped_differently),
        ("I. Both include", check_list.agreed_includes),
        ("E. Both exclude (random sample)", check_list.sampled_excludes),
    ]
    for heading, items in sections:
        lines += [f"## {heading}", ""]
        if not items:
            lines += ["None.", ""]
        for item in items:
            note = (
                " (grouped differently, see G)"
                if item.kind == "agreed_include" and set(item.keys) & grouped
                else ""
            )
            lines += [f"### {item.id}{note}", ""]
            for key in item.keys:
                record = records[key]
                lines.append(
                    f"- **{record.title}** ({record.entry_date.isoformat()}, "
                    f"{record.kind.replace('_', ' ')}) {_links(record)}"
                )
                for verdict in (v for v in item.verdicts if v.decision.key == key):
                    d = verdict.decision
                    parts: list[str] = [d.decision]
                    if d.study:
                        parts.append(f"study `{d.study}`")
                    if d.read:
                        parts.append(f"read {d.read.replace('_', ' ')}")
                    reason = f": {d.reason}" if d.reason else ""
                    lines.append(f"  - {verdict.reviewer}: {', '.join(parts)}{reason}")
            lines.append("")
    return "\n".join(lines)


def _links(record: SnapshotRecord) -> str:
    links: list[str] = []
    if record.pmid:
        links.append(f"[PubMed {record.pmid}](https://pubmed.ncbi.nlm.nih.gov/{record.pmid}/)")
    elif record.source == "europepmc":
        links.append(f"[Europe PMC](https://europepmc.org/article/{record.native_id})")
    if record.doi:
        links.append(f"[doi](https://doi.org/{record.doi})")
    links += [
        f"[{rid}](https://clinicaltrials.gov/study/{rid})" if rid.startswith("NCT") else rid
        for rid in record.registry_ids
    ]
    return " · ".join(links)
