"""The topical Seed's rules for continuous Outcomes, on rows shaped like its workbooks."""

import math

import pytest

from meta_project.seed._cochrane_lax_2024._blocks import blocks
from meta_project.seed._cochrane_lax_2024._means import read_means
from meta_project.seed._workbook import Cell, Row

TREATMENTS = {"placebo/vehicle": "placebo", "crisaborole 2%": "crisaborole-2pct"}
SYMPTOMS = ("POEM", "PP-NRS", "Itch")


def row(number: int, values: tuple[Cell, Cell, Cell, Cell], **cells: Cell) -> Row:
    """A comparison row: crisaborole (40 participants) vs placebo (38). `values` is the
    intervention's statistic and dispersion, then the comparator's."""
    columns: dict[str, Cell] = {
        "Study": "Trial 2020",
        "Within-trial subgroup?": "all",
        "Intervention node": "crisaborole 2%",
        "Comparator node": "placebo/vehicle",
        "Instrument": "POEM: Patient-Oriented Eczema Measure",
        "Timepoint (category)": "short-term",
        "Statistic": "mean",
        "Dispersion (1)": "SD",
        "Intervention denominator": 40,
        "Comparator denominator": 38,
        "Intervention statistic": values[0],
        "Intervention dispersion (1)": values[1],
        "Comparator statistic": values[2],
        "Comparator dispersion (1)": values[3],
    }
    return Row(number, columns | {k.replace("_", " "): v for k, v in cells.items()})


def baseline(number: int, values: tuple[Cell, Cell, Cell, Cell]) -> Row:
    row_ = row(number, values)
    return Row(number, {**row_.cells, "Timepoint (category)": "baseline"})


def arms(*rows: Row) -> dict[str, tuple[float, float, int]]:
    read = read_means(blocks(rows), SYMPTOMS, TREATMENTS)
    assert read is not None
    return {a.treatment or a.label: (a.mean, a.sd, a.total) for a in read.arms}


def test_a_final_value_is_used_with_its_sd_or_an_sd_derived_from_its_se() -> None:
    se = Row(2, {**row(2, (8.0, 0.5, 10.0, 0.6)).cells, "Dispersion (1)": "SE"})
    read = arms(se)
    assert read["crisaborole-2pct"] == pytest.approx((8.0, 0.5 * math.sqrt(40), 40))
    assert read["placebo"] == pytest.approx((10.0, 0.6 * math.sqrt(38), 38))


def test_a_change_from_baseline_becomes_an_end_of_treatment_score() -> None:
    """Lax 2024: change scores were converted to end-of-treatment scores, correlation 0.5."""
    change = row(2, (-4.0, 5.0, -1.0, 5.0), Statistic="mean change")
    read = arms(change, baseline(3, (12.0, 4.0, 11.0, 4.0)))
    # SD_change² = SD_base² + SD_end² - 2·0.5·SD_base·SD_end, solved for SD_end
    sd_end = 0.5 * 4.0 + math.sqrt(5.0**2 - 0.75 * 4.0**2)
    assert read["crisaborole-2pct"] == pytest.approx((8.0, sd_end, 40))
    assert read["placebo"] == pytest.approx((10.0, sd_end, 38))


def test_a_change_with_no_baseline_is_not_used() -> None:
    change = row(2, (-4.0, 5.0, -1.0, 5.0), Statistic="mean change")
    read = read_means(blocks([change]), SYMPTOMS, TREATMENTS)
    assert read is not None
    assert read.arms == ()
    assert read.unreadable
    assert any("baseline" in note for note in read.notes)


def test_a_percentage_change_is_put_on_the_baseline_scale() -> None:
    """Its SD on that scale is the end score's (M4: the Seed's tofacitinib 2% SMD)."""
    change = row(2, ("-50 (%)", 20.0, "-10 (%)", 30.0), Statistic="mean percentage change")
    read = arms(change, baseline(3, (8.0, 3.0, 10.0, 3.0)))
    assert read["crisaborole-2pct"] == pytest.approx((4.0, 1.6, 40))
    assert read["placebo"] == pytest.approx((9.0, 3.0, 38))


def test_a_reported_fall_is_subtracted() -> None:
    fall = row(2, ("50 (%)", 20.0, "10 (%)", 30.0), Statistic="mean percentage reduction")
    read = arms(fall, baseline(3, (8.0, 3.0, 10.0, 3.0)))
    assert read["crisaborole-2pct"][0] == pytest.approx(4.0)
    assert read["placebo"][0] == pytest.approx(9.0)


def test_an_sd_from_a_ci_uses_1_96_even_for_small_arms_and_is_recorded() -> None:
    """The Seed did not switch to the t distribution (M3: its tacrolimus 0.1% SMD)."""
    columns: dict[str, Cell] = {
        "Dispersion (1)": "not reported",
        "Dispersion (lower-upper)": "CI (95%)",
        "Intervention dispersion (lower)": 6.0,
        "Intervention dispersion (upper)": 10.0,
        "Comparator dispersion (lower)": 8.0,
        "Comparator dispersion (upper)": 12.0,
    }
    ci = Row(2, {**row(2, (8.0, None, 10.0, None)).cells, **columns})
    read = read_means(blocks([ci]), SYMPTOMS, TREATMENTS)
    assert read is not None
    assert [a.sd for a in read.arms] == pytest.approx(
        [math.sqrt(40) * 4 / 3.92, math.sqrt(38) * 4 / 3.92]
    )
    assert any("SD derived from the 95% CI" in note for note in read.notes)


def test_the_seeds_preferred_instrument_is_used() -> None:
    itch = row(2, (1.0, 1.0, 2.0, 1.0), Instrument="Itch measured using other instruments")
    poem = row(3, (8.0, 5.0, 10.0, 5.0))
    assert arms(itch, poem)["crisaborole-2pct"] == pytest.approx((8.0, 5.0, 40))
