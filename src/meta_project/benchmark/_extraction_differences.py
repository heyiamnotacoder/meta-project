"""Every difference between two reference extractors' work, and the check list that shows
them for settling (#98, ADR-0030).

An item is an Outcome's data (numbers, the Treatments its arms map to, or the kind of
data, by the Tuning Run's own agreement rule), an Outcome one gives data for and the other
doesn't, an Outcome one reports without data and the other leaves out, a design, or a
RoB 2 judgement. The check list is written to settle from; sign-off refuses unless it is
still what the two folders give, so a verdict never lands on a difference it wasn't for.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, get_args

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_agreement import OutcomeVerdict, compare_outcome
from meta_project.benchmark._extraction_plan import ExtractionPlan
from meta_project.benchmark._extractors import Extractor
from meta_project.evidence import IncludedStudy, OutcomeData

CHECK_LIST_FILE = "extraction-check-list"
VERDICTS_FILE = "extraction-verdicts.jsonl"

Difference = Literal[
    "design",
    "different_numbers",
    "different_arms",
    "different_kind",
    "data_or_not",
    "reported_or_not",
    "rob2",
]
DIFFERENCES: tuple[Difference, ...] = get_args(Difference)

_DATA: Mapping[OutcomeVerdict, Difference] = {
    "different_numbers": "different_numbers",
    "different_arms": "different_arms",
    "different_kind": "different_kind",
}
_WITHOUT_DATA = ("not_extractable", "unusable_design")
"""The study-file keys of an Outcome reported without data."""


@dataclass(frozen=True)
class ExtractionDifference:
    id: str
    """`<study>:design`, `<study>:<outcome>` or `<study>:<outcome>:rob2`."""
    study: str
    outcome: str | None
    difference: Difference
    first: str
    second: str
    """What each extractor gave, as the check list shows it."""


def compare_extractions(
    plan: ExtractionPlan, first: Extractor, second: Extractor
) -> tuple[ExtractionDifference, ...]:
    """Every difference between `extractor-1`'s and `extractor-2`'s complete work, study by
    study in the plan's order: the design, then each Outcome, then RoB 2 on each Outcome
    both give data for."""
    if (first.name, second.name) != ("extractor-1", "extractor-2"):
        raise BenchmarkError("compare extractor-1 with extractor-2, in that order")
    found: list[ExtractionDifference] = []
    for planned in plan.studies:
        a, b = _both(planned.study, first, second)
        ra, rb = first.raw[a.id], second.raw[a.id]
        if a.design != b.design:
            found.append(
                ExtractionDifference(
                    f"{a.id}:design", a.id, None, "design", str(a.design), str(b.design)
                )
            )
        outcomes = _outcomes_of(a, b)
        for outcome in outcomes:
            difference = _outcome_difference(a, b, outcome)
            if difference is not None:
                found.append(
                    ExtractionDifference(
                        f"{a.id}:{outcome}",
                        a.id,
                        outcome,
                        difference,
                        _describe(ra, outcome),
                        _describe(rb, outcome),
                    )
                )
        for outcome in outcomes:
            ja, jb = a.rob2.get(outcome), b.rob2.get(outcome)
            if outcome not in a.outcomes or outcome not in b.outcomes:
                continue
            if ja is None or jb is None:
                continue  # `check_extractions` refuses an Outcome with data and no RoB 2.
            if (ja.overall, dict(ja.domains)) != (jb.overall, dict(jb.domains)):
                found.append(
                    ExtractionDifference(
                        f"{a.id}:{outcome}:rob2",
                        a.id,
                        outcome,
                        "rob2",
                        _json(ra.get("rob2", {}).get(outcome)),
                        _json(rb.get("rob2", {}).get(outcome)),
                    )
                )
    return tuple(found)


def _outcomes_of(a: IncludedStudy, b: IncludedStudy) -> list[str]:
    """Every Outcome either study gives data for or reports without data, once each."""
    return list(
        dict.fromkeys(
            [*a.outcomes, *a.reported_without_data, *b.outcomes, *b.reported_without_data]
        )
    )


def _both(study: str, first: Extractor, second: Extractor) -> tuple[IncludedStudy, IncludedStudy]:
    missing = [e.name for e in (first, second) if study not in e.studies]
    if missing:
        raise BenchmarkError(f"{study}: no study file from {', '.join(missing)}")
    return first.studies[study], second.studies[study]


def _outcome_difference(a: IncludedStudy, b: IncludedStudy, outcome: str) -> Difference | None:
    da, db = a.outcomes.get(outcome), b.outcomes.get(outcome)
    if da is None and db is None:
        reported = (outcome in a.reported_without_data, outcome in b.reported_without_data)
        return "reported_or_not" if reported[0] != reported[1] else None
    if da is None or db is None:
        return "data_or_not"
    return _data_difference(da, db)


def _data_difference(da: OutcomeData, db: OutcomeData) -> Difference | None:
    """Agreement both ways: the rule takes its rounding from the less precise number."""
    for verdict in (compare_outcome(da, db), compare_outcome(db, da)):
        if verdict != "agreed":
            return _DATA.get(verdict, "different_numbers")
    return None


def _describe(raw: Mapping[str, Any], outcome: str) -> str:
    keys = ("outcomes", "sources", *_WITHOUT_DATA)
    parts = {key: (raw.get(key) or {}).get(outcome) for key in keys}
    return _json({k: v for k, v in parts.items() if v is not None})


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_extraction_check_list(differences: Sequence[ExtractionDifference], folder: Path) -> Path:
    """The differences to settle, as `extraction-check-list.md` (to read) and `.json` (the
    same items, which sign-off checks are still current)."""
    (folder / f"{CHECK_LIST_FILE}.json").write_text(
        json.dumps([_item(d) for d in differences], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# Reference Extraction: differences to settle",
        "",
        f"{len(differences)} differences between extractor-1 and extractor-2. Settle each "
        f"with a line in `{VERDICTS_FILE}` (docs/reference-review.md).",
    ]
    for d in differences:
        lines += [
            "",
            f"## {d.id}: {d.difference}",
            "",
            f"- extractor-1: `{d.first}`",
            f"- extractor-2: `{d.second}`",
        ]
    path = folder / f"{CHECK_LIST_FILE}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _item(difference: ExtractionDifference) -> dict[str, Any]:
    item = asdict(difference)
    item["extractor-1"], item["extractor-2"] = item.pop("first"), item.pop("second")
    return item


def read_extraction_check_list(folder: Path) -> tuple[ExtractionDifference, ...]:
    path = folder / f"{CHECK_LIST_FILE}.json"
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
        return tuple(_difference(item) for item in items)
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise BenchmarkError(f"{path}: not a readable check list ({error!r})") from error


def _difference(item: Mapping[str, Any]) -> ExtractionDifference:
    difference = item["difference"]
    if difference not in DIFFERENCES:
        raise ValueError(f"no such difference: {difference!r}")
    outcome = item["outcome"]
    return ExtractionDifference(
        str(item["id"]),
        str(item["study"]),
        None if outcome is None else str(outcome),
        difference,
        str(item["extractor-1"]),
        str(item["extractor-2"]),
    )
