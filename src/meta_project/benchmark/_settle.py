"""The Maintainer settles the check list, and the Reference Set is signed off (#93).

The Maintainer answers the check list (`reconcile`) item by item. Each answer that sets a
record's decision, reason or study is a **verdict**, kept one per line in
`benchmark/reference/<living-meta-analysis>/maintainer.jsonl`: a decision line, as the
reviewers write them, with the check-list item it answers and the Maintainer's own words.

    {"item": "D1", "key": "pubmed:38013585", "decision": "exclude",
     "reason": "not a trial report: one-page letter", "study": null, "read": "title",
     "note": "as recommended"}

Every disagreement (D) and every study grouped differently (G) needs a verdict on each of its
records. An item the Maintainer approves as the reviewers decided it (an I or E item) needs
none; a verdict on one overturns the reviewers. The rest of the Reference Set is what both
reviewers decided, in the first reviewer's words.
"""

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._reconcile import (
    CHECK_LIST_JSON,
    CheckList,
    Reviewer,
    check_list_json,
    reconcile,
)
from meta_project.benchmark._record_snapshot import RecordSnapshot, read_record_snapshot
from meta_project.benchmark._reference_set import (
    ReferenceDecision,
    ReferenceSet,
    SignOff,
    by_key,
    check_decisions,
    parse_decision,
    read_decisions,
)

MAINTAINER_FILE = "maintainer.jsonl"


@dataclass(frozen=True)
class MaintainerVerdict:
    item: str
    """The check-list item answered (`D1`, `G2`, `I14`...)."""
    decision: ReferenceDecision
    note: str | None
    """The Maintainer's words, or how the verdict was reached."""


def settle(
    snapshot: RecordSnapshot,
    first: Reviewer,
    second: Reviewer,
    check_list: CheckList,
    verdicts: Sequence[MaintainerVerdict],
    signed_off: SignOff,
) -> ReferenceSet:
    """The signed-off Reference Set: one decision per snapshot record, in its order."""
    items = {item.id: item for item in check_list.items}
    counts = Counter(v.decision.key for v in verdicts)
    problems = [f"{key}: decided twice" for key, n in counts.items() if n > 1]
    for v in verdicts:
        if v.item not in items:
            problems.append(f"{v.item} is not an item of the check list")
        elif v.decision.key not in items[v.item].keys:
            problems.append(f"{v.decision.key} is not a record of {v.item}")
    if problems:
        raise BenchmarkError("the Maintainer's verdicts: " + "; ".join(dict.fromkeys(problems)))

    settled = {v.decision.key: v.decision for v in verdicts}
    open_items = [
        item.id
        for item in (*check_list.disagreements, *check_list.grouped_differently)
        if not set(item.keys) <= settled.keys()
    ]
    if open_items:
        raise BenchmarkError(f"items not settled by the Maintainer: {', '.join(open_items)}")

    a, b = by_key(first.decisions), by_key(second.decisions)
    decisions = tuple(settled.get(r.key) or _agreed(a[r.key], b[r.key]) for r in snapshot.records)
    if problems := list(check_decisions(snapshot, decisions)):
        raise BenchmarkError(
            f"the Reference Set has {len(problems)} problems, first: {problems[0]}"
        )
    return ReferenceSet(snapshot.living_meta_analysis_id, decisions, signed_off)


def _agreed(first: ReferenceDecision, second: ReferenceDecision) -> ReferenceDecision:
    if first.decision != second.decision:  # settle() has checked every disagreement is settled
        raise BenchmarkError(f"{first.key}: the reviewers disagree and no verdict settles it")
    return first


def read_maintainer_verdicts(path: Path) -> tuple[MaintainerVerdict, ...]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise BenchmarkError(f"cannot read the Maintainer's verdicts: {error}") from error
    verdicts: list[MaintainerVerdict] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            try:
                data = json.loads(line)
                verdicts.append(
                    MaintainerVerdict(str(data["item"]), parse_decision(data), data.get("note"))
                )
            except (ValueError, TypeError, KeyError) as error:
                raise BenchmarkError(f"{path}:{number}: {error}") from error
    return tuple(verdicts)


def settle_folder(folder: Path, signed_off: SignOff) -> ReferenceSet:
    """`settle` on a Living Meta-analysis's reference folder: its snapshot, the reviewers and
    the seed its `check-list.json` names, and `maintainer.jsonl`. The check list is drawn
    again and must match the one on file, so the verdicts answer the items the Maintainer
    read."""
    try:
        on_file = json.loads((folder / CHECK_LIST_JSON).read_text(encoding="utf-8"))
        names = [str(n) for n in on_file["reviewers"]]
        seed = int(on_file["seed"])
        sampled = sum(1 for item in on_file["items"] if item["kind"] == "sampled_exclude")
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise BenchmarkError(f"{folder} holds no readable check list: {error!r}") from error
    snapshot = read_record_snapshot(folder)
    first, second = (Reviewer(n, read_decisions(folder / "reviewers" / n)) for n in names)
    check_list = reconcile(snapshot, first, second, seed=seed, excludes_sampled=sampled)
    if check_list_json(check_list) != on_file:
        raise BenchmarkError(
            f"{folder}: the reviewers' decisions no longer give the check list on file"
        )
    verdicts = read_maintainer_verdicts(folder / MAINTAINER_FILE)
    return settle(snapshot, first, second, check_list, verdicts, signed_off)
