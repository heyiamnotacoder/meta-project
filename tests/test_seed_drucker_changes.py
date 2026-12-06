"""The systemic Seed's continuous data: each arm's change from baseline and its SE, worked
out as the Seed's own code does (#10). Small made-up rows, one rule at a time; the whole
workbook is checked against the Seed's code in test_seed_drucker.py."""

import math

import pytest

from meta_project.seed._drucker_2024._changes import BEFORE_AFTER_CORRELATION, changes
from meta_project.seed._workbook import Cell, Row

_STUDY = {"study": "Trial 2020", "include": "A", "outcome": "EASI", "time": "s"}


def _row(number: int, treatment: str, **cells: Cell) -> Row:
    return Row(number, {**_STUDY, "treatment": treatment, **cells})


def test_a_given_change_and_se_are_used_as_they_are() -> None:
    result = changes([_row(2, "PBO", n=100, **{"C.mean": -5.0, "C.se": 1.2})], set())

    assert result[2].mean == -5.0
    assert result[2].standard_error == 1.2
    assert result[2].how is None


def test_the_se_comes_from_the_sd_and_the_change_from_follow_up_minus_baseline() -> None:
    # Text that is a number counts, as R's `as.numeric` reads it.
    row = _row(2, "PBO", n="25", **{"C.sd": 10.0, "B.mean": 30.0, "F.mean": 18.0})

    change = changes([row], set())[2]

    assert (change.mean, change.standard_error) == (-12.0, 2.0)
    assert change.how == "change as follow-up minus baseline"


def test_the_se_of_the_difference_against_the_reference_arm_gives_both_arms_ses() -> None:
    # The variance of the changes: DC.se^2 / (1/n + 1/n_ref) = 50 from the treated arm,
    # which then refines its own: n * (DC.se^2 - 50 / n_ref) = 50. Placebo takes the
    # study's average. Each arm's SE leans on the other's row.
    rows = [
        _row(2, "PBO", n=100, **{"C.mean": -3.0}),
        _row(3, "DRUG", n=100, **{"C.mean": -9.0, "DC.se": 1.0}),
    ]

    result = changes(rows, {("Trial 2020", "PBO")})

    assert result[2].standard_error == pytest.approx(math.sqrt(50 / 100))
    assert result[3].standard_error == pytest.approx(math.sqrt(50 / 100))
    assert result[2].how == "SE from the SE of the difference in change"
    assert (result[2].rows, result[3].rows) == ((3,), (2,))


def test_an_impossible_variance_falls_through_to_baseline_and_follow_up() -> None:
    # Placebo's DC.se is so small that its refined variance is negative: R's square root
    # gives NaN, and the next step fills the SE, from baseline and follow-up SEs.
    rows = [
        _row(2, "PBO", n=100, **{"C.mean": -3.0, "DC.se": 0.01, "B.se": 1.0, "F.se": 2.0}),
        _row(3, "DRUG", n=100, **{"C.mean": -9.0, "DC.se": 1.0}),
    ]

    change = changes(rows, {("Trial 2020", "PBO")})[2]

    r = BEFORE_AFTER_CORRELATION
    assert change.standard_error == pytest.approx(math.sqrt(1 + 4 - 2 * r * 2))
    assert change.rows == ()


def test_rows_without_both_a_change_and_its_se_are_not_used() -> None:
    rows = [_row(2, "PBO", n=100, **{"C.mean": -3.0}), _row(3, "DRUG", n=50, cases=20)]

    assert changes(rows, set()) == {}
