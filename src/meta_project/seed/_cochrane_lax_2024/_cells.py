"""Reading the Seed's hand-entered number cells, and its node and RoB 2 vocabulary."""

import math
import re
from dataclasses import dataclass

from meta_project.evidence import RoB2Level
from meta_project.seed._workbook import Cell


class Unusable(ValueError):
    """A cell the Seed's analysis could not have used. The message says why."""


@dataclass(frozen=True)
class Count:
    value: int
    note: str | None = None
    """Set when the count was derived, e.g. from a percentage."""


_COUNT_AND_PERCENT = re.compile(r"(\d+)\s*\(\s*[\d.]+\s*%\s*\)")
_PERCENT_ONLY = re.compile(r"([\d.]+)\s*(?:\(\s*%\s*\)|%)")
_MEASUREMENT = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:\(\s*%\s*\)|%)?")


def count(cell: Cell, denominator: int | None = None) -> Count:
    """A whole count, read the way the Seed read it.

    - A number is used as it is, if it is whole.
    - "73 (69%)" is 73.
    - "51.3 (%)" or "51.3%" is a percentage of the arm's denominator, rounded half up,
      as the Seed's own analysis files show (Sears 1997: "4 (%)" of 73 is 3).
    """
    if isinstance(cell, int | float) and not isinstance(cell, bool):
        if math.isnan(cell) or cell != int(cell) or cell < 0:
            raise Unusable(f"not a whole count: {cell!r}")
        return Count(int(cell))
    text = " ".join(str(cell or "").split())
    if not text:
        raise Unusable("empty")
    if match := _COUNT_AND_PERCENT.fullmatch(text):
        return Count(int(match.group(1)))
    if match := _PERCENT_ONLY.fullmatch(text):
        if denominator is None:
            raise Unusable(f"a percentage without a denominator: {text!r}")
        percent = float(match.group(1))
        value = round_half_up(percent / 100 * denominator)
        return Count(value, f"{percent:g}% of {denominator}")
    try:
        return count(float(text))
    except ValueError:
        raise Unusable(f"not a count: {text!r}") from None


def measurement(cell: Cell) -> float:
    """A mean, SD or bound of a continuous score: a finite number, or text such as "-27.7"
    or "-27.7 (%)" (a percentage change, whose unit the row's statistic names)."""
    if isinstance(cell, int | float) and not isinstance(cell, bool):
        if math.isfinite(cell):
            return float(cell)
    elif cell is not None and (match := _MEASUREMENT.fullmatch(str(cell).strip())):
        return float(match.group(1))
    raise Unusable(f"not a number: {cell!r}")


def round_half_up(value: float) -> int:
    """Stata's round(), not Python's round-half-to-even."""
    return math.floor(value + 0.5)


_SEE_POTENCY = "TCS (see potency)"


def node(name: str, potency: str) -> str:
    """The Seed's node for an arm: topical steroids are coded "TCS (see potency)" and take
    their node from the CSR141 potency column ("TCS potent", "pimecrolimus 1% with TCS
    potent")."""
    if _SEE_POTENCY not in name:
        return name
    if not potency:
        raise Unusable(f"{name!r} has no potency")
    return name.replace(_SEE_POTENCY, f"TCS {potency.strip()}")


_ROB2_LEVELS: dict[str, RoB2Level] = {
    "low risk": "low",
    "some concerns": "some-concerns",
    "high risk": "high",
}

ROB2_DOMAINS = {
    "ROB2: randomisation": "randomisation",
    "ROB2: period/carryover": "period_and_carryover",
    "ROB2: deviations from intended interventions": "deviations_from_intended_interventions",
    "ROB2: missing outcome data": "missing_outcome_data",
    "ROB2: outcome measurement": "measurement_of_the_outcome",
    "ROB2: selection of result": "selection_of_the_reported_result",
}
ROB2_OVERALL = "ROB2: overall"


def rob2_level(text: str) -> RoB2Level | None:
    return _ROB2_LEVELS.get(text.strip().lower()) if text else None


def rob2_overall(domains: dict[str, RoB2Level]) -> RoB2Level:
    """The Seed's rule for an overall judgement (Lax 2024, Methods): high if any domain is
    high or at least two have some concerns; some concerns if one has; otherwise low."""
    levels = list(domains.values())
    if "high" in levels or levels.count("some-concerns") >= 2:
        return "high"
    return "some-concerns" if "some-concerns" in levels else "low"
