"""The topical Seed's continuous Outcomes: arm means and SDs as its SMD analyses used them.

Lax 2024 (Methods) analysed end-of-treatment scores as standardised mean differences. Its
analysis datasets were not published; these rules reproduce the number of trials and of
participants it printed for nearly every Treatment (Summary of findings, "direct
evidence"):

M1. Short-term rows, whole population. Only when a study reports nothing but subgroups
    (by dosing schedule) are they all used, and the design rules combine their arms.
M2. The Seed's preferred instrument (`MeanSource.instruments`), then the first row for
    each set of arms.
M3. A mean, a median or an unlabelled statistic is an end-of-treatment score. Its SD is
    the SD (or an unlabelled dispersion), SE times √n, or derived from a 90% or 95% CI.
M4. A change from baseline is used only when the study gives a baseline mean and SD for
    the same instrument: the end score is baseline + change, and its SD is solved from
    the SDs of the change and of the baseline with correlation 0.5 (the Seed's stated
    correlation), or is the baseline SD when they admit no solution. A percentage change
    is first put on the baseline scale (times the baseline mean / 100, its SD likewise), and
    that SD is the end score's.
M5. An arm shared by several comparisons, with the same numbers, is taken once.
"""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from meta_project.extraction import ReportedMeanArm
from meta_project.seed._cochrane_lax_2024._blocks import Arm, Block
from meta_project.seed._cochrane_lax_2024._cells import Unusable, node
from meta_project.seed._workbook import Cell

BASELINE_CORRELATION = 0.5
"""The Seed's correlation between baseline and end-of-treatment scores (Lax 2024)."""

Kind = Literal["final", "change", "decrease", "percent"]

_KINDS: tuple[tuple[str, Kind], ...] = (
    ("percent", "percent"),
    ("decrease", "decrease"),
    ("reduction", "decrease"),
    ("change", "change"),
    ("difference", "change"),
)
_SD_LABELS = ("sd", "", "unclear", "not stated", "unknown")
_NUMBER = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:\(\s*%\s*\)|%)?")


@dataclass(frozen=True)
class MeansRead:
    """One study's arms for one continuous Outcome, with the rows they came from."""

    chosen: tuple[Block, ...]
    baseline_rows: tuple[int, ...]
    """The baseline rows used to turn changes into end-of-treatment scores."""
    arms: tuple[ReportedMeanArm, ...]
    notes: tuple[str, ...]
    unreadable: bool
    """Some arm's numbers could not be used."""


@dataclass(frozen=True)
class _Value:
    name: str
    mean: float
    sd: float
    total: int


@dataclass(frozen=True)
class _Baseline:
    mean: float
    sd: float
    rows: tuple[int, ...]


@dataclass
class _Reading:
    notes: list[str] = field(default_factory=list)
    unreadable: bool = False
    baseline_rows: set[int] = field(default_factory=set)

    def problem(self, text: str) -> None:
        self.notes.append(text)
        self.unreadable = True


def read_means(
    blocks: Sequence[Block], instruments: tuple[str, ...], treatments: Mapping[str, str]
) -> MeansRead:
    reading = _Reading()
    whole = [b for b in blocks if b.whole_population]
    if not whole:
        reading.notes.append("only subgroups reported; their arms are combined")
    population = whole or list(blocks)
    short = [b for b in population if b.timepoint == "short-term"]
    if not short:
        return MeansRead((), (), (), ("no short-term data",), False)
    best = min(_rank(b, instruments) for b in short)
    short = [b for b in short if _rank(b, instruments) == best]
    baselines = _baselines(
        [b for b in population if b.timepoint == "baseline" and _rank(b, instruments) == best]
    )

    chosen: dict[tuple[str, frozenset[str]], tuple[Block, list[_Value]]] = {}
    for block in short:
        values = _end_scores(block, baselines, reading)
        if values is None:
            continue
        key = (block.subgroup, frozenset(v.name for v in values))
        if key in chosen:
            reading.notes.append(f"row {block.head.number} not used: the same arms again")
            continue
        chosen[key] = (block, values)

    taken: set[tuple[str, float, float, int]] = set()
    arms: list[ReportedMeanArm] = []
    for block, values in chosen.values():
        for value, arm in zip(values, block.arms, strict=True):
            same = (value.name, value.mean, value.sd, value.total)
            if same in taken:  # M5
                continue
            taken.add(same)
            arms.append(
                ReportedMeanArm(
                    f"{value.name} (row {arm.row.number})",
                    treatments.get(value.name),
                    value.mean,
                    value.sd,
                    value.total,
                )
            )
    return MeansRead(
        tuple(sorted((b for b, _ in chosen.values()), key=lambda b: b.head.number)),
        tuple(sorted(reading.baseline_rows)),
        tuple(arms),
        tuple(reading.notes),
        reading.unreadable,
    )


def _rank(block: Block, instruments: tuple[str, ...]) -> int:
    text = block.head.text("Instrument").lower()
    for rank, instrument in enumerate(instruments):
        if text.startswith(instrument.lower()):
            return rank
    return len(instruments)


def _kind(statistic: str) -> Kind | None:
    text = statistic.lower()
    for word, kind in _KINDS:
        if word in text:
            return kind
    return "final" if text in ("mean", "median", "") else None


def _baselines(blocks: Sequence[Block]) -> dict[tuple[str, str], _Baseline]:
    """Each arm's baseline mean and SD, by subgroup and node (M4)."""
    found: dict[tuple[str, str], _Baseline] = {}
    for block in blocks:
        if _kind(block.head.text("Statistic")) != "final":
            continue
        for arm in block.arms:
            try:
                name = _node(arm)
                mean = _number(arm.cell("statistic"))
                sd = _sd(arm, block, _optional_total(arm))
            except Unusable:
                continue
            found.setdefault((block.subgroup, name), _Baseline(mean, sd, block.rows))
    return found


def _end_scores(
    block: Block, baselines: Mapping[tuple[str, str], _Baseline], reading: _Reading
) -> list[_Value] | None:
    statistic = block.head.text("Statistic")
    kind = _kind(statistic)
    if kind is None:
        reading.problem(f"row {block.head.number}: statistic {statistic!r} not usable")
        return None
    values = []
    for arm in block.arms:
        try:
            name = _node(arm)
            total = _total(arm)
            value = _Value(name, _number(arm.cell("statistic")), _sd(arm, block, total), total)
        except Unusable as problem:
            reading.problem(f"row {arm.row.number}: {problem}")
            return None
        if kind != "final":
            baseline = baselines.get((block.subgroup, name))
            if baseline is None:
                reading.notes.append(
                    f"row {arm.row.number}: a change from baseline, with no baseline to "
                    "turn it into an end-of-treatment score"
                )
                return None
            value = _from_change(kind, value, baseline.mean, baseline.sd)
            reading.baseline_rows.update(baseline.rows)
        values.append(value)
    if kind != "final":
        reading.notes.append(
            f"row {block.head.number}: {statistic} turned into end-of-treatment scores "
            f"(correlation {BASELINE_CORRELATION})"
        )
    return values


def _from_change(kind: Kind, change: _Value, mean: float, sd: float) -> _Value:
    """M4: the end-of-treatment score from a change and the baseline."""
    if kind == "percent":
        return _Value(
            change.name, mean * (1 + change.mean / 100), mean * change.sd / 100, change.total
        )
    end = mean - change.mean if kind == "decrease" else mean + change.mean
    r = BASELINE_CORRELATION
    unexplained = change.sd**2 - (1 - r * r) * sd**2
    end_sd = r * sd + math.sqrt(unexplained) if unexplained >= 0 else sd
    return _Value(change.name, end, end_sd, change.total)


def _node(arm: Arm) -> str:
    return node(arm.text("node"), arm.text("potency (CSR141)"))


def _number(cell: Cell) -> float:
    if isinstance(cell, int | float) and not isinstance(cell, bool):
        if math.isfinite(cell):
            return float(cell)
    elif cell is not None and (match := _NUMBER.fullmatch(str(cell).strip())):
        return float(match.group(1))
    raise Unusable(f"not a number: {cell!r}")


def _total(arm: Arm) -> int:
    total = _number(arm.cell("denominator"))
    if total != int(total) or total < 2:
        raise Unusable(f"not a number of participants: {arm.text('denominator')!r}")
    return int(total)


def _optional_total(arm: Arm) -> int | None:
    try:
        return _total(arm)
    except Unusable:
        return None


def _sd(arm: Arm, block: Block, total: int | None) -> float:
    """M3: the SD, from the SD, the SE or a confidence interval."""
    label = block.head.text("Dispersion (1)").lower()
    dispersion = arm.cell("dispersion (1)")
    if dispersion is not None and label in _SD_LABELS:
        sd = _number(dispersion)
    elif dispersion is not None and label in ("se", "sem") and total is not None:
        sd = _number(dispersion) * math.sqrt(total)
    else:
        interval = block.head.text("Dispersion (lower-upper)").lower()
        if not interval.startswith("ci") or total is None:
            raise Unusable(f"no SD: dispersion {label or 'not given'!r}")
        z = 1.645 if "90" in interval else 1.96
        lower, upper = (
            _number(arm.cell("dispersion (lower)")),
            _number(arm.cell("dispersion (upper)")),
        )
        sd = (upper - lower) / (2 * z) * math.sqrt(total)
    if sd <= 0:
        raise Unusable(f"SD not above zero: {sd}")
    return sd
