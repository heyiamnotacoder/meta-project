"""Certainty of each comparison by fixed CINeMA rules (#19, ADR-0012).

One hand-built case per domain: each test describes a two-Treatment fit and the evidence
behind its one comparison, so every rule is checked on exactly the numbers it reads. The
range of equivalence is an odds ratio from 0.8 to 1.25, so on the log scale it is
±log(1.25) ≈ ±0.223.
"""

from collections.abc import Mapping

import pytest

from meta_project.certainty import ComparisonCertainty, Concern, rate_certainty
from meta_project.evidence import RoB2Level
from meta_project.stats import (
    Comparison,
    ComparisonEvidence,
    FrequentistDiagnostics,
    GlobalInconsistencyTest,
    LogInterval,
    NetworkFit,
    NodeSplit,
    Ranking,
    RankScore,
    RelativeEffect,
    StudyEstimate,
)

DRUG, PLACEBO = "drug", "placebo"
CLEAR_BENEFIT = (0.6, 0.4, 0.8)
"""log OR and 95% interval: precise, entirely above the null and the range."""
Z = 1.959964


def _rate(
    interval: tuple[float, float, float] = CLEAR_BENEFIT,
    *,
    contributions: Mapping[str, float] | None = None,
    rob: Mapping[str, RoB2Level] | None = None,
    direct: tuple[StudyEstimate, ...] = (),
    tau2: float = 0.0,
    node_split: tuple[LogInterval, LogInterval, float] | None = None,
    global_p: float | None = 0.5,
) -> ComparisonCertainty:
    """Rate drug vs placebo; by default every domain has no concerns."""
    est, lower, upper = interval
    contributions = contributions or {"S1": 1.0}
    fit = NetworkFit(
        reference=PLACEBO,
        effects=(RelativeEffect(DRUG, est, (upper - lower) / (2 * Z), lower, upper),),
        league=(
            Comparison(DRUG, PLACEBO, est, lower, upper),
            Comparison(PLACEBO, DRUG, -est, -upper, -lower),
        ),
        ranking=Ranking("P-score", (RankScore(DRUG, 1.0), RankScore(PLACEBO, 0.0))),
        node_splits=()
        if node_split is None
        else (NodeSplit(DRUG, PLACEBO, node_split[0], node_split[1], node_split[2]),),
        tau2=tau2,
        diagnostics=FrequentistDiagnostics(
            q=1.0,
            df=1,
            i2=0.0,
            design_by_treatment=None
            if global_p is None
            else GlobalInconsistencyTest(q=1.0, df=1, p_value=global_p),
        ),
        not_pooled=(),
    )
    evidence = ComparisonEvidence(DRUG, PLACEBO, contributions=contributions, direct=direct)
    [rated] = rate_certainty(
        fit, (evidence,), rob if rob is not None else dict.fromkeys(contributions, "low")
    )
    assert (rated.treatment, rated.versus) == (DRUG, PLACEBO)
    return rated


def test_a_precise_consistent_comparison_from_low_risk_studies_is_high_certainty() -> None:
    rated = _rate()

    domains = (
        rated.within_study_bias,
        rated.reporting_bias,
        rated.imprecision,
        rated.heterogeneity,
        rated.incoherence,
    )
    assert {d.concern for d in domains} <= {"no-concerns", "not-assessed"}
    assert rated.level == "high"
    assert all(d.reason for d in domains)


@pytest.mark.parametrize(
    ("rob", "concern"),
    [
        pytest.param({"S1": "low", "S2": "high"}, "no-concerns", id="mostly-low"),
        pytest.param({"S1": "some-concerns", "S2": "some-concerns"}, "some-concerns", id="some"),
        pytest.param({"S1": "high", "S2": "low"}, "major-concerns", id="mostly-high"),
    ],
)
def test_within_study_bias_weights_each_study_risk_of_bias_by_its_contribution(
    rob: Mapping[str, RoB2Level], concern: Concern
) -> None:
    # S1 carries 80% of the estimate: the score is 0.8 x RoB(S1) + 0.2 x RoB(S2).
    rated = _rate(contributions={"S1": 0.8, "S2": 0.2}, rob=rob)

    assert rated.within_study_bias.concern == concern


def test_a_comparison_with_a_contributing_study_not_yet_assessed_is_not_rated() -> None:
    rated = _rate(contributions={"S1": 0.9, "S2": 0.1}, rob={"S1": "low"})

    assert rated.within_study_bias.concern == "not-assessed"
    assert rated.level is None


def _funnel(k: int, asymmetric: bool) -> tuple[StudyEstimate, ...]:
    """k direct studies. Asymmetric: small studies show bigger effects (a missing corner)."""
    studies = []
    for i in range(k):
        se = 0.1 + 0.05 * i
        wobble = 0.4 * (-1) ** i * se
        effect = 0.3 + (3.0 * se + wobble / 10 if asymmetric else wobble)
        studies.append(StudyEstimate(f"S{i}", effect, se))
    return tuple(studies)


@pytest.mark.parametrize(
    ("direct", "concern"),
    [
        pytest.param(_funnel(10, asymmetric=True), "some-concerns", id="ten-asymmetric"),
        pytest.param(_funnel(10, asymmetric=False), "no-concerns", id="ten-symmetric"),
        pytest.param(_funnel(9, asymmetric=True), "not-assessed", id="fewer-than-ten"),
    ],
)
def test_small_study_effects_are_tested_only_with_ten_or_more_direct_studies(
    direct: tuple[StudyEstimate, ...], concern: Concern
) -> None:
    rated = _rate(direct=direct)

    assert rated.reporting_bias.concern == concern
    # Not assessed takes nothing off; suspected bias takes one level.
    assert rated.level == ("moderate" if concern == "some-concerns" else "high")


@pytest.mark.parametrize(
    ("interval", "concern"),
    [
        pytest.param((0.5, 0.1, 0.9), "no-concerns", id="one-side-of-null"),
        pytest.param((0.0, -0.15, 0.15), "no-concerns", id="inside-the-range"),
        pytest.param((0.4, -0.1, 0.9), "some-concerns", id="into-the-range-on-the-other-side"),
        pytest.param((0.3, -0.5, 1.1), "major-concerns", id="beyond-the-range-on-the-other-side"),
        pytest.param((-0.3, -1.1, 0.5), "major-concerns", id="harm-beyond-on-the-benefit-side"),
    ],
)
def test_imprecision_places_the_interval_against_the_range_of_equivalence(
    interval: tuple[float, float, float], concern: Concern
) -> None:
    assert _rate(interval).imprecision.concern == concern


@pytest.mark.parametrize(
    ("tau2", "concern"),
    [
        # CI (0.4, 0.8) crosses no boundary. SE ≈ 0.102.
        pytest.param(0.0, "no-concerns", id="no-heterogeneity"),
        # PI ≈ 0.6 ± 1.96 x 0.22 = (0.17, 1.03): crosses +0.223 only.
        pytest.param(0.038, "some-concerns", id="pi-crosses-one-more-boundary"),
        # PI ≈ 0.6 ± 1.96 x 0.5 = (-0.38, 1.58): crosses both boundaries.
        pytest.param(0.24, "major-concerns", id="pi-crosses-two-more-boundaries"),
    ],
)
def test_heterogeneity_compares_the_prediction_interval_with_the_confidence_interval(
    tau2: float, concern: Concern
) -> None:
    assert _rate(tau2=tau2).heterogeneity.concern == concern


BELOW = LogInterval(-0.6, -0.8, -0.4)
EVERYWHERE = LogInterval(0.0, -0.6, 0.6)
"""Below, inside and above the range."""
INSIDE_AND_BELOW = LogInterval(-0.2, -0.4, 0.0)


@pytest.mark.parametrize(
    ("node_split", "global_p", "concern"),
    [
        pytest.param((BELOW, EVERYWHERE, 0.2), 0.5, "no-concerns", id="split-p-above-0.10"),
        pytest.param((BELOW, BELOW, 0.07), 0.5, "no-concerns", id="split-same-regions"),
        pytest.param(
            (BELOW, INSIDE_AND_BELOW, 0.07), 0.5, "some-concerns", id="split-one-region-differs"
        ),
        pytest.param((BELOW, EVERYWHERE, 0.07), 0.5, "major-concerns", id="split-two-differ"),
        pytest.param(None, 0.03, "major-concerns", id="global-p-below-0.05"),
        pytest.param(None, 0.08, "some-concerns", id="global-p-up-to-0.10"),
        pytest.param(None, 0.5, "no-concerns", id="global-p-above-0.10"),
        pytest.param(None, None, "major-concerns", id="no-closed-loop-to-test"),
    ],
)
def test_incoherence_uses_the_node_split_where_there_is_one_and_the_global_test_otherwise(
    node_split: tuple[LogInterval, LogInterval, float] | None,
    global_p: float | None,
    concern: Concern,
) -> None:
    assert _rate(node_split=node_split, global_p=global_p).incoherence.concern == concern


def test_the_overall_level_drops_one_per_some_and_two_per_major_down_to_very_low() -> None:
    some_rob = _rate(contributions={"S1": 1.0}, rob={"S1": "some-concerns"})
    major_rob = _rate(contributions={"S1": 1.0}, rob={"S1": "high"})
    everything = _rate(
        (0.3, -0.5, 1.1),  # major imprecision
        contributions={"S1": 1.0},
        rob={"S1": "high"},  # major within-study bias
        tau2=0.24,
        global_p=None,  # major incoherence
    )

    assert (some_rob.level, major_rob.level, everything.level) == ("moderate", "low", "very-low")


def test_imprecision_heterogeneity_and_incoherence_together_take_off_at_most_two_levels() -> None:
    # Some concerns on each of the three overlapping domains would be three levels.
    rated = _rate(
        (0.4, -0.1, 0.9),  # into the range on the other side of the null
        tau2=0.05,  # the prediction interval also crosses the lower boundary
        node_split=(BELOW, INSIDE_AND_BELOW, 0.07),
    )

    assert (
        rated.imprecision.concern,
        rated.heterogeneity.concern,
        rated.incoherence.concern,
    ) == ("some-concerns", "some-concerns", "some-concerns")
    assert rated.level == "low"
