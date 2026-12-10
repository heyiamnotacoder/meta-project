"""Two extractors' study files, their differences, and the settled Reference Extraction
(#98, ADR-0029).

Each extractor writes, on its own, one study file per planned study in the evidence
store's format, plus the Treatments new to the network its studies use:

    benchmark/reference/<living-meta-analysis>/extractors/<name>/studies/<study>.yaml
    benchmark/reference/<living-meta-analysis>/extractors/<name>/treatments.yaml

`compare_extractions` lists every difference: an Outcome's data (numbers, the Treatments
its arms map to, or the kind of data), an Outcome one gives data for and the other
doesn't, a design, a RoB 2 judgement. Each difference is settled by a verdict, which takes
one extractor's answer or gives another, and says who settled it and why. The settled
studies start from the first extractor's file, so everything both agree on is kept as it
is; `write_settled_extraction` writes them, with their new Treatments, once.
"""

import copy
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, cast, get_args

import yaml

from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._extraction_agreement import compare_outcome
from meta_project.benchmark._extraction_plan import (
    REFERENCE_STUDIES_DIR,
    ExtractionPlan,
    read_extraction_plan,
    rewrite_extraction_plan,
)
from meta_project.benchmark._reference_set import SignOff, read_json_lines
from meta_project.evidence import (
    EvidenceError,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    Treatment,
    TreatmentAddition,
    parse_study,
    read_added_treatments,
    treatments_of,
)

TREATMENTS_FILE = "treatments.yaml"
"""New Treatments, in the evidence store's `added-treatments.yaml` format."""
REFERENCE_VERSION = "reference-extraction"
"""The version a settled new Treatment is recorded as added by."""
VERDICTS_FILE = "extraction-verdicts.jsonl"
CHECK_LIST_FILE = "extraction-check-list"

_PER_OUTCOME = ("outcomes", "sources", "rob2", "not_extractable", "unusable_design")
"""The keys of a study file that hold something for one Outcome."""
_ITEM_KEYS = {"outcome": "outcomes", "source": "sources", "rob2": "rob2"} | {
    k: k for k in ("not_extractable", "unusable_design")
}
"""A verdict's `value` keys for an Outcome, and the study-file keys they go in."""


@dataclass(frozen=True)
class Extractor:
    """One extractor's work, read and checked against the network."""

    name: str
    definition: LivingMetaAnalysisDefinition
    """The network the studies were read against, before the extractor's new Treatments."""
    studies: Mapping[str, IncludedStudy]
    raw: Mapping[str, Mapping[str, Any]]
    """Each study file as written."""
    treatments: tuple[Treatment, ...]


def _network(
    definition: LivingMetaAnalysisDefinition, folder: Path
) -> tuple[LivingMetaAnalysisDefinition, tuple[Treatment, ...]]:
    try:
        treatments = read_added_treatments(folder / TREATMENTS_FILE)
        return definition.with_treatments(treatments), treatments
    except (EvidenceError, KeyError) as error:
        raise BenchmarkError(f"{folder / TREATMENTS_FILE}: {error}") from error


def _study_files(folder: Path) -> list[Path]:
    return sorted((folder / REFERENCE_STUDIES_DIR).glob("*.yaml"))


def check_extractions(
    plan: ExtractionPlan,
    definition: LivingMetaAnalysisDefinition,
    folder: Path,
    partial: bool = False,
) -> tuple[str, ...]:
    """Every problem with an extractor's work, empty when it is complete: a study file for
    each planned study (`partial` leaves out those not written yet) and for no other, each
    readable against the network plus the extractor's new Treatments, named for its id,
    with RoB 2 for every Outcome it gives data for, and every new Treatment used."""
    try:
        network, treatments = _network(definition, folder)
    except BenchmarkError as error:
        return (str(error),)
    planned = {s.study for s in plan.studies}
    problems: list[str] = []
    written: set[str] = set()
    used: set[str] = set()
    for path in _study_files(folder):
        written.add(path.stem)
        if path.stem not in planned:
            problems.append(f"{path.stem}: not planned for extraction")
            continue
        try:
            study = _parse(path, _read(path), network)
        except BenchmarkError as error:
            problems.append(f"{path.stem}: {error}")
            continue
        used.update(t for data in study.outcomes.values() for t in treatments_of(data))
        if missing := [o for o in study.outcomes if o not in study.rob2]:
            problems.append(f"{path.stem}: no RoB 2 for {', '.join(missing)}")
    if not partial:
        problems += [f"{s}: no study file" for s in sorted(planned - written)]
        problems += [
            f"{t.id}: a new Treatment no study uses" for t in treatments if t.id not in used
        ]
    return tuple(problems)


def read_extractor(folder: Path, definition: LivingMetaAnalysisDefinition) -> Extractor:
    network, treatments = _network(definition, folder)
    raw = {path.stem: _read(path) for path in _study_files(folder)}
    studies = {
        study: _parse(folder / f"{study}.yaml", data, network) for study, data in raw.items()
    }
    return Extractor(folder.name, definition, studies, raw, treatments)


def _read(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise BenchmarkError(f"{path}: not readable ({error})") from error
    if not isinstance(data, dict):
        raise BenchmarkError(f"{path}: not a study file")
    return data


def _parse(
    path: Path, data: Mapping[str, Any], network: LivingMetaAnalysisDefinition
) -> IncludedStudy:
    try:
        study = parse_study(data, network, path)
    except EvidenceError as error:
        raise BenchmarkError(str(error)) from error
    if study.id != path.stem:
        raise BenchmarkError(f"{path} holds {study.id!r}: a study's file is named for its id")
    return study


Difference = Literal[
    "design", "different_numbers", "different_arms", "different_kind", "data_or_not", "rob2"
]


@dataclass(frozen=True)
class ExtractionDifference:
    id: str
    """`<study>:design`, `<study>:<outcome>` or `<study>:<outcome>:rob2`."""
    study: str
    outcome: str | None
    difference: Difference
    first: str
    second: str
    """What each extractor gave, for the check list."""


def compare_extractions(
    plan: ExtractionPlan, first: Extractor, second: Extractor
) -> tuple[ExtractionDifference, ...]:
    """Every difference between two extractors' complete work, study by study in the plan's
    order: the design, then each Outcome's data (`agrees` within the source's rounding),
    then RoB 2 on each Outcome both give data for."""
    found: list[ExtractionDifference] = []
    for planned in plan.studies:
        a, b = _both(planned.study, first, second)
        if a.design != b.design:
            found.append(
                ExtractionDifference(
                    f"{a.id}:design", a.id, None, "design", str(a.design), str(b.design)
                )
            )
        outcomes = list(
            dict.fromkeys(
                [*a.outcomes, *a.reported_without_data, *b.outcomes, *b.reported_without_data]
            )
        )
        for outcome in outcomes:
            difference = _outcome_difference(a, b, outcome)
            if difference is not None:
                found.append(
                    ExtractionDifference(
                        f"{a.id}:{outcome}",
                        a.id,
                        outcome,
                        difference,
                        _describe(first.raw[a.id], outcome),
                        _describe(second.raw[a.id], outcome),
                    )
                )
        for outcome in outcomes:
            ra, rb = a.rob2.get(outcome), b.rob2.get(outcome)
            judged = outcome in a.outcomes and outcome in b.outcomes and ra and rb
            if judged and (ra.overall, dict(ra.domains)) != (rb.overall, dict(rb.domains)):  # type: ignore[union-attr]
                found.append(
                    ExtractionDifference(
                        f"{a.id}:{outcome}:rob2",
                        a.id,
                        outcome,
                        "rob2",
                        _rob2_text(first.raw[a.id], outcome),
                        _rob2_text(second.raw[a.id], outcome),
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
        return None  # Reported without data, or not at all: nothing is scored.
    if da is None or db is None:
        return "data_or_not"
    verdict = compare_outcome(da, db)
    if verdict == "agreed" and compare_outcome(db, da) == "agreed":
        return None
    return cast(Difference, verdict if verdict != "agreed" else "different_numbers")


def _describe(raw: Mapping[str, Any], outcome: str) -> str:
    parts = {key: raw.get(key, {}).get(outcome) for key in _PER_OUTCOME if key != "rob2"}
    return json.dumps({k: v for k, v in parts.items() if v is not None}, ensure_ascii=False)


def _rob2_text(raw: Mapping[str, Any], outcome: str) -> str:
    return json.dumps(raw.get("rob2", {}).get(outcome), ensure_ascii=False)


Take = Literal["extractor-1", "extractor-2", "given"]
TAKES: tuple[Take, ...] = get_args(Take)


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
    `source`, `rob2`, `not_extractable`, `unusable_design` (what is left out is removed);
    for RoB 2, `rob2`; for the design, `design`."""


def parse_extraction_verdict(line: Mapping[str, Any]) -> ExtractionVerdict:
    take = line["take"]
    if take not in TAKES:
        raise ValueError(f"take must be one of {', '.join(TAKES)}, not {take!r}")
    value = line.get("value")
    if (take == "given") != (value is not None):
        raise ValueError("a value is given with `given`, and only then")
    if not str(line.get("by") or "").strip() or not str(line.get("note") or "").strip():
        raise ValueError("a verdict says who settled it (by) and why (note)")
    return ExtractionVerdict(
        str(line["item"]), cast(Take, take), str(line["by"]), str(line["note"]), value
    )


def read_extraction_verdicts(path: Path) -> tuple[ExtractionVerdict, ...]:
    return read_json_lines(path, parse_extraction_verdict) if path.exists() else ()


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
    verdicts: Sequence[ExtractionVerdict],
) -> SettledExtraction:
    """The settled studies: the first extractor's files with each verdict applied. Refused
    unless every difference has exactly one verdict and every verdict settles a difference."""
    differences = {d.id: d for d in compare_extractions(plan, first, second)}
    counts: dict[str, int] = {}
    for verdict in verdicts:
        counts[verdict.item] = counts.get(verdict.item, 0) + 1
    problems = [f"{i}: not settled" for i in differences if i not in counts]
    problems += [f"{i}: no such difference" for i in counts if i not in differences]
    problems += [f"{i}: settled {n} times" for i, n in counts.items() if n > 1]
    if problems:
        raise BenchmarkError("; ".join(problems))
    raw = {s.study: copy.deepcopy(dict(first.raw[s.study])) for s in plan.studies}
    for verdict in verdicts:
        difference = differences[verdict.item]
        _apply(raw[difference.study], difference, verdict, second.raw[difference.study])
    # The new Treatments the settled studies use, as the first extractor named them where
    # it has them, each recorded against the first study that uses it.
    named = {t.id: t for t in (*second.treatments, *first.treatments)}
    first_use: dict[str, str] = {}
    for s in plan.studies:
        for treatment in _raw_treatments(raw[s.study]):
            if treatment in named:
                first_use.setdefault(treatment, s.study)
    treatments = tuple(
        Treatment(t, named[t].name, TreatmentAddition(REFERENCE_VERSION, study))
        for t, study in first_use.items()
    )
    try:
        network = first.definition.with_treatments(treatments)
    except EvidenceError as error:
        raise BenchmarkError(f"the settled new Treatments: {error}") from error
    studies = tuple(_parse(Path(f"{s.study}.yaml"), raw[s.study], network) for s in plan.studies)
    return SettledExtraction(plan, studies, tuple(raw[s.study] for s in plan.studies), treatments)


def _raw_treatments(raw: Mapping[str, Any]) -> list[str]:
    """The Treatment ids a study file's Outcomes name, in order, before it is parsed."""
    found: list[str] = []
    for data in (raw.get("outcomes") or {}).values():
        if isinstance(data, dict):
            arms = [data.get("baseline") or {}, *(data.get("contrasts") or [])]
        else:
            arms = list(data or [])
        found += [str(a["treatment"]) for a in arms if isinstance(a, dict) and "treatment" in a]
    return list(dict.fromkeys(found))


def _apply(
    raw: dict[str, Any],
    difference: ExtractionDifference,
    verdict: ExtractionVerdict,
    other: Mapping[str, Any],
) -> None:
    if verdict.take == "extractor-1":
        return
    if difference.difference == "design":
        source = other if verdict.take == "extractor-2" else dict(verdict.value or {})
        raw["design"] = source.get("design")
        return
    outcome = cast(str, difference.outcome)
    keys = {"rob2": "rob2"} if difference.difference == "rob2" else _ITEM_KEYS
    if verdict.take == "extractor-2":
        given = {k: other.get(key, {}).get(outcome) for k, key in keys.items()}
    else:
        unknown = set(verdict.value or {}) - set(keys)
        if unknown:
            raise BenchmarkError(f"{verdict.item}: a given value has no {sorted(unknown)}")
        given = {k: (verdict.value or {}).get(k) for k in keys}
    for k, key in keys.items():
        part = dict(raw.get(key) or {})
        if given[k] is None:
            part.pop(outcome, None)
        else:
            part[outcome] = copy.deepcopy(given[k])
        raw[key] = part


def write_settled_extraction(settled: SettledExtraction, folder: Path, sign_off: SignOff) -> Path:
    """The settled studies and their new Treatments, written once, and the plan signed off:
    from then on every extraction Tuning Run scores against them."""
    plan = read_extraction_plan(folder)
    if plan.signed_off is not None or (folder / REFERENCE_STUDIES_DIR).exists():
        raise BenchmarkError(f"{folder} already holds a settled Reference Extraction")
    if [s.study for s in plan.studies] != [s.study for s in settled.plan.studies]:
        raise BenchmarkError(f"{folder}: the plan on file is not the one settled")
    studies = folder / REFERENCE_STUDIES_DIR
    studies.mkdir()
    for study, raw in zip(settled.studies, settled.raw, strict=True):
        (studies / f"{study.id}.yaml").write_text(
            yaml.safe_dump(dict(raw), sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
    if settled.treatments:
        _write_treatments(settled.treatments, folder / TREATMENTS_FILE)
    return rewrite_extraction_plan(replace(plan, signed_off=sign_off), folder)


def _write_treatments(treatments: Iterable[Treatment], path: Path) -> None:
    data = {
        "treatments": [
            {"id": t.id, "name": t.name, "version": t.added.version, "study": t.added.study}
            for t in treatments
            if t.added is not None
        ]
    }
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def reference_treatments(folder: Path) -> tuple[Treatment, ...]:
    """The new Treatments a signed-off Reference Extraction's studies use. A Tuning Run
    extracts on the network with them, as the daily run would once the first report of
    each new drug had added it (ADR-0029)."""
    try:
        return read_added_treatments(folder / TREATMENTS_FILE)
    except EvidenceError as error:
        raise BenchmarkError(str(error)) from error


def write_extraction_check_list(
    differences: Sequence[ExtractionDifference], first: str, second: str, folder: Path
) -> Path:
    """The differences to settle, as `extraction-check-list.md` (to read) and `.json` (the
    same items, for the verdicts)."""
    items = [
        {
            "id": d.id,
            "study": d.study,
            "outcome": d.outcome,
            "difference": d.difference,
            first: d.first,
            second: d.second,
        }
        for d in differences
    ]
    (folder / f"{CHECK_LIST_FILE}.json").write_text(
        json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# Reference Extraction: differences to settle",
        "",
        f"{len(differences)} differences between {first} and {second}. Settle each with a "
        f"line in `{VERDICTS_FILE}` (docs/reference-review.md).",
    ]
    for d in differences:
        lines += [
            "",
            f"## {d.id}: {d.difference}",
            "",
            f"- {first}: `{d.first}`",
            f"- {second}: `{d.second}`",
        ]
    path = folder / f"{CHECK_LIST_FILE}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
