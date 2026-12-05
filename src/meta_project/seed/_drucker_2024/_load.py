"""Load the Drucker 2024 Seed's workbook (JAMA Dermatol, Supplement 1) as Included Studies
(#10).

The workbook is one row per arm, per scale, per timepoint (docs/seed-dataset-audit.md).
The Seed published the `gemtc` code that turns it into each analysis's data
(`AD-NMA-Nov-2023-statistical-code.docx`, functions `fpd` and `fnma`); these are its rules
for the main analyses, the adult networks up to 16 weeks the article reports:

1. Binary rows are those with both `n` and `cases`; events are `cases` rounded as R's
   `round` does (half to even), since a few arms give a percentage of `n`.
2. Adults: the row's `include` contains "A" (R's `grepl("A", include)`, case and all, so
   "BC" and "Not Found!" are left out), and the study's label doesn't contain
   "Adolescents".
3. Short term: the row's `time`, in lower case, is "s".
4. Whole populations: rows with a `subgroup` are left out.
5. Per arm, the scale with the lowest number in the analysis's `OutcomeCodes` column.
6. Arms keep the Seed's dose-level nodes; each node is a Treatment of the definition.
7. Studies are kept whatever they connect to: the Seed analyses the largest connected
   network, which is placebo's, and the engine pools the reference's (`stats`).

What is not loaded is returned in `SeedLoad.set_aside`, with the reason, for the
Maintainer's check: a study with arms on fewer than two Treatments adds nothing to a
network. The Seed's data may be republished (CC BY 4.0), with attribution.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from meta_project.evidence import (
    ArmCount,
    DataSource,
    EvidenceError,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    RoB1Judgement,
    StudyDesign,
)
from meta_project.seed._drucker_2024._outcomes import ANALYSES, WORKBOOK
from meta_project.seed._drucker_2024._rob import judgements
from meta_project.seed._types import SeedLoad, SetAside
from meta_project.seed._workbook import Row, read_rows

DATASET = "drucker-living-nma"
"""The Seed's folder in `seed-sources/` (ADR-0004)."""

_DESIGNS: Mapping[str, StudyDesign] = {"p": "parallel", "c": "crossover"}
"""STUDIES `pc`. The Seed uses a crossover trial's first period only, as extracted."""


@dataclass(frozen=True)
class _Arm:
    row: Row
    treatment: str
    events: int
    total: int


def load_drucker_2024(seed_folder: Path, definition: LivingMetaAnalysisDefinition) -> SeedLoad:
    """Read the Seed's workbook in `seed_folder` for every Outcome of `definition`, whose
    Treatment ids are the Seed's node codes as `treatment_id` gives them."""
    missing = [o.id for o in definition.outcomes if o.id not in ANALYSES]
    if missing:
        raise EvidenceError(f"no Seed analysis for Outcomes {missing}")
    path = seed_folder / WORKBOOK
    source_file = f"seed-sources/{DATASET}/{WORKBOOK}"
    treatments = {t.id for t in definition.treatments}
    studies = {r.text("study"): r for r in read_rows(path, "STUDIES", header_row=2)}
    priorities = _priorities(read_rows(path, "OutcomeCodes"))
    rows = [r for r in read_rows(path, "OUTCOMES") if _binary(r) and _main_analysis(r)]

    outcomes: defaultdict[str, dict[str, tuple[_Arm, ...]]] = defaultdict(dict)
    set_aside: list[SetAside] = []
    for outcome in definition.outcomes:
        scales = priorities[ANALYSES[outcome.id]]
        by_study: defaultdict[str, list[Row]] = defaultdict(list)
        for row in rows:
            if row.text("outcome") in scales:
                by_study[row.text("study")].append(row)
        for label, study_rows in sorted(by_study.items()):
            arms = tuple(_arm(r, treatments) for r in _preferred(study_rows, scales))
            if len({a.treatment for a in arms}) < 2:
                set_aside.append(
                    SetAside(
                        outcome.id,
                        label,
                        DataSource(source_file, tuple(a.row.number for a in arms)),
                        "Arms on fewer than two Treatments: adds nothing to the network.",
                    )
                )
                continue
            outcomes[label][outcome.id] = arms

    rob = judgements(studies.values(), path)
    return SeedLoad(
        studies=tuple(
            _study(label, by_outcome, studies[label], rob.get(label), source_file)
            for label, by_outcome in sorted(outcomes.items(), key=lambda i: study_id(i[0]))
        ),
        set_aside=tuple(set_aside),
    )


def study_id(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def treatment_id(node: str) -> str:
    """The Treatment id of one of the Seed's node codes: `Dupilumab_600mg_300mg_q2w` is
    `dupilumab-600mg-300mg-q2w`."""
    return re.sub(r"[^a-z0-9]+", "-", node.lower()).strip("-")


def _binary(row: Row) -> bool:
    return row.cells.get("n") is not None and row.cells.get("cases") is not None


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
    """Rule 5: for each arm, its rows on the preferred scale."""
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


def _arm(row: Row, treatments: set[str]) -> _Arm:
    treatment = treatment_id(row.text("treatment"))
    if treatment not in treatments:
        raise EvidenceError(
            f"{WORKBOOK} row {row.number}: node {row.text('treatment')!r} is not a Treatment"
        )
    cases = row.cells["cases"]
    total = row.cells["n"]
    if not isinstance(cases, int | float) or not isinstance(total, int | float):
        raise EvidenceError(f"{WORKBOOK} row {row.number}: n and cases must be numbers")
    return _Arm(row, treatment, round(cases), int(total))


def _study(
    label: str,
    by_outcome: Mapping[str, tuple[_Arm, ...]],
    row: Row,
    rob: RoB1Judgement | None,
    source_file: str,
) -> IncludedStudy:
    return IncludedStudy(
        id=study_id(label),
        label=label,
        outcomes={
            o: tuple(ArmCount(a.treatment, a.events, a.total) for a in arms)
            for o, arms in by_outcome.items()
        },
        pmid=row.text("PMID") or None,
        registry_ids=_registry_ids(row.text("NCT")),
        design=_DESIGNS.get(row.text("pc").lower()),
        sources={
            o: DataSource(source_file, tuple(a.row.number for a in arms), _note(arms))
            for o, arms in by_outcome.items()
        },
        rob1=rob,
    )


def _registry_ids(text: str) -> tuple[str, ...]:
    """The STUDIES `NCT` cell: NCT numbers lost their prefix (and some their leading zero,
    the cell being a number); other registries' ids are as written."""
    if not text:
        return ()
    if text.isdigit():
        return (f"NCT{text.zfill(8)}",)
    return (text,)


def _note(arms: tuple[_Arm, ...]) -> str | None:
    rounded = [
        f"{a.row.cells['cases']:g} -> {a.events}" for a in arms if a.row.cells["cases"] != a.events
    ]
    if not rounded:
        return None
    return f"events rounded as the Seed's code does: {', '.join(rounded)}"
