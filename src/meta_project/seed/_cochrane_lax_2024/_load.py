"""Load the Cochrane Lax 2024 Seed's per-outcome workbooks as Included Studies (#9).

The workbooks hold one row per pairwise comparison, with both arms side by side, or for a
multi-arm study one row per arm under a head row (docs/seed-dataset-audit.md). The Seed's
own analysis datasets were not published, so these are the rules its results and its
few published analysis files (`pairs_*.xlsx`) show it used, applied per Outcome:

1. Short-term rows only (the Seed's NMAs are all short-term).
2. Each arm's node is the Seed's own; steroids take theirs from the CSR141 potency.
   Names are matched exactly, as the Seed matched them: its own analysis file has
   NCT01037881 with two arms only, so its "LEO29102 0.10%" arm never met the node
   "LEO29102 0.1%". Arms whose node is not a Treatment of the NMA (unlicensed doses,
   "TCS unclassified") are left out.
3. Counts: whole numbers as they are; "73 (69%)" is 73; a bare percentage is that share
   of the arm's denominator, rounded half up. Anything else leaves the arm out.
4. A study's whole-population rows are used. Only when it reports nothing but subgroups
   (by age, by dosing schedule) are the subgroups summed.
5. An arm shared by two comparisons is taken once when both rows give it the same
   counts (one control group). With different counts the rows are different
   participants, and the arm's counts are summed: Griffiths 2002 reproduces the Seed's
   cipamfylline estimate only this way. Then the design
   rules of `extraction` apply: arms outside the network are left out and arms on one
   Treatment are combined (ADR-0006).
6. When one comparison is reported at several short-term timepoints, the latest is used.
   When it is reported more than once at one timepoint (two adverse event rows of the
   same kind), the first row is used; for adverse events, the last row with the first
   row's label.
7. Within-participant (split-body) studies: events and denominators are divided by
   1 + ICC, ICC 0.5, and rounded half up: the Seed's "variance-adjusted denominators"
   (`extraction.WithinParticipantDesign`). Crossover studies are used as reported, as
   the Seed's workbooks give them.
8. RoB 2 is the Seed's, from the row used. An empty overall cell is filled by the Seed's
   stated rule from the domains and marked `overall_derived`.

What is not loaded is returned in `SeedLoad.set_aside`, with the reason, for the
Maintainer's check. An Outcome whose numbers could not be read, or that the design rules
make unusable, is also recorded in the study file as reported without data (ADR-0006), so
the page lists it. One whose only other arms are on drugs outside the network is not: the
study adds nothing to that network, as in the Seed's own analysis.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from meta_project.evidence import (
    ArmCount,
    ArmData,
    DataSource,
    EvidenceError,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    ReportedWithoutData,
    RoB2Judgement,
    RoB2Level,
    StudyDesign,
)
from meta_project.extraction import (
    ParallelDesign,
    ReportedArm,
    ReportedOutcome,
    WithinParticipantDesign,
    apply_design_rules,
    describe,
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
)
from meta_project.seed._cochrane_lax_2024._outcomes import (
    CHARACTERISTICS,
    OUTCOMES,
    OutcomeSource,
)
from meta_project.seed._types import SeedLoad, SetAside
from meta_project.seed._workbook import Cell, Row, read_rows

DATASET = "cochrane-lax-2024"
"""The Seed's folder in `seed-sources/` (ADR-0004)."""

WITHIN_PARTICIPANT_ICC = 0.5
"""The Seed's assumed intraclass correlation for split-body studies (Lax 2024, Methods)."""

DESIGN_LABELS = {"Barba-Rubio 1976": "Barba-Rubio 1976 BC"}
"""Studies whose label in the Characteristics workbook differs from the outcome workbooks."""

Side = Literal["Intervention", "Comparator"]


@dataclass(frozen=True)
class _Arm:
    """One side of a workbook row: its columns are "<side> node", "<side> denominator"..."""

    row: Row
    side: Side

    def text(self, column: str) -> str:
        return self.row.text(f"{self.side} {column}")

    def cell(self, column: str) -> Cell:
        return self.row.cells.get(f"{self.side} {column}")

    @property
    def node_key(self) -> str:
        return f"{self.side}:{self.text('node')}:{self.text('potency (CSR141)')}"


@dataclass
class _Block:
    """One head row and the arms under it: one comparison, or one multi-arm table."""

    study_label: str
    head: Row
    arms: list[_Arm] = field(default_factory=list)

    @property
    def rows(self) -> tuple[int, ...]:
        return tuple(sorted({self.head.number, *(a.row.number for a in self.arms)}))


@dataclass(frozen=True)
class _Loaded:
    """One Outcome of one study, ready for its study file."""

    arms: tuple[ArmCount, ...]
    source: DataSource
    rob2: RoB2Judgement | None


@dataclass
class _Study:
    outcomes: dict[str, _Loaded] = field(default_factory=dict)
    without_data: dict[str, ReportedWithoutData] = field(default_factory=dict)


def load_cochrane_lax_2024(seed_folder: Path, definition: LivingMetaAnalysisDefinition) -> SeedLoad:
    """Read the Seed's workbooks in `seed_folder` for every Outcome of `definition`,
    whose Treatment names must be the Seed's node names."""
    missing = [o.id for o in definition.outcomes if o.id not in OUTCOMES]
    if missing:
        raise EvidenceError(f"no Seed workbook for Outcomes {missing}")
    treatments = {t.name: t.id for t in definition.treatments}
    designs = _designs(read_rows(seed_folder / CHARACTERISTICS))

    studies: dict[str, _Study] = {}
    set_aside: list[SetAside] = []
    for outcome in definition.outcomes:
        source = OUTCOMES[outcome.id]
        blocks = _blocks(read_rows(seed_folder / source.path))
        for label, study_blocks in _by_study(b for b in blocks if _wanted(b, source)).items():
            loaded = _load_outcome(
                outcome.id, label, study_blocks, source, treatments, _design(designs, label)
            )
            if isinstance(loaded, _Loaded):
                studies.setdefault(label, _Study()).outcomes[outcome.id] = loaded
                continue
            set_aside.append(loaded)
            if loaded.recorded_as is not None:
                without = ReportedWithoutData(loaded.recorded_as, loaded.reason)
                studies.setdefault(label, _Study()).without_data[outcome.id] = without

    return SeedLoad(
        studies=tuple(
            IncludedStudy(
                id=_study_id(label),
                label=label,
                outcomes={o: loaded.arms for o, loaded in study.outcomes.items()},
                reported_without_data=study.without_data,
                design=_design(designs, label),
                sources={o: loaded.source for o, loaded in study.outcomes.items()},
                rob2={o: x.rob2 for o, x in study.outcomes.items() if x.rob2 is not None},
            )
            for label, study in sorted(studies.items())
        ),
        set_aside=tuple(set_aside),
    )


def _design(designs: Mapping[str, StudyDesign], label: str) -> StudyDesign | None:
    return designs.get(DESIGN_LABELS.get(label, label))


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
        by_study.setdefault(block.study_label, []).append(block)
    return by_study


def _whole_population(block: _Block) -> bool:
    return block.head.text("Within-trial subgroup?").lower() in ("", "all")


def _load_outcome(
    outcome_id: str,
    study_label: str,
    blocks: Sequence[_Block],
    source: OutcomeSource,
    treatments: Mapping[str, str],
    design: StudyDesign | None,
) -> _Loaded | SetAside:
    notes: list[str] = []
    whole = [b for b in blocks if _whole_population(b)]
    if whole:
        chosen = _one_per_comparison(whole, notes)
    else:
        chosen = list(blocks)
        subgroups = ", ".join(b.head.text("Within-trial subgroup?") for b in blocks)
        notes.append(f"only subgroups reported ({subgroups}); summed")

    reported: list[ReportedArm] = []
    unreadable = False
    taken: set[tuple[str, int, int]] = set()
    for block in chosen:
        arms = []
        for arm in block.arms:
            read = _arm(arm, source, treatments, notes)
            if isinstance(read, ReportedArm):
                arms.append(read)
            else:
                notes.append(read)
                unreadable = True
        if whole:  # rule 5: an arm shared by two comparisons is the same participants
            arms = [a for a in arms if (_node(a), a.events, a.total) not in taken]
            taken.update((_node(a), a.events, a.total) for a in arms)
        reported.extend(arms)

    data_source = DataSource(
        file=f"seed-sources/{DATASET}/{source.path}",
        rows=tuple(sorted({r for b in chosen for r in b.rows})),
    )

    def set_aside(why: str, recorded_as: NoDataReason | None) -> SetAside:
        outside = [a.label for a in reported if a.treatment is None]
        if outside:
            notes.append(f"not Treatments of the NMA: {', '.join(outside)}")
        reason = f"{why}: {'; '.join(notes)}." if notes else f"{why}."
        return SetAside(outcome_id, study_label, data_source, reason, recorded_as)

    if len({a.treatment for a in reported if a.treatment is not None}) < 2:
        if unreadable:
            return set_aside("Numbers could not be read", "data-not-extractable")
        return set_aside("Fewer than two Treatments of the network", None)
    if design == "crossover":
        notes.append("crossover trial: counts used as the Seed's workbook gives them")
    applied = apply_design_rules(
        _design_rule(design), {outcome_id: ReportedOutcome(arms=tuple(reported))}
    )
    if outcome_id in applied.unusable:
        return set_aside(applied.unusable[outcome_id].rstrip("."), "unusable-design")
    notes.extend(describe(adjustment) for adjustment in applied.adjustments.get(outcome_id, ()))
    return _Loaded(
        arms=_counts(applied.outcomes[outcome_id]),
        source=DataSource(data_source.file, data_source.rows, "; ".join(notes) or None),
        rob2=_rob2(chosen[0].head),
    )


def _counts(arms: ArmData) -> tuple[ArmCount, ...]:
    """The Seed's arms are counts, so the design rules give counts back."""
    counts = tuple(a for a in arms if isinstance(a, ArmCount))
    if len(counts) != len(arms):
        raise AssertionError("the design rules turned the Seed's counts into means")
    return counts


def _node(arm: ReportedArm) -> str:
    return arm.treatment or arm.label


def _design_rule(design: StudyDesign | None) -> ParallelDesign | WithinParticipantDesign:
    """The Seed analysed crossover trials as reported, so they are not `CrossoverDesign`
    here (ADR-0012)."""
    if design == "within-participant":
        return WithinParticipantDesign(icc=WITHIN_PARTICIPANT_ICC)
    return ParallelDesign()


def _one_per_comparison(blocks: Sequence[_Block], notes: list[str]) -> list[_Block]:
    """Rule 6: one block for each set of arms (comparison)."""
    groups: dict[frozenset[str], list[_Block]] = {}
    for block in blocks:
        groups.setdefault(frozenset(a.node_key for a in block.arms), []).append(block)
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
            used = _one_of_several_rows(group)
            chosen.append(used)
            others = ", ".join(str(b.head.number) for b in group if b is not used)
            notes.append(f"row {used.head.number} of {len(group)} used; rows {others} not used")
    return sorted(chosen, key=lambda b: b.head.number)


def _one_of_several_rows(group: Sequence[_Block]) -> _Block:
    """One comparison reported more than once at one timepoint (rule 6). The first row,
    except that of adverse event rows with one label the Seed used the last. Its own
    analysis file has NCT01037881's second "application site reactions" block, and its
    site-reaction estimates for E6005 (Furue 2014) and crisaborole (NCT02118766) are
    reproduced only with the last row."""
    label = group[0].head.text("Adverse event")
    if not label:
        return group[0]
    return [b for b in group if b.head.text("Adverse event") == label][-1]


def _arm(
    arm: _Arm, source: OutcomeSource, treatments: Mapping[str, str], derived: list[str]
) -> ReportedArm | str:
    """The arm, or why its node or numbers could not be read. How a count was derived is
    added to `derived`."""
    try:
        name = node(arm.text("node"), arm.text("potency (CSR141)"))
    except Unusable as problem:
        return f"row {arm.row.number}: {problem}"
    label = f"{name} (row {arm.row.number})"
    try:
        total: Count | None = count(arm.cell("denominator"))
    except Unusable:
        total = None
    try:
        events = count(arm.cell(source.count), None if total is None else total.value)
        if total is None:
            raise Unusable(f"no denominator: {arm.text('denominator')!r}")
    except Unusable as problem:
        return f"{label!r} left out: {problem}"
    if events.value > total.value:
        return f"{label!r} left out: more events than participants"
    if events.note:
        derived.append(f"{name!r} events are {events.note}")
    return ReportedArm(label, treatments.get(name), events.value, total.value)


def _rob2(head: Row) -> RoB2Judgement | None:
    domains: dict[str, RoB2Level] = {}
    for column, domain in ROB2_DOMAINS.items():
        if (level := rob2_level(head.text(column))) is not None:
            domains[domain] = level
    overall = rob2_level(head.text(ROB2_OVERALL))
    if overall is None:
        if not domains:
            return None
        return RoB2Judgement(rob2_overall(domains), domains, overall_derived=True)
    return RoB2Judgement(overall=overall, domains=domains)
