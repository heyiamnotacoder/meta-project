"""The systemic Seed's continuous data: each arm's change from baseline and its standard
error, worked out as the Seed's published code does (#10).

The Seed analysed changes from baseline, arm by arm (`gemtc`'s `data.ab`, mean and standard
error). The OUTCOMES sheet gives them in several forms, so its code first works out a
change and its SE for every row without `cases`, in this order, each step only where the
earlier ones left a gap:

C1. Per study, Outcome and timepoint, the reference arm's size (ARMS `ref`), and from
    each arm's SE of its difference in change against the reference arm (`DC.se`, or a
    CI) the variance of the changes: averaged over the study's arms, then, for an arm
    with its own `DC.se`, refined to its own. The same for percentage changes (`DP`).
C2. Each SE from the SD (SD / sqrt(n)) or from a CI (its width / 2z); each SD from the SE.
C3. The change's SE, in order: its own, from the variance of C1, from the percentage
    change's SE (times the baseline mean / 100), or from the baseline and follow-up SEs
    with a correlation of 0.35 ("seen in data", the Seed's code says).
C4. The change: its own, from the percentage change (times the baseline mean / 100), or
    follow-up minus baseline.

Rows without both a change and its SE are not used. An SE from C1 leans on other rows
(the study's other arms and its reference arms): `Change.rows` names them, for the study
file's sources. A missing number in any step leaves
the result missing, as R's NA does, and so does an impossible one (the square root of a
negative variance), as R's NaN does. A number written as text is read as R's
`as.numeric` reads it.
"""

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from statistics import NormalDist

from meta_project.seed._workbook import Row

BEFORE_AFTER_CORRELATION = 0.35
"""The Seed's correlation between baseline and follow-up scores, for a change's SE."""


@dataclass(frozen=True)
class Change:
    """One row's change from baseline, as the Seed's code works it out."""

    mean: float
    standard_error: float
    how: str | None
    """How the change or its SE was worked out, when the row does not give both."""
    rows: tuple[int, ...] = ()
    """The other rows the SE was worked out from (C1), in order."""


@dataclass(frozen=True)
class _Derived:
    """A number worked out from several rows, and the rows it came from."""

    value: float | None
    rows: frozenset[int] = frozenset()


def changes(rows: Iterable[Row], reference_arms: set[tuple[str, str]]) -> dict[int, Change]:
    """Each continuous row's change and its SE, by row number. `reference_arms` holds
    the (study, node) of every reference arm (ARMS `ref` = 1)."""
    rows = [r for r in rows if r.text("study") and is_continuous(r)]
    reference_size = _reference_sizes(rows, reference_arms)
    dc_variance = _difference_variances(rows, reference_size, "DC")
    dp_variance = _difference_variances(rows, reference_size, "DP")
    result: dict[int, Change] = {}
    for row in rows:
        change = _change(row, dc_variance[row.number], dp_variance[row.number])
        if change is not None:
            result[row.number] = change
    return result


def is_continuous(row: Row) -> bool:
    """A row without `cases`, as R reads it, is continuous."""
    return number(row, "cases") is None


def _reference_sizes(rows: list[Row], reference_arms: set[tuple[str, str]]) -> dict[int, _Derived]:
    """C1: the mean size of the reference arms per study, `include`, Outcome and time."""
    groups: defaultdict[tuple[str, ...], list[Row]] = defaultdict(list)
    for row in rows:
        groups[_key(row, "study", "include", "outcome", "time")].append(row)
    result: dict[int, _Derived] = {}
    for group in groups.values():
        sizes = {
            r.number: n
            for r in group
            if (r.text("study"), r.text("treatment")) in reference_arms
            and (n := number(r, "n")) is not None
        }
        size = (
            _Derived(sum(sizes.values()) / len(sizes), frozenset(sizes))
            if sizes
            else _Derived(None)
        )
        result.update(dict.fromkeys((r.number for r in group), size))
    return result


def _difference_variances(
    rows: list[Row], reference_size: Mapping[int, _Derived], prefix: str
) -> dict[int, _Derived]:
    """C1: the variance of the changes from the SE of differences against the reference
    arm, averaged per study, Outcome and time, then refined for arms with their own."""
    inputs = {
        r.number: (number(r, "n"), reference_size[r.number].value, _difference_se(r, prefix))
        for r in rows
    }
    own: dict[int, float] = {}
    for row in rows:
        n, rn, s = inputs[row.number]
        if n is not None and rn is not None and s is not None:
            own[row.number] = s**2 / (1 / n + 1 / rn)
    groups: defaultdict[tuple[str, ...], list[Row]] = defaultdict(list)
    for row in rows:
        groups[_key(row, "study", "outcome", "time")].append(row)
    result: dict[int, _Derived] = {}
    for group in groups.values():
        known = [r.number for r in group if r.number in own]
        average = sum(own[k] for k in known) / len(known) if known else None
        averaged_from = frozenset(known).union(*(reference_size[k].rows for k in known))
        for row in group:
            n, rn, s = inputs[row.number]
            if s is None:
                result[row.number] = _Derived(average, averaged_from)
            elif n is None or rn is None or average is None:
                result[row.number] = _Derived(None)
            else:
                result[row.number] = _Derived(
                    n * (s**2 - average / rn), averaged_from | reference_size[row.number].rows
                )
    return result


def _difference_se(row: Row, prefix: str) -> float | None:
    """C1: the SE of an arm's difference against the reference arm, or from its CI."""
    return _first(number(row, f"{prefix}.se"), lambda: _from_ci(row, prefix))


def _change(row: Row, dc_variance: _Derived, dp_variance: _Derived) -> Change | None:
    n = number(row, "n")
    baseline_mean = number(row, "B.mean")
    baseline_se = _own_se(row, "B", n)
    follow_up_se = _own_se(row, "F", n)
    own_percent_se = _own_se(row, "P", n)
    percent_se = (
        _Derived(own_percent_se)
        if own_percent_se is not None
        else _Derived(_sqrt(_ratio(dp_variance.value, n)), dp_variance.rows)
    )

    se, se_how = _first_of(
        (None, lambda: _Derived(_own_se(row, "C", n))),
        (
            "SE from the SE of the difference in change",
            lambda: _Derived(_sqrt(_ratio(dc_variance.value, n)), dc_variance.rows),
        ),
        (
            "SE from the percentage change",
            lambda: _Derived(_percent_of(baseline_mean, percent_se.value), percent_se.rows),
        ),
        (
            f"SE from baseline and follow-up, correlation {BEFORE_AFTER_CORRELATION}",
            lambda: _Derived(_change_se(baseline_se, follow_up_se)),
        ),
    )
    mean, mean_how = _first_of(
        (None, lambda: _Derived(number(row, "C.mean"))),
        (
            "change from the percentage change",
            lambda: _Derived(_percent_of(baseline_mean, number(row, "P.mean"))),
        ),
        (
            "change as follow-up minus baseline",
            lambda: _Derived(_difference(number(row, "F.mean"), baseline_mean)),
        ),
    )
    if mean.value is None or se.value is None:
        return None
    return Change(
        mean.value,
        se.value,
        "; ".join(h for h in (se_how, mean_how) if h) or None,
        tuple(sorted(se.rows - {row.number})),
    )


def _own_se(row: Row, prefix: str, n: float | None) -> float | None:
    """C2: a row's SE for `prefix` from its own SE, SD or CI."""
    return _first(
        number(row, f"{prefix}.se"),
        lambda: (
            None if (sd := number(row, f"{prefix}.sd")) is None or n is None else sd / math.sqrt(n)
        ),
        lambda: _from_ci(row, prefix),
    )


def _from_ci(row: Row, prefix: str) -> float | None:
    """An SE from the row's CI for `prefix`: its width / 2z."""
    lower, upper, level = (number(row, f"{prefix}.{c}") for c in ("lo", "up", "ci"))
    if lower is None or upper is None or level is None or not 0 < level < 1:
        return None
    return abs(upper - lower) / (2 * NormalDist().inv_cdf((1 + level) / 2))


def _change_se(baseline: float | None, follow_up: float | None) -> float | None:
    if baseline is None or follow_up is None:
        return None
    r = BEFORE_AFTER_CORRELATION
    return _sqrt(baseline**2 + follow_up**2 - 2 * r * baseline * follow_up)


def _first(*steps: Callable[[], float | None] | float | None) -> float | None:
    for step in steps:
        value = step() if callable(step) else step
        if value is not None:
            return value
    return None


def _first_of(
    *steps: tuple[str | None, Callable[[], _Derived]],
) -> tuple[_Derived, str | None]:
    """The first step's value that is not missing, with that step's note."""
    for note, step in steps:
        derived = step()
        if derived.value is not None:
            return derived, note
    return _Derived(None), None


def _ratio(variance: float | None, n: float | None) -> float | None:
    return None if variance is None or n is None else variance / n


def _sqrt(value: float | None) -> float | None:
    return None if value is None or value < 0 else math.sqrt(value)


def _percent_of(baseline_mean: float | None, percent: float | None) -> float | None:
    return None if baseline_mean is None or percent is None else baseline_mean * percent / 100


def _difference(follow_up: float | None, baseline: float | None) -> float | None:
    return None if follow_up is None or baseline is None else follow_up - baseline


def _key(row: Row, *columns: str) -> tuple[str, ...]:
    return tuple(row.text(c) for c in columns)


def number(row: Row, column: str) -> float | None:
    """The cell as R's `as.numeric` reads it: text that is a number counts."""
    value = row.cells.get(column)
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return None if math.isnan(value) else float(value)
    try:
        number = float(value)
    except ValueError:
        return None
    return None if math.isnan(number) else number
