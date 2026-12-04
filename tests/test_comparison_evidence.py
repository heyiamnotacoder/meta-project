"""Which studies each network estimate rests on (`stats.comparison_evidence`, ADR-0012).

Certainty needs each study's share of every comparison's estimate (for within-study bias)
and the studies that compare the two Treatments directly (for small-study effects). The
networks are small enough that the shares can be worked out by hand.
"""

import math

import pytest

from meta_project.stats import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    ComparisonEvidence,
    Effects,
    comparison_evidence,
)


def _study(study_id: str, *arms: tuple[str, int, int]) -> BinaryStudy:
    return BinaryStudy(study_id, tuple(BinaryArm(t, e, n) for t, e, n in arms))


def _evidence(
    *studies: BinaryStudy, effects: Effects = "common"
) -> dict[tuple[str, str], ComparisonEvidence]:
    network = BinaryNetwork(reference="placebo", studies=studies, better="higher")
    found = comparison_evidence(network, effects)
    return {(c.treatment, c.versus): c for c in found}


def test_every_pair_of_pooled_treatments_is_covered_once_against_the_earlier_one() -> None:
    evidence = _evidence(
        _study("S1", ("placebo", 10, 100), ("alfa", 20, 100)),
        _study("S2", ("placebo", 12, 100), ("beta", 30, 100)),
    )

    assert set(evidence) == {("alfa", "placebo"), ("beta", "placebo"), ("beta", "alfa")}
    for found in evidence.values():
        assert sum(found.contributions.values()) == pytest.approx(1.0)


def test_an_indirect_comparison_through_one_common_comparator_rests_equally_on_both_trials() -> (
    None
):
    # beta vs alfa = (beta vs placebo) - (alfa vs placebo): each study's coefficient is ±1.
    evidence = _evidence(
        _study("S1", ("placebo", 10, 100), ("alfa", 20, 100)),
        _study("S2", ("placebo", 12, 300), ("beta", 30, 300)),
    )

    beta_vs_alfa = evidence[("beta", "alfa")]
    assert beta_vs_alfa.contributions == pytest.approx({"S1": 0.5, "S2": 0.5})
    assert beta_vs_alfa.direct == ()


def test_two_direct_trials_share_the_estimate_by_inverse_variance_and_are_listed_as_direct() -> (
    None
):
    evidence = _evidence(
        _study("small", ("alfa", 20, 100), ("placebo", 10, 100)),
        _study("large", ("placebo", 30, 300), ("alfa", 60, 300)),
    )

    small_var = 1 / 20 + 1 / 80 + 1 / 10 + 1 / 90
    large_var = 1 / 60 + 1 / 240 + 1 / 30 + 1 / 270
    small_share = (1 / small_var) / (1 / small_var + 1 / large_var)
    alfa_vs_placebo = evidence[("alfa", "placebo")]
    assert alfa_vs_placebo.contributions["small"] == pytest.approx(small_share)
    # Each study's own log OR of alfa vs placebo, whichever order it lists its arms in.
    direct = {d.study_id: d for d in alfa_vs_placebo.direct}
    assert direct["small"].log_estimate == pytest.approx(math.log((20 * 90) / (80 * 10)))
    assert direct["large"].log_estimate == pytest.approx(math.log((60 * 270) / (240 * 30)))
    assert direct["small"].standard_error == pytest.approx(math.sqrt(small_var))


def test_in_a_closed_loop_the_direct_trial_contributes_most_and_every_trial_some() -> None:
    evidence = _evidence(
        _study("AP", ("placebo", 10, 100), ("alfa", 20, 100)),
        _study("BP", ("placebo", 12, 100), ("beta", 30, 100)),
        _study("AB", ("alfa", 25, 100), ("beta", 28, 100)),
        effects="random",
    )

    shares = evidence[("alfa", "placebo")].contributions
    assert max(shares, key=lambda s: shares[s]) == "AP"
    assert all(share > 0 for share in shares.values())
    assert set(shares) == {"AP", "BP", "AB"}
