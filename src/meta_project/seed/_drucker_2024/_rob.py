"""The Seed's Cochrane RoB 1 judgements, one per study.

The judgements are the STUDIES sheet's `rob1`-`rob7`, which the Seed's own code reads
(its low-risk sensitivity analysis counts the "Low" ones). The reasons are in the ROB
sheet: one block per study, a label then a judgement and a support column per domain,
the support sometimes running on into the block's second row.
"""

from collections.abc import Iterable, Mapping
from pathlib import Path

from meta_project.evidence import ROB1_DOMAINS, ROB1_LEVELS, RoB1Judgement, RoB1Level
from meta_project.seed._workbook import Row, read_values

ROB_SHEET_LABELS: Mapping[str, tuple[str, ...]] = {
    "Berth-Jones UK 2002": ("Berth Jones UK 2002",),
    "Goujon France 2018": ("Goujon France 2017",),
    "Gooderham Canada 2019": ("Gooderham Canada 2019; NCT02780167; Abrocitinib (PF-04965842)",),
    "Simpson 2020 BREEZE-AD 1": ("Simpson 2020 BREEZE-AD1",),
    "Simpson 2020 BREEZE-AD 2": ("Simpson 2020 BREEZE-AD2",),
    "NCT04345367 (JADE DARE)": ("Reich 2022 NCT04345367 (JADE DARE)",),
    "NCT03568162": ("NCT03568162 - 1", "NCT03568162 - 2"),
    "Merola USA 2022 (DUPISTAD; NCT04033367)": ("Merola USA 2023 (DUPISTAD; NCT04033367)",),
    "NCT04178967 (ADvocate2)": ("Silverberg 2023 NCT04178967 (ADvocate2)",),
    "NCT04146363 (Advocate1)": ("Silverberg 2023 NCT04146363 (ADvocate1)",),
}
"""ROB sheet labels that differ from the STUDIES sheet's, and the studies they are.
NCT03568162 is one block for the trial's two cohorts."""


def judgements(studies: Iterable[Row], rob_sheet: Path) -> dict[str, RoB1Judgement]:
    """Each study's RoB 1 judgement, by its STUDIES label (whitespace tidied)."""
    support = _support(rob_sheet)
    result: dict[str, RoB1Judgement] = {}
    for row in studies:
        label = row.text("study")
        domains: dict[str, RoB1Level] = {}
        for number, domain in enumerate(ROB1_DOMAINS, start=1):
            level = row.text(f"rob{number}").lower()
            if level in ROB1_LEVELS:
                domains[domain] = level
        if domains:
            reasons = support.get(label, {})
            result[label] = RoB1Judgement(
                domains=domains, support={d: r for d, r in reasons.items() if d in domains}
            )
    return result


def _support(rob_sheet: Path) -> dict[str, dict[str, str]]:
    """The ROB sheet's support text per domain, by STUDIES label. Its header (rows 2-3)
    repeats "Judgment" and "Support" for each domain, so cells are read by position."""
    blocks: dict[str, dict[str, list[str]]] = {}
    for _, values in read_values(rob_sheet, "ROB", first_row=4):
        label = " ".join(str(values[0]).split()) if values and values[0] else ""
        if not label or label == "]":
            continue
        block = blocks.setdefault(label, {})
        for index, domain in enumerate(ROB1_DOMAINS):
            column = 2 + 2 * index
            text = values[column] if column < len(values) else None
            if text is not None and str(text).strip():
                block.setdefault(domain, []).append(" ".join(str(text).split()))
    support: dict[str, dict[str, str]] = {}
    for label, block in blocks.items():
        for study in ROB_SHEET_LABELS.get(label, (label,)):
            support[study] = {d: " ".join(parts) for d, parts in block.items()}
    return support
