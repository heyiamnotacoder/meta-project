"""The workbooks' layout: one head row per comparison, with both arms side by side, or
one head row and one row per further arm for a multi-arm table."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from meta_project.seed._workbook import Cell, Row

Side = Literal["Intervention", "Comparator"]


@dataclass(frozen=True)
class Arm:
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
class Block:
    """One head row and the arms under it: one comparison, or one multi-arm table."""

    study_label: str
    head: Row
    arms: list[Arm] = field(default_factory=list)

    @property
    def rows(self) -> tuple[int, ...]:
        return tuple(sorted({self.head.number, *(a.row.number for a in self.arms)}))

    @property
    def subgroup(self) -> str:
        return self.head.text("Within-trial subgroup?")

    @property
    def whole_population(self) -> bool:
        return self.subgroup.lower() in ("", "all")

    @property
    def timepoint(self) -> str:
        """ "short-term", "long-term" or "baseline"."""
        return self.head.text("Timepoint (category)").lower()


def study_label(text: str) -> str:
    return " ".join(text.replace(",", " ").split())


def blocks(rows: Iterable[Row]) -> list[Block]:
    found: list[Block] = []
    for row in rows:
        if study := study_label(row.text("Study")):
            block = Block(study, row, [Arm(row, "Intervention")])
            if row.text("Comparator node"):
                block.arms.append(Arm(row, "Comparator"))
            found.append(block)
        elif found and row.text("Intervention node"):
            found[-1].arms.append(Arm(row, "Intervention"))
    return found


def by_study(found: Iterable[Block]) -> dict[str, list[Block]]:
    grouped: dict[str, list[Block]] = {}
    for block in found:
        grouped.setdefault(block.study_label, []).append(block)
    return grouped
