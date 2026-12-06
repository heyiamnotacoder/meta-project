"""The topical Seed's continuous Outcomes: arm means and SDs as its SMD analyses used them.

Lax 2024 (Methods) analysed end-of-treatment scores as standardised mean differences. Its
analysis datasets were not published. These rules reproduce the number of trials it
printed for every Treatment against placebo but two (Summary of findings, "direct
evidence"), and the evidence for each is given with it:

M1. Short-term rows, whole population. Only when a study reports nothing but subgroups
    (by dosing schedule) are they all used, and the design rules combine their arms.
M2. The Seed's preferred instrument (`MeanSource.instruments`), then the first row for
    each set of arms.
M3. A mean, a median or an unlabelled statistic is an end-of-treatment score: without
    medians, two Treatments lose a trial the Seed counted. The SD is the dispersion when
    the workbook calls it an SD or leaves its kind blank, "unclear", "not stated" or
    "unknown": Rafanelli 1993 ("unclear") is one of the 49 trials of the Seed's
    clinician-signs network, which has 43 here with it and 42 without. Otherwise the SD
    is derived from the SE or the 95% CI by the Handbook's formulas
    (`extraction.sd_from`), but with 1.96 for every arm, not the t distribution for small
    ones: with t, patient-reported tacrolimus 0.1% moves 0.08 from the Seed's SMD, with
    1.96 under 0.015. No usable row gives only a 90% CI, so none is read.
M4. A change from baseline is used only when the study gives a baseline mean and SD for
    the same instrument: the Seed counted no trial that reports changes alone. The end
    score is baseline + change (a fall reported as a positive number is subtracted).
    Its SD is solved from the SDs of the change and of the baseline with correlation
    0.5 (the Seed's stated correlation), or is the baseline SD when they admit no
    solution. A percentage change is put on the baseline scale (times the baseline mean
    / 100, its SD likewise) and that SD is the end score's, without the correlation:
    with it, tofacitinib 2% (Bissonnette 2016) moves from 0.02 to 0.41 off the Seed's
    SMD, and ruxolitinib 1.5% from 0.10 to 0.26.
M5. An arm shared by several comparisons, with the same numbers, is taken once.
"""

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from meta_project.extraction import (
    ReportedMeanArm,
    ReportedSpread,
    SdSource,
    describe_derived,
    sd_from,
)
from meta_project.seed._cochrane_lax_2024._blocks import Arm, Block
from meta_project.seed._cochrane_lax_2024._cells import Unusable, measurement, node

BASELINE_CORRELATION = 0.5
"""The Seed's correlation between baseline and end-of-treatment scores (Lax 2024)."""

ScoreKind = Literal["end", "change", "percentage change"]

_FALLS = ("decrease", "reduction", "improvement")
_CHANGES = ("change", "difference", *_FALLS)
_SD_LABELS = ("sd", "", "unclear", "not stated", "unknown")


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
class _Statistic:
    """What a row's statistic reports."""

    kind: ScoreKind
    falls: bool
    """A fall is reported as a positive number ("mean reduction")."""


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
) -> MeansRead | None:
    """None when the study has no short-term rows for this Outcome."""
    reading = _Reading()
    whole = [b for b in blocks if b.whole_population]
    population = whole or list(blocks)
    short = [b for b in population if b.timepoint == "short-term"]
    if not short:
        return None
    if not whole:
        reading.notes.append("only subgroups reported; their arms are combined")
    best = min(_rank(b, instruments) for b in short)
    short = [b for b in short if _rank(b, instruments) == best]
    baselines = _baselines([b for b in population if b.timepoint == "baseline"])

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
    text = _instrument(block).lower()
    for rank, instrument in enumerate(instruments):
        if text.startswith(instrument.lower()):
            return rank
    return len(instruments)


def _instrument(block: Block) -> str:
    return block.head.text("Instrument")


def _statistic(text: str) -> _Statistic | None:
    lowered = text.lower()
    falls = any(word in lowered for word in _FALLS)
    if "percent" in lowered:
        return _Statistic("percentage change", falls)
    if any(word in lowered for word in _CHANGES):
        return _Statistic("change", falls)
    return _Statistic("end", False) if lowered in ("mean", "median", "") else None


def _baselines(blocks: Sequence[Block]) -> dict[tuple[str, str, str], _Baseline]:
    """Each arm's baseline mean and SD, by subgroup, instrument and node (M4)."""
    found: dict[tuple[str, str, str], _Baseline] = {}
    for block in blocks:
        statistic = _statistic(block.head.text("Statistic"))
        if statistic is None or statistic.kind != "end":
            continue
        for arm in block.arms:
            try:
                name = _node(arm)
                mean = measurement(arm.cell("statistic"))
                sd, _ = _sd(arm, block, mean, _optional_total(arm))
            except Unusable:
                continue
            key = (block.subgroup, _instrument(block), name)
            found.setdefault(key, _Baseline(mean, sd, block.rows))
    return found


def _end_scores(
    block: Block, baselines: Mapping[tuple[str, str, str], _Baseline], reading: _Reading
) -> list[_Value] | None:
    text = block.head.text("Statistic")
    statistic = _statistic(text)
    if statistic is None:
        reading.problem(f"row {block.head.number}: statistic {text!r} not usable")
        return None
    values = []
    derived: dict[SdSource, list[str]] = defaultdict(list)
    for arm in block.arms:
        try:
            name = _node(arm)
            baseline = baselines.get((block.subgroup, _instrument(block), name))
            if statistic.kind != "end" and baseline is None:
                reading.problem(
                    f"row {arm.row.number}: a change from baseline, with no baseline to "
                    "turn it into an end-of-treatment score"
                )
                return None
            total = _total(arm)
            mean = measurement(arm.cell("statistic"))
            sd, source = _sd(arm, block, mean, total)
        except Unusable as problem:
            reading.problem(f"row {arm.row.number}: {problem}")
            return None
        value = _Value(name, mean, sd, total)
        if baseline is not None and statistic.kind != "end":
            value = _from_change(statistic, value, baseline)
            reading.baseline_rows.update(baseline.rows)
        if source != "sd":
            derived[source].append(f"{name} (row {arm.row.number})")
        values.append(value)
    reading.notes.extend(describe_derived(source, names) for source, names in derived.items())
    if statistic.kind != "end":
        reading.notes.append(
            f"row {block.head.number}: {text} turned into end-of-treatment scores "
            f"(correlation {BASELINE_CORRELATION})"
        )
    return values


def _from_change(statistic: _Statistic, change: _Value, baseline: _Baseline) -> _Value:
    """M4: the end-of-treatment score from a change and the baseline."""
    scale = baseline.mean / 100 if statistic.kind == "percentage change" else 1.0
    end = baseline.mean + change.mean * scale * (-1 if statistic.falls else 1)
    if statistic.kind == "percentage change":
        return _Value(change.name, end, change.sd * abs(scale), change.total)
    # SD_change² = SD_base² + SD_end² - 2r·SD_base·SD_end, solved for SD_end
    r = BASELINE_CORRELATION
    unexplained = change.sd**2 - (1 - r * r) * baseline.sd**2
    end_sd = r * baseline.sd + math.sqrt(unexplained) if unexplained >= 0 else baseline.sd
    return _Value(change.name, end, end_sd, change.total)


def _node(arm: Arm) -> str:
    return node(arm.text("node"), arm.text("potency (CSR141)"))


def _total(arm: Arm) -> int:
    total = measurement(arm.cell("denominator"))
    if total != int(total) or total < 2:
        raise Unusable(f"not a number of participants: {arm.text('denominator')!r}")
    return int(total)


def _optional_total(arm: Arm) -> int | None:
    """A baseline row often leaves the number of participants out."""
    try:
        return _total(arm)
    except Unusable:
        return None


def _sd(arm: Arm, block: Block, mean: float, total: int | None) -> tuple[float, SdSource]:
    """M3: the SD, or one derived from the SE or the 95% CI, and where it came from. Without
    a number of participants only a given SD can be used."""
    label = block.head.text("Dispersion (1)").lower()
    dispersion = arm.cell("dispersion (1)")
    given = dispersion is not None and dispersion != ""
    sd = measurement(dispersion) if given and label in _SD_LABELS else None
    se = measurement(dispersion) if given and label in ("se", "sem") else None
    interval = block.head.text("Dispersion (lower-upper)").lower()
    ci95 = sd is None and se is None and interval.startswith("ci") and "95" in interval
    spread = ReportedSpread(
        sd=sd,
        se=se,
        ci_lower=measurement(arm.cell("dispersion (lower)")) if ci95 else None,
        ci_upper=measurement(arm.cell("dispersion (upper)")) if ci95 else None,
    )
    source: SdSource = "sd"
    try:
        if total is None:
            if spread.sd is None:
                raise ValueError("no number of participants to derive it from")
            sd = spread.sd
        else:
            sd, source = sd_from(spread, mean, total, t_below=0)
    except ValueError as problem:
        raise Unusable(f"no SD (dispersion {label or 'not given'!r}): {problem}") from None
    if sd <= 0:
        raise Unusable(f"SD not above zero: {sd}")
    return sd, source
