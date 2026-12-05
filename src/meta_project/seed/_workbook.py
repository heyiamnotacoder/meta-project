"""Read a Seed workbook as rows of named cells, keeping each row's spreadsheet number."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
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


def read_rows(path: Path, sheet: str | None = None, header_row: int = 1) -> Iterator[Row]:
    """Every row below the header of `sheet` (the first sheet by default). Rows above the
    header, such as a citation line, are skipped."""
    with _values(path, sheet, header_row) as rows:
        header = [str(c).strip() if c is not None else "" for c in next(rows)]
        for number, values in enumerate(rows, start=header_row + 1):
            cells = {
                name: _cell(value) for name, value in zip(header, values, strict=False) if name
            }
            yield Row(number, cells)


def read_values(path: Path, sheet: str, first_row: int) -> Iterator[tuple[int, tuple[Cell, ...]]]:
    """Every row of `sheet` from `first_row` on, by position, with its spreadsheet number:
    for sheets whose header repeats column names."""
    with _values(path, sheet, first_row) as rows:
        for number, values in enumerate(rows, start=first_row):
            yield number, tuple(_cell(v) for v in values)


@contextmanager
def _values(
    path: Path, sheet: str | None, first_row: int
) -> Iterator[Iterator[tuple[object, ...]]]:
    """The sheet's rows from `first_row` on, as values, while the workbook is open."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook.worksheets[0] if sheet is None else workbook[sheet]
        yield worksheet.iter_rows(min_row=first_row, values_only=True)
    finally:
        workbook.close()


def _cell(value: object) -> Cell:
    if value is None or isinstance(value, str | int | float):
        return value
    return str(value)
