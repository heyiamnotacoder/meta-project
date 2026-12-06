"""Load the Drucker 2024 Seed's workbook (JAMA Dermatol, Supplement 1) as Included Studies
(#10).

The workbook is one row per arm, per scale, per timepoint (docs/seed-dataset-audit.md).
The Seed published the `gemtc` code that turns it into each analysis's data
(`AD-NMA-Nov-2023-statistical-code.docx`, functions `fpd` and `fnma`); these are its rules
for the main analyses, the adult networks up to 16 weeks the article reports:

1. Binary rows are those with both `n` and `cases`; events are `cases` rounded as R's
   `round` does (half to even), since a few arms give a percentage of `n`. Continuous
   rows are the others: each arm's change from baseline and its SE, worked out as the
   Seed's code does (`_changes`), with the SD as SE * sqrt(n). Where an SE leans on
   other rows (the study's other arms, its reference arms), they are recorded too.
2. Adults: the row's `include` contains "A" (R's `grepl("A", include)`, case and all, so
   "BC" and "Not Found!" are left out), and the study's label doesn't contain
   "Adolescents".
3. Short term: the row's `time`, in lower case, is "s".
4. Whole populations: rows with a `subgroup` are left out.
5. Per arm, the scale with the lowest number in the analysis's `OutcomeCodes` column.
6. Arms keep the Seed's dose-level nodes, matched to Treatments by `slug`. Then the design
   rules of `extraction` apply, as for any study (ADR-0006, ADR-0012): arms outside the
   network are left out, arms on one Treatment combined. Crossover trials are used as
   extracted: the Seed's eMethods say it took the first randomised period.
7. Continuous Outcomes leave out Pacor Italy 2004, as the Seed's analysis script does
   (`DN <- filter(dn, study != "Pacor Italy 2004", ...)`, with no reason given).
8. Studies are kept whatever they connect to: the Seed analyses the largest connected
   network, and the engine pools the reference's (`stats`). They are the same network
   (placebo's) in every Outcome of this Seed.

What is not loaded is returned in `SeedLoad.set_aside`, with the reason, for the
Maintainer's check. Numbers that cannot be read are also recorded in the study file as
reported without data. A study with arms on fewer than two Treatments is not: it adds
nothing to the network, as in the Seed's own analysis. The Seed's data may be
republished (CC BY 4.0), with attribution.
"""

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from meta_project.evidence import (
    ArmData,
    DataSource,
    EvidenceError,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    ReportedWithoutData,
    RoB1Judgement,
    StudyDesign,
)
from meta_project.extraction import (
    ParallelDesign,
    ReportedArm,
    ReportedMeanArm,
    ReportedOutcome,
    apply_design_rules,
    describe,
)
from meta_project.seed._drucker_2024._changes import Change, changes, is_continuous, number
from meta_project.seed._drucker_2024._outcomes import ANALYSES, WORKBOOK
from meta_project.seed._drucker_2024._rob import judgements
from meta_project.seed._ids import slug
from meta_project.seed._types import SeedLoad, SetAside
from meta_project.seed._workbook import Row, read_rows

DATASET = "drucker-living-nma"
"""The Seed's folder in `seed-sources/` (ADR-0004)."""

SOURCE_FILE = f"seed-sources/{DATASET}/{WORKBOOK}"

_DESIGNS: Mapping[str, StudyDesign] = {"p": "parallel", "c": "crossover"}
"""STUDIES `pc`: parallel-group or crossover."""

_NOT_IN_CONTINUOUS = ("Pacor Italy 2004",)
"""Rule 7: studies the Seed's analysis script leaves out of its continuous analyses."""

_ArmReader = Callable[[Row, list[str]], ReportedArm | ReportedMeanArm | str]
"""Reads one row as an arm, noting anything worth noting, or says why it cannot."""


@dataclass(frozen=True)
class _Kind:
    """How the rows of one kind of Outcome (binary, continuous) are read."""

    rows: list[Row]
    read_arm: _ArmReader
    note: str | None = None
    """True of every arm read, for the study file's sources."""
    leans_on: Callable[[Row], tuple[int, ...]] = lambda _row: ()
    """Other rows a row's numbers were worked out from."""


@dataclass(frozen=True)
class _Loaded:
    """One Outcome of one study, ready for its study file."""

    arms: ArmData
    source: DataSource


@dataclass
class _Study:
    outcomes: dict[str, _Loaded] = field(default_factory=dict)
    without_data: dict[str, ReportedWithoutData] = field(default_factory=dict)


def load_drucker_2024(seed_folder: Path, definition: LivingMetaAnalysisDefinition) -> SeedLoad:
    """Read the Seed's workbook in `seed_folder` for every Outcome of `definition`, whose
    Treatment ids are the `slug`s of the Seed's node codes."""
    missing = [o.id for o in definition.outcomes if o.id not in ANALYSES]
    if missing:
        raise EvidenceError(f"no Seed analysis for Outcomes {missing}")
    path = seed_folder / WORKBOOK
    treatments = {t.id for t in definition.treatments}
    rows_by_label = {r.text("study"): r for r in read_rows(path, "STUDIES", header_row=2)}
    priorities = _priorities(read_rows(path, "OutcomeCodes"))
    all_rows = list(read_rows(path, "OUTCOMES"))
    references = {
        (r.text("study"), r.text("treatment"))
        for r in read_rows(path, "ARMS", header_row=2)
        if r.cells.get("ref") == 1
    }
    changed = changes(all_rows, references)
    by_kind: Mapping[str, _Kind] = {
        "binary": _Kind(
            [r for r in all_rows if _binary(r) and _main_analysis(r)],
            lambda row, notes: _count_arm(row, treatments, notes),
        ),
        "continuous": _Kind(
            [
                r
                for r in all_rows
                if r.number in changed
                and _main_analysis(r)
                and r.text("study") not in _NOT_IN_CONTINUOUS
            ],
            lambda row, notes: _mean_arm(row, changed[row.number], treatments, notes),
            note="changes from baseline; each SD = SE x sqrt(n)",
            leans_on=lambda row: changed[row.number].rows,
        ),
    }

    studies: defaultdict[str, _Study] = defaultdict(_Study)
    set_aside: list[SetAside] = []
    for outcome in definition.outcomes:
        scales = priorities[ANALYSES[outcome.id]]
        kind = by_kind[outcome.kind]
        by_study: defaultdict[str, list[Row]] = defaultdict(list)
        for row in kind.rows:
            if row.text("outcome") in scales:
                by_study[row.text("study")].append(row)
        for label, study_rows in sorted(by_study.items()):
            design = _design(rows_by_label, label)
            loaded = _load_outcome(outcome.id, label, _preferred(study_rows, scales), kind, design)
            if isinstance(loaded, _Loaded):
                studies[label].outcomes[outcome.id] = loaded
                continue
            set_aside.append(loaded)
            if loaded.recorded_as is not None:
                without = ReportedWithoutData(loaded.recorded_as, loaded.reason)
                studies[label].without_data[outcome.id] = without

    rob = judgements(rows_by_label.values(), path, SOURCE_FILE)
    return SeedLoad(
        studies=tuple(
            _included(label, study, rows_by_label[label], rob.get(label))
            for label, study in sorted(studies.items(), key=lambda item: slug(item[0]))
        ),
        set_aside=tuple(set_aside),
    )


def _design(rows_by_label: Mapping[str, Row], label: str) -> StudyDesign | None:
    row = rows_by_label.get(label)
    if row is None:
        raise EvidenceError(f"{WORKBOOK}: OUTCOMES study {label!r} has no STUDIES row")
    return _DESIGNS.get(row.text("pc").lower())


def _binary(row: Row) -> bool:
    return not is_continuous(row) and number(row, "n") is not None


def _main_analysis(row: Row) -> bool:
    """Rules 2-4: adults, short term, whole population."""
    return (
        "A" in row.text("include")
        and "Adolescents" not in row.text("study")
        and row.text("time").lower() == "s"
        and not row.text("subgroup")
    )


def _priorities(rows: Iterable[Row]) -> dict[str, dict[str, float]]:
    """Each analysis's scales, with the number that ranks them (lower is preferred)."""
    analyses = set(ANALYSES.values())
    result: dict[str, dict[str, float]] = {a: {} for a in analyses}
    for row in rows:
        for analysis in analyses:
            rank = row.cells.get(analysis)
            if isinstance(rank, int | float):
                result[analysis][row.text("outcome")] = float(rank)
    return result


def _preferred(rows: list[Row], scales: Mapping[str, float]) -> list[Row]:
    """Rule 5: for each arm, its row on the preferred scale."""
    by_arm: defaultdict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_arm[row.text("treatment")].append(row)
    chosen = []
    for node, arm_rows in by_arm.items():
        best = min(scales[r.text("outcome")] for r in arm_rows)
        preferred = [r for r in arm_rows if scales[r.text("outcome")] == best]
        if len(preferred) > 1:
            numbers = ", ".join(str(r.number) for r in preferred)
            raise EvidenceError(f"{WORKBOOK}: {node} has several rows ({numbers}) on one scale")
        chosen.extend(preferred)
    return sorted(chosen, key=lambda r: r.number)


def _load_outcome(
    outcome_id: str,
    label: str,
    rows: list[Row],
    kind: _Kind,
    design: StudyDesign | None,
) -> _Loaded | SetAside:
    notes: list[str] = []
    arms: list[ReportedArm | ReportedMeanArm] = []
    unreadable = False
    for row in rows:
        read = kind.read_arm(row, notes)
        if not isinstance(read, str):
            arms.append(read)
        else:
            notes.append(read)
            unreadable = True
    numbers = tuple(sorted({r.number for r in rows}.union(*(kind.leans_on(r) for r in rows))))

    def set_aside(why: str, recorded_as: NoDataReason | None) -> SetAside:
        reason = f"{why}: {'; '.join(notes)}." if notes else f"{why}."
        return SetAside(outcome_id, label, DataSource(SOURCE_FILE, numbers), reason, recorded_as)

    if len({a.treatment for a in arms if a.treatment is not None}) < 2:
        if unreadable:
            return set_aside("Numbers could not be read", "data-not-extractable")
        return set_aside("Arms on fewer than two Treatments of the network", None)
    if design == "crossover":
        notes.append("crossover trial: data used as the Seed extracted them (first period)")
    applied = apply_design_rules(ParallelDesign(), {outcome_id: ReportedOutcome(_same_kind(arms))})
    if outcome_id in applied.unusable:
        return set_aside(applied.unusable[outcome_id].rstrip("."), "unusable-design")
    notes.extend(describe(adjustment) for adjustment in applied.adjustments.get(outcome_id, ()))
    if kind.note:
        notes.insert(0, kind.note)
    return _Loaded(
        applied.outcomes[outcome_id], DataSource(SOURCE_FILE, numbers, "; ".join(notes) or None)
    )


def _same_kind(
    arms: list[ReportedArm | ReportedMeanArm],
) -> tuple[ReportedArm, ...] | tuple[ReportedMeanArm, ...]:
    counts = tuple(a for a in arms if isinstance(a, ReportedArm))
    means = tuple(a for a in arms if isinstance(a, ReportedMeanArm))
    if counts and means:
        raise EvidenceError("one Outcome read as both counts and means")
    return counts or means


def _count_arm(row: Row, treatments: set[str], notes: list[str]) -> ReportedArm | str:
    """The row's arm, or why its numbers could not be read. A rounded count is noted."""
    node = row.text("treatment")
    cases, total = row.cells["cases"], row.cells["n"]
    if not isinstance(cases, int | float) or not isinstance(total, int | float):
        return f"row {row.number} ({node}): n and cases are not numbers"
    if total != int(total) or not 0 <= cases <= total:
        return f"row {row.number} ({node}): {cases:g} of {total:g} is not a count"
    events = round(cases)
    if events != cases:
        notes.append(f"{node} events rounded as the Seed's code does: {cases:g} -> {events}")
    treatment = slug(node)
    return ReportedArm(
        f"{node} (row {row.number})",
        treatment if treatment in treatments else None,
        events,
        int(total),
    )


def _mean_arm(
    row: Row, change: Change, treatments: set[str], notes: list[str]
) -> ReportedMeanArm | str:
    """The row's arm: its change from baseline, with SD = SE * sqrt(n), since the Seed
    analysed the SE (ADR-0016: a derived SD is named in the provenance). How the change
    was worked out, and from which other rows, is noted."""
    node = row.text("treatment")
    total = number(row, "n")
    if total is None or total != int(total) or total < 2:
        return f"row {row.number} ({node}): n is not a number of participants"
    if change.how:
        with_rows = ""
        if change.rows:
            word = "row" if len(change.rows) == 1 else "rows"
            with_rows = f" (with {word} {', '.join(map(str, change.rows))})"
        notes.append(f"{node}: {change.how}{with_rows}")
    treatment = slug(node)
    return ReportedMeanArm(
        f"{node} (row {row.number})",
        treatment if treatment in treatments else None,
        change.mean,
        change.standard_error * math.sqrt(total),
        int(total),
    )


def _included(label: str, study: _Study, row: Row, rob1: RoB1Judgement | None) -> IncludedStudy:
    return IncludedStudy(
        id=slug(label),
        label=label,
        outcomes={o: loaded.arms for o, loaded in study.outcomes.items()},
        reported_without_data=study.without_data,
        pmid=row.text("PMID") or None,
        registry_ids=registry_ids(row.text("NCT")),
        design=_DESIGNS.get(row.text("pc").lower()),
        sources={o: loaded.source for o, loaded in study.outcomes.items()},
        rob1=rob1,
    )


_REGISTRY_PREFIXES = {"Dutch Trial Register ": "", "JapicCTI ": "JapicCTI-"}
"""How the STUDIES sheet writes ids from registries other than ClinicalTrials.gov, and
how the registry itself writes them (`NTR1916`, `JapicCTI-173740`)."""


def registry_ids(text: str) -> tuple[str, ...]:
    """The STUDIES `NCT` cell as registry ids. NCT numbers lost their prefix (and one its
    leading zero, the cell being a number)."""
    if not text:
        return ()
    if text.isdigit():
        return (f"NCT{text.zfill(8)}",)
    for written, prefix in _REGISTRY_PREFIXES.items():
        if text.startswith(written):
            return (prefix + text.removeprefix(written),)
    return (text,)
