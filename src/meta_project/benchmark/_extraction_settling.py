"""Verdicts on the two reference extractors' differences, and the settled Reference
Extraction (#98, ADR-0030).

Each difference on the check list is settled by a verdict, which takes one extractor's
answer or gives another, and says who settled it and why. The settled studies start from
`extractor-1`'s files, so everything both agree on is kept as it is;
`write_settled_extraction` writes them, with their new Treatments, once.
"""

import copy
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, get_args

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_differences import (
    ExtractionDifference,
    compare_extractions,
)
from meta_project.benchmark._extraction_plan import (
    REFERENCE_STUDIES_DIR,
    TREATMENTS_FILE,
    ExtractionPlan,
    read_extraction_plan,
    rewrite_extraction_plan,
)
from meta_project.benchmark._extractors import (
    Extractor,
    parse_study_file,
    rob2_missing,
)
from meta_project.benchmark._reference_set import SignOff, read_json_lines
from meta_project.evidence import (
    EvidenceError,
    IncludedStudy,
    Treatment,
    TreatmentAddition,
    write_added_treatments,
    write_study_data,
)

REFERENCE_VERSION = "reference-extraction"
"""The version a settled new Treatment is recorded as added by."""
AGENT = "agent"
"""Who settled a verdict, when an agent re-read the source for a plain misreading."""
SAMPLE_SEED = 98

Take = Literal["extractor-1", "extractor-2", "given"]
TAKES: tuple[Take, ...] = get_args(Take)

_ENTRY_KEYS = {
    "outcome": "outcomes",
    "source": "sources",
    "not_extractable": "not_extractable",
    "unusable_design": "unusable_design",
    "rob2": "rob2",
}
"""A verdict's `value` keys for an Outcome's entry, and the study-file keys they go in. Its
RoB 2 is settled by an item of its own when both extractors give data and judge it
differently, and with the rest of the entry otherwise."""


@dataclass(frozen=True)
class ExtractionVerdict:
    """How one difference was settled: which extractor's answer stands, or the answer
    `given` here, who decided (the Maintainer, or the agent that re-read the source for a
    plain misreading) and why."""

    item: str
    take: Take
    by: str
    note: str
    value: Mapping[str, Any] | None = field(default=None)
    """With `given`: the study-file content for the item. For an Outcome, any of `outcome`,
    `source`, `not_extractable`, `unusable_design` (what is left out is removed) and
    `rob2` (kept when left out, unless the Outcome then has no data); for RoB 2, `rob2`;
    for the design, `design`."""


def parse_extraction_verdict(line: Mapping[str, Any]) -> ExtractionVerdict:
    take = next((t for t in TAKES if t == line["take"]), None)
    if take is None:
        raise ValueError(f"take must be one of {', '.join(TAKES)}, not {line['take']!r}")
    value = line.get("value")
    if (take == "given") != (value is not None):
        raise ValueError("a value is given with `given`, and only then")
    if value is not None and not isinstance(value, Mapping):
        raise ValueError("a given value is study-file content: a mapping")
    if not str(line.get("by") or "").strip() or not str(line.get("note") or "").strip():
        raise ValueError("a verdict says who settled it (by) and why (note)")
    return ExtractionVerdict(str(line["item"]), take, str(line["by"]), str(line["note"]), value)


def read_extraction_verdicts(path: Path) -> tuple[ExtractionVerdict, ...]:
    return read_json_lines(path, parse_extraction_verdict) if path.exists() else ()


def stale_verdicts(
    settled_from: Sequence[ExtractionDifference],
    now: Sequence[ExtractionDifference],
    verdicts: Iterable[ExtractionVerdict],
) -> tuple[str, ...]:
    """The verdicts written for a difference that is gone or now differs: an extractor
    changed its file after the check list they were settled from. Each is settled again
    (its line removed and rewritten) before the check list is redrawn."""
    before, after = {d.id: d for d in settled_from}, {d.id: d for d in now}
    return tuple(
        v.item for v in verdicts if v.item in before and before[v.item] != after.get(v.item)
    )


def agent_verdict_sample(
    verdicts: Iterable[ExtractionVerdict], size: int = 10
) -> tuple[ExtractionVerdict, ...]:
    """A fixed random sample of the agent's verdicts, for the Maintainer to spot-check."""
    by_agent = [v for v in verdicts if v.by == AGENT]
    picked = random.Random(SAMPLE_SEED).sample(by_agent, min(size, len(by_agent)))
    return tuple(sorted(picked, key=by_agent.index))


@dataclass(frozen=True)
class SettledExtraction:
    plan: ExtractionPlan
    studies: tuple[IncludedStudy, ...]
    """In the plan's order."""
    raw: tuple[Mapping[str, Any], ...]
    """Each settled study's file content."""
    treatments: tuple[Treatment, ...]
    """The new Treatments the settled studies use."""


def settle_extraction(
    plan: ExtractionPlan,
    first: Extractor,
    second: Extractor,
    check_list: Sequence[ExtractionDifference],
    verdicts: Sequence[ExtractionVerdict],
) -> SettledExtraction:
    """The settled studies: `extractor-1`'s files with each verdict applied. Refused unless
    every study's source text is stamped, the check list settled from is still what the
    two extractors give, every difference has exactly one verdict, every verdict settles a
    difference, and every settled Outcome with data has RoB 2. Who may settle what (an
    agent a plain misreading, the Maintainer a judgement) depends on the source, not on the
    kind of difference, so it is the procedure's to say (docs/reference-review.md)."""
    differences = {d.id: d for d in compare_extractions(plan, first, second)}
    problems = [f"{s.study}: no source text stamped" for s in plan.studies if s.source is None]
    if tuple(check_list) != tuple(differences.values()):
        problems.append("the check list is out of date: compare the extractions again")
    problems += _verdict_problems(differences, verdicts)
    if problems:
        raise BenchmarkError("; ".join(problems))
    raw = {s.study: copy.deepcopy(dict(first.raw[s.study])) for s in plan.studies}
    for verdict in verdicts:
        difference = differences[verdict.item]
        rob2_apart = f"{verdict.item}:rob2" in differences
        _apply(raw[difference.study], difference, verdict, second.raw[difference.study], rob2_apart)
    treatments = _settled_treatments(plan, raw, first, second)
    try:
        network = first.definition.with_treatments(treatments)
    except EvidenceError as error:
        raise BenchmarkError(f"the settled new Treatments: {error}") from error
    studies = tuple(
        parse_study_file(Path(f"{s.study}.yaml"), raw[s.study], network) for s in plan.studies
    )
    if missing := [f"{s.id}: {p}" for s in studies for p in rob2_missing(s)]:
        raise BenchmarkError("; ".join(missing))
    return SettledExtraction(plan, studies, tuple(raw[s.study] for s in plan.studies), treatments)


def _verdict_problems(
    differences: Mapping[str, ExtractionDifference], verdicts: Sequence[ExtractionVerdict]
) -> list[str]:
    counts: dict[str, int] = {}
    for verdict in verdicts:
        counts[verdict.item] = counts.get(verdict.item, 0) + 1
    problems = [f"{i}: not settled" for i in differences if i not in counts]
    problems += [f"{i}: no such difference" for i in counts if i not in differences]
    problems += [f"{i}: settled {n} times" for i, n in counts.items() if n > 1]
    return problems


def _apply(
    raw: dict[str, Any],
    difference: ExtractionDifference,
    verdict: ExtractionVerdict,
    other: Mapping[str, Any],
    rob2_apart: bool,
) -> None:
    """`verdict` applied to `raw` (extractor-1's file), with `other` extractor-2's file.
    `rob2_apart`: the Outcome's RoB 2 is settled by an item of its own."""
    if verdict.take == "extractor-1":
        return
    value = verdict.value or {}
    if difference.difference == "design":
        source = other if verdict.take == "extractor-2" else _only(verdict, {"design"})
        raw["design"] = source.get("design")
        return
    outcome = difference.outcome
    if outcome is None:
        raise BenchmarkError(f"{verdict.item}: an Outcome's item names no Outcome")
    entry: dict[str, Any]
    if difference.difference == "rob2":
        if verdict.take == "extractor-2":
            entry = {"rob2": (other.get("rob2") or {}).get(outcome)}
        else:
            entry = {"rob2": _only(verdict, {"rob2"}).get("rob2")}
    elif verdict.take == "extractor-2":
        keys = [k for k in _ENTRY_KEYS if not (rob2_apart and k == "rob2")]
        entry = {k: (other.get(_ENTRY_KEYS[k]) or {}).get(outcome) for k in keys}
    else:
        allowed = {k for k in _ENTRY_KEYS if not (rob2_apart and k == "rob2")}
        entry = {k: _only(verdict, allowed).get(k) for k in _ENTRY_KEYS if k != "rob2"}
        if "rob2" in value:
            entry["rob2"] = value["rob2"]
        elif entry["outcome"] is None:
            entry["rob2"] = None  # No data, no RoB 2.
    for k, given in entry.items():
        part = dict(raw.get(_ENTRY_KEYS[k]) or {})
        if given is None:
            part.pop(outcome, None)
        else:
            part[outcome] = copy.deepcopy(given)
        raw[_ENTRY_KEYS[k]] = part


def _only(verdict: ExtractionVerdict, keys: set[str]) -> Mapping[str, Any]:
    """A given value, refused if it holds anything else than `keys` allow."""
    value = verdict.value or {}
    if unknown := set(value) - keys:
        raise BenchmarkError(f"{verdict.item}: a given value here has no {sorted(unknown)}")
    return value


def _settled_treatments(
    plan: ExtractionPlan,
    raw: Mapping[str, Mapping[str, Any]],
    first: Extractor,
    second: Extractor,
) -> tuple[Treatment, ...]:
    """The new Treatments the settled studies use, as `extractor-1` named them where it has
    them, each recorded against the first study that uses it."""
    named = {t.id: t for t in (*second.treatments, *first.treatments)}
    first_use: dict[str, str] = {}
    for s in plan.studies:
        for treatment in _raw_treatments(raw[s.study]):
            if treatment in named:
                first_use.setdefault(treatment, s.study)
    return tuple(
        Treatment(t, named[t].name, TreatmentAddition(REFERENCE_VERSION, study))
        for t, study in first_use.items()
    )


def _raw_treatments(raw: Mapping[str, Any]) -> list[str]:
    """The Treatment ids a study file's Outcomes name, in order. Read before the study is
    parsed, because parsing needs the network these Treatments complete."""
    found: list[str] = []
    for data in (raw.get("outcomes") or {}).values():
        if isinstance(data, dict):
            arms = [data.get("baseline") or {}, *(data.get("contrasts") or [])]
        else:
            arms = list(data or [])
        found += [str(a["treatment"]) for a in arms if isinstance(a, dict) and "treatment" in a]
    return list(dict.fromkeys(found))


def write_settled_extraction(settled: SettledExtraction, folder: Path, sign_off: SignOff) -> Path:
    """The settled studies and their new Treatments, written once, and the plan signed off:
    from then on every extraction Tuning Run scores against them."""
    plan = read_extraction_plan(folder)
    if plan.signed_off is not None or (folder / REFERENCE_STUDIES_DIR).exists():
        raise BenchmarkError(f"{folder} already holds a settled Reference Extraction")
    if plan != settled.plan:
        raise BenchmarkError(f"{folder}: the plan on file is not the one settled")
    studies = folder / REFERENCE_STUDIES_DIR
    studies.mkdir()
    for study, raw in zip(settled.studies, settled.raw, strict=True):
        write_study_data(studies / f"{study.id}.yaml", raw)
    if settled.treatments:
        write_added_treatments(folder / TREATMENTS_FILE, settled.treatments)
    return rewrite_extraction_plan(replace(plan, signed_off=sign_off), folder)
