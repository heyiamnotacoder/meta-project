"""Load the Cochrane Lax 2024 Seed's per-outcome workbooks as Included Studies (#9).

The workbooks hold one row per pairwise comparison, with both arms side by side, or for a
multi-arm study one row per arm under a head row (docs/seed-dataset-audit.md). The Seed's
own analysis datasets were not published, so these are the rules its results and its
few published analysis files (`pairs_*.xlsx`) show it used, applied per Outcome:

1. Short-term rows only (the Seed's NMAs are all short-term).
2. Each arm's node is the Seed's own; steroids take theirs from the CSR141 potency.
   Arms whose node is not a Treatment of the NMA (unlicensed doses, for example) are
   left out.
3. Counts: whole numbers as they are; "73 (69%)" is 73; a bare percentage is that share
   of the arm's denominator, rounded half up. Anything else leaves the arm out.
4. A study's whole-population rows are used. Only when it reports nothing but subgroups
   (by age, by dosing schedule) are the subgroups summed.
5. Arms on the same Treatment are combined. An arm shared by two comparisons is taken
   once, from its first row.
6. When one comparison is reported at several short-term timepoints, the latest is used.
   When it is reported more than once at one timepoint (two adverse event rows of the
   same kind), the first row is used, unless `CHOSEN_ROWS` records otherwise.
7. Within-participant (split-body) studies: events and denominators are divided by
   1 + ICC, ICC 0.5, and rounded half up: the Seed's "variance-adjusted denominators".
8. RoB 2 is the Seed's, from the row used; an empty overall cell is filled by the Seed's
   own rule from the domains.

What is not loaded is returned in `SeedLoad.set_aside`, with the reason, for the
Maintainer's check.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from meta_project.evidence import (
    ArmCount,
    DataSource,
    EvidenceError,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    RoB2Judgement,
    RoB2Level,
    StudyDesign,
)
from meta_project.seed._cochrane_lax_2024._cells import (
    ROB2_DOMAINS,
    ROB2_OVERALL,
    Count,
    Unusable,
    count,
    node,
    rob2_level,
    rob2_overall,
    round_half_up,
)
from meta_project.seed._cochrane_lax_2024._outcomes import (
    CHARACTERISTICS,
    OUTCOMES,
    OutcomeSource,
)
from meta_project.seed._types import SeedLoad, SetAside
from meta_project.seed._workbook import Row, read_rows

DATASET = "seed-sources/cochrane-lax-2024"
"""Where the Seed's files are, relative to the repository root (ADR-0004)."""

WITHIN_PARTICIPANT_ICC = 0.5
"""The Seed's assumed intraclass correlation for split-body studies (Lax 2024, Methods)."""

CHOSEN_ROWS: Mapping[tuple[str, str], tuple[int, str]] = {}
"""(Outcome id, study label) -> (spreadsheet row of the head row to use, why), where the
Seed used another row than rule 6 picks."""

Side = Literal["Intervention", "Comparator"]


@dataclass(frozen=True)
class _Arm:
    row: Row
    side: Side


@dataclass
class _Block:
    """One head row and the arms under it: one comparison, or one multi-arm table."""

    study: str
    head: Row
    arms: list[_Arm] = field(default_factory=list)

    @property
    def rows(self) -> tuple[int, ...]:
        return tuple(sorted({self.head.number, *(a.row.number for a in self.arms)}))


def load_cochrane_lax_2024(sources: Path, definition: LivingMetaAnalysisDefinition) -> SeedLoad:
    """Read `sources` (the `seed-sources/cochrane-lax-2024` folder) for every Outcome of
    `definition`, whose Treatment names must be the Seed's node names."""
    missing = [o.id for o in definition.outcomes if o.id not in OUTCOMES]
    if missing:
        raise EvidenceError(f"no Seed workbook for Outcomes {missing}")
    treatments = {t.name: t.id for t in definition.treatments}
    designs = _designs(read_rows(sources / CHARACTERISTICS))

    by_study: dict[str, dict[str, tuple[tuple[ArmCount, ...], DataSource, RoB2Judgement | None]]]
    by_study = {}
    set_aside: list[SetAside] = []
    for outcome in definition.outcomes:
        source = OUTCOMES[outcome.id]
        blocks = _blocks(read_rows(sources / source.path))
        for study, study_blocks in _by_study(b for b in blocks if _wanted(b, source)).items():
            loaded = _load_outcome(
                outcome.id, study, study_blocks, source, treatments, designs.get(study)
            )
            if isinstance(loaded, SetAside):
                set_aside.append(loaded)
            else:
                by_study.setdefault(study, {})[outcome.id] = loaded

    studies = tuple(
        IncludedStudy(
            id=_study_id(label),
            label=label,
            outcomes={o: arms for o, (arms, _, _) in outcomes.items()},
            design=designs.get(label),
            sources={o: src for o, (_, src, _) in outcomes.items()},
            rob2={o: rob for o, (_, _, rob) in outcomes.items() if rob is not None},
        )
        for label, outcomes in sorted(by_study.items())
    )
    return SeedLoad(studies=studies, set_aside=tuple(set_aside))


def _label(text: str) -> str:
    return " ".join(text.replace(",", " ").split())


def _study_id(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


_DESIGNS: dict[str, StudyDesign] = {
    "parallel-group": "parallel",
    "within-participant": "within-participant",
    "crossover": "crossover",
}


def _designs(rows: Iterable[Row]) -> dict[str, StudyDesign]:
    designs: dict[str, StudyDesign] = {}
    study = ""
    for row in rows:
        study = _label(row.text("Study")) or study
        design = _DESIGNS.get(row.text("Design (category)").lower())
        if study and design and study not in designs:
            designs[study] = design
    return designs


def _blocks(rows: Iterable[Row]) -> list[_Block]:
    blocks: list[_Block] = []
    for row in rows:
        if study := _label(row.text("Study")):
            block = _Block(study, row, [_Arm(row, "Intervention")])
            if row.text("Comparator node"):
                block.arms.append(_Arm(row, "Comparator"))
            blocks.append(block)
        elif blocks and row.text("Intervention node"):
            blocks[-1].arms.append(_Arm(row, "Intervention"))
    return blocks


def _wanted(block: _Block, source: OutcomeSource) -> bool:
    if block.head.text("Timepoint (category)").lower() != "short-term":
        return False
    if source.adverse_events is None:
        return True
    return block.head.text("Adverse event").lower() in source.adverse_events


def _by_study(blocks: Iterable[_Block]) -> dict[str, list[_Block]]:
    by_study: dict[str, list[_Block]] = {}
    for block in blocks:
        by_study.setdefault(block.study, []).append(block)
    return by_study


def _whole_population(block: _Block) -> bool:
    return block.head.text("Within-trial subgroup?").lower() in ("", "all")


def _load_outcome(
    outcome_id: str,
    study: str,
    blocks: Sequence[_Block],
    source: OutcomeSource,
    treatments: Mapping[str, str],
    design: StudyDesign | None,
) -> tuple[tuple[ArmCount, ...], DataSource, RoB2Judgement | None] | SetAside:
    notes: list[str] = []
    whole = [b for b in blocks if _whole_population(b)]
    if whole:
        chosen = _one_per_comparison(outcome_id, study, whole, notes)
    else:
        chosen = list(blocks)
        subgroups = ", ".join(b.head.text("Within-trial subgroup?") for b in blocks)
        notes.append(f"only subgroups reported ({subgroups}); summed")

    totals: dict[str, tuple[int, int]] = {}
    for block in chosen:
        in_block: dict[str, tuple[int, int]] = {}
        for arm in block.arms:
            read = _arm(arm, source, treatments, notes)
            if read is None:
                continue
            treatment, events, total = read
            if treatment in in_block:
                notes.append(f"arms on {treatment} combined (row {arm.row.number})")
            e, n = in_block.get(treatment, (0, 0))
            in_block[treatment] = (e + events, n + total)
        for treatment, (events, total) in in_block.items():
            if not whole:
                e, n = totals.get(treatment, (0, 0))
                totals[treatment] = (e + events, n + total)
            elif treatment not in totals:
                totals[treatment] = (events, total)

    data_source = DataSource(
        file=f"{DATASET}/{source.path}",
        rows=tuple(sorted({r for b in chosen for r in b.rows})),
        note=None,
    )
    if len(totals) < 2:
        reason = "; ".join(notes) or "fewer than two arms"
        return SetAside(outcome_id, study, data_source, f"fewer than two Treatments: {reason}")

    if design == "within-participant":
        adjusted = {t: (_adjust(e), _adjust(n)) for t, (e, n) in totals.items()}
        notes.append(
            "within-participant: "
            + ", ".join(
                f"{e}/{n} -> {adjusted[t][0]}/{adjusted[t][1]}" for t, (e, n) in totals.items()
            )
            + f" (divided by 1 + ICC {WITHIN_PARTICIPANT_ICC})"
        )
        totals = adjusted

    arms = tuple(ArmCount(t, e, n) for t, (e, n) in totals.items())
    data_source = DataSource(data_source.file, data_source.rows, "; ".join(notes) or None)
    return arms, data_source, _rob2(chosen[0].head)


def _adjust(value: int) -> int:
    return round_half_up(value / (1 + WITHIN_PARTICIPANT_ICC))


def _one_per_comparison(
    outcome_id: str, study: str, blocks: Sequence[_Block], notes: list[str]
) -> list[_Block]:
    """Rule 6: one block for each set of arms (comparison)."""
    if (choice := CHOSEN_ROWS.get((outcome_id, study))) is not None:
        row, why = choice
        notes.append(f"row {row} used: {why}")
        return [b for b in blocks if b.head.number == row]
    groups: dict[frozenset[str], list[_Block]] = {}
    for block in blocks:
        key = frozenset(
            f"{a.side}:{a.row.text(f'{a.side} node')}:{a.row.text(f'{a.side} potency (CSR141)')}"
            for a in block.arms
        )
        groups.setdefault(key, []).append(block)
    chosen = []
    for group in groups.values():
        if len(group) == 1:
            chosen.append(group[0])
            continue
        timepoints = [b.head.text("Timepoint (detail)") for b in group]
        if len(set(timepoints)) > 1:
            chosen.append(group[-1])
            notes.append(f"latest of several timepoints used ({timepoints[-1]!r})")
        else:
            chosen.append(group[0])
            others = ", ".join(str(b.head.number) for b in group[1:])
            notes.append(f"first of {len(group)} rows used; rows {others} not used")
    return sorted(chosen, key=lambda b: b.head.number)


def _arm(
    arm: _Arm, source: OutcomeSource, treatments: Mapping[str, str], notes: list[str]
) -> tuple[str, int, int] | None:
    side, row = arm.side, arm.row
    try:
        name = node(row.text(f"{side} node"), row.text(f"{side} potency (CSR141)"))
    except Unusable as problem:
        notes.append(f"row {row.number}: {problem}")
        return None
    treatment = treatments.get(name)
    if treatment is None:
        notes.append(f"{name!r} (row {row.number}) is not a Treatment of the NMA; left out")
        return None
    try:
        total: Count | None = count(row.cells.get(f"{side} denominator"))
    except Unusable:
        total = None
    try:
        events = count(
            row.cells.get(f"{side} {source.count}"), None if total is None else total.value
        )
        if total is None:
            raise Unusable(f"no denominator: {row.text(f'{side} denominator')!r}")
    except Unusable as problem:
        notes.append(f"{name!r} (row {row.number}) left out: {problem}")
        return None
    if events.value > total.value:
        notes.append(f"{name!r} (row {row.number}) left out: more events than participants")
        return None
    if events.note:
        notes.append(f"{name!r} events are {events.note}")
    return treatment, events.value, total.value


def _rob2(head: Row) -> RoB2Judgement | None:
    domains: dict[str, RoB2Level] = {}
    for column, domain in ROB2_DOMAINS.items():
        if (level := rob2_level(head.text(column))) is not None:
            domains[domain] = level
    overall = rob2_level(head.text(ROB2_OVERALL))
    if overall is None:
        if not domains:
            return None
        overall = rob2_overall(domains)
    return RoB2Judgement(overall=overall, domains=domains)
