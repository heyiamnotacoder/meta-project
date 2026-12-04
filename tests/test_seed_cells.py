"""How the topical Seed's hand-entered cells are read: the rules its own analysis files show."""

import pytest

from meta_project.seed._cochrane_lax_2024._cells import Count, Unusable, count, node, rob2_overall


@pytest.mark.parametrize(
    ("cell", "denominator", "expected"),
    [
        (12, None, Count(12)),
        ("73 (69%)", None, Count(73)),
        ("4 (%)", 73, Count(3, "4% of 73")),  # Sears 1997: the Seed's pairs file has 3
        ("51.3%", 228, Count(117, "51.3% of 228")),  # 116.96 rounds half up
    ],
)
def test_counts_are_read_as_the_seed_read_them(
    cell: str | int, denominator: int | None, expected: Count
) -> None:
    assert count(cell, denominator) == expected


@pytest.mark.parametrize("cell", ["", "not stated", 2.5, "53 (%)"])
def test_cells_that_are_not_counts_are_unusable(cell: str | float) -> None:
    with pytest.raises(Unusable):
        count(cell)


def test_steroid_nodes_take_their_potency() -> None:
    assert node("TCS (see potency)", "potent") == "TCS potent"
    assert node("pimecrolimus 1% with TCS (see potency)", "potent") == (
        "pimecrolimus 1% with TCS potent"
    )


def test_overall_risk_of_bias_follows_the_seeds_rule() -> None:
    assert rob2_overall({"a": "low", "b": "low"}) == "low"
    assert rob2_overall({"a": "low", "b": "some-concerns"}) == "some-concerns"
    assert rob2_overall({"a": "some-concerns", "b": "some-concerns"}) == "high"
    assert rob2_overall({"a": "high", "b": "low"}) == "high"
