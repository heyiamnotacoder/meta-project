"""Read a Seed workbook as rows of named cells, keeping each row's spreadsheet number."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

Cell = str | int | float | None


@dataclass(frozen=True)
class Row:
    number: int
    """The row's number as the spreadsheet shows it (the header is row 1)."""
    cells: Mapping[str, Cell]

    def text(self, column: str) -> str:
        """The cell as stripped text, "" when empty."""
        value = self.cells.get(column)
        return "" if value is None else " ".join(str(value).split())


def read_rows(path: Path) -> Iterator[Row]:
    """Every row below the header of the first sheet."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows)]
        for number, values in enumerate(rows, start=2):
            cells = {
                name: _cell(value) for name, value in zip(header, values, strict=False) if name
            }
            yield Row(number, cells)
    finally:
        workbook.close()


def _cell(value: object) -> Cell:
    if value is None or isinstance(value, str | int | float):
        return value
    return str(value)
