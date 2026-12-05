"""Seam 2: continuous Outcomes (#31), as a mean difference (MD) or a standardised mean
difference (SMD, Hedges' g), in both frequentist styles.

Checked against R `netmeta` (`pairwise(sm = "MD" | "SMD")`) and against R `metafor` REML on
contrasts built as Stata `network setup` builds them, on the Stowe 2010 Parkinson's
network (29 trials, one with three arms, τ² > 0 on both measures).
"""

import json
import math
from pathlib import Path
from typing import Any, get_args

import pytest

from meta_project.stats import (
    BayesianModel,
    ContinuousArm,
    ContinuousNetwork,
    ContinuousStudy,
    Effects,
    FrequentistDiagnostics,
    FrequentistModel,
    NetworkFit,
    UnsupportedNetworkError,
    fit,
)

FIXTURES = Path(__file__).parent / "fixtures"
# The reference outputs come from the same formulas, so they must agree far more closely
# than the spec's Seed Reproduction tolerance (±0.01).
EXACT = 1e-6
MEASURES = ("MD", "SMD")


def _load(path: str) -> dict[str, Any]:
    reference: dict[str, Any] = json.loads((FIXTURES / path).read_text())
    return reference


def _network(reference: dict[str, Any], measure: str) -> ContinuousNetwork:
    studies: dict[str, list[ContinuousArm]] = {}
    for arm in reference["arms"]:
        studies.setdefault(arm["study"], []).append(
            ContinuousArm(arm["treatment"], arm["mean"], arm["sd"], arm["total"])
        )
    return ContinuousNetwork(
        reference=reference["reference"],
        studies=tuple(ContinuousStudy(s, tuple(a)) for s, a in studies.items()),
        better=reference["better"],
        measure="MD" if measure == "MD" else "SMD",
    )


def _netmeta(measure: str) -> dict[str, Any]:
    return _load(f"netmeta/stowe-{measure.lower()}.json")


def _assert_league(fitted: NetworkFit, league: list[dict[str, Any]]) -> None:
    expected = {(c["treatment"], c["versus"]): c for c in league}
    ours = {(c.treatment, c.versus): c for c in fitted.league}
    assert set(ours) == set(expected)
    for pair, comparison in ours.items():
        want = expected[pair]
        assert comparison.estimate == pytest.approx(want["estimate"], abs=EXACT)
        assert comparison.lower == pytest.approx(want["lower"], abs=EXACT)
        assert comparison.upper == pytest.approx(want["upper"], abs=EXACT)


# The netmeta style.


@pytest.mark.parametrize("effects", get_args(Effects))
@pytest.mark.parametrize("measure", MEASURES)
def test_netmeta_style_matches_netmeta(measure: str, effects: Effects) -> None:
    reference = _netmeta(measure)

    fitted = fit(_network(reference, measure), FrequentistModel(effects))

    assert fitted.tau2 == pytest.approx(reference["tau2"], abs=EXACT)
    assert isinstance(fitted.diagnostics, FrequentistDiagnostics)
    assert fitted.diagnostics.q == pytest.approx(reference["Q"], abs=EXACT)
    _assert_league(fitted, reference[effects]["league"])
    scores = {s.treatment: s.score for s in fitted.ranking.scores}
    assert scores == pytest.approx(reference[effects]["p_scores"], abs=EXACT)
    splits = {(s.treatment, s.versus): s for s in fitted.node_splits}
    for want in reference[effects]["node_splits"]:
        split = splits.get((want["treatment"], want["versus"]))
        sign = 1.0
        if split is None:
            split, sign = splits[(want["versus"], want["treatment"])], -1.0
        assert sign * split.direct.estimate == pytest.approx(want["direct"]["estimate"], abs=EXACT)
        assert sign * split.indirect.estimate == pytest.approx(
            want["indirect"]["estimate"], abs=EXACT
        )
        assert split.p_value == pytest.approx(want["p_value"], abs=EXACT)
    test = fitted.diagnostics.design_by_treatment
    want_test = reference[effects]["design_by_treatment"]
    assert test is not None
    assert test.q == pytest.approx(want_test["q"], abs=EXACT)
    assert test.df == want_test["df"]


# The Stata-REML style.


@pytest.mark.parametrize("measure", MEASURES)
def test_stata_style_matches_metafor_reml_on_network_setup_contrasts(measure: str) -> None:
    reference = _load(f"stata/stowe-reml-{measure.lower()}.json")

    fitted = fit(
        _network(_netmeta(measure), measure), FrequentistModel("random", style="stata-reml")
    )

    assert fitted.tau2 == pytest.approx(reference["tau2"], abs=EXACT)
    _assert_league(fitted, reference["league"])


# Where the two styles must agree, and where they must not.


def test_mean_differences_with_common_effects_are_the_same_in_both_styles() -> None:
    # Each arm keeps its own SD in both, so the contrasts and their covariance are the same
    # and so is the generalised least squares fit.
    network = _network(_netmeta("MD"), "MD")

    stata = fit(network, FrequentistModel("common", style="stata-reml"))
    netmeta = fit(network, FrequentistModel("common"))

    for ours, theirs in zip(stata.league, netmeta.league, strict=True):
        assert (ours.treatment, ours.versus) == (theirs.treatment, theirs.versus)
        assert ours.estimate == pytest.approx(theirs.estimate, abs=1e-9)
        assert ours.upper == pytest.approx(theirs.upper, abs=1e-9)


def test_the_smd_is_hedges_g_in_stata_and_cohens_d_in_netmeta() -> None:
    # One trial: both pool its SD over its arms; Stata then removes the small-sample bias.
    trial = ContinuousStudy(
        "S1", (ContinuousArm("placebo", 10.0, 4.0, 12), ContinuousArm("a", 7.0, 2.0, 10))
    )
    network = ContinuousNetwork("placebo", (trial,), "lower", "SMD")
    df = 12 + 10 - 2
    hedges_j = math.exp(math.lgamma(df / 2) - 0.5 * math.log(df / 2) - math.lgamma((df - 1) / 2))

    [stata] = fit(network, FrequentistModel("common", style="stata-reml")).effects
    [netmeta] = fit(network, FrequentistModel("common")).effects

    cohens_d = -3.0 / math.sqrt((11 * 16 + 9 * 4) / df)
    assert netmeta.estimate == pytest.approx(cohens_d)
    assert stata.estimate == pytest.approx(hedges_j * cohens_d)


def test_stata_pools_a_head_to_head_trials_sd_with_its_augmented_reference_arm() -> None:
    # `network setup` first gives a trial without the reference a near-empty reference arm
    # (n = 1e-5, the trial's n-weighted mean SD), and that arm stays in the pooled SD and
    # its degrees of freedom when the contrasts are converted to the standard format.
    placebo_trial = ContinuousStudy(
        "S1", (ContinuousArm("placebo", 6.0, 2.5, 15), ContinuousArm("a", 5.0, 2.5, 15))
    )
    head_to_head = ContinuousStudy(
        "S2", (ContinuousArm("a", 5.0, 2.0, 10), ContinuousArm("b", 4.0, 3.0, 12))
    )
    network = ContinuousNetwork("placebo", (placebo_trial, head_to_head), "lower", "SMD")

    league = fit(network, FrequentistModel("common", style="stata-reml")).league

    augment = 1e-5
    augmented_sd = (10 * 2.0 + 12 * 3.0) / 22
    df = 9 + 11 + (augment - 1)
    sd = math.sqrt((9 * 2.0**2 + 11 * 3.0**2 + (augment - 1) * augmented_sd**2) / df)
    hedges_j = math.exp(math.lgamma(df / 2) - 0.5 * math.log(df / 2) - math.lgamma((df - 1) / 2))
    [b_vs_a] = [c for c in league if (c.treatment, c.versus) == ("b", "a")]
    assert b_vs_a.estimate == pytest.approx(hedges_j * (4.0 - 5.0) / sd, abs=1e-12)


def test_the_bayesian_engine_does_not_fit_a_continuous_network_yet() -> None:
    network = _network(_load("netmeta/stowe-md.json"), "MD")

    with pytest.raises(UnsupportedNetworkError, match="#31"):
        fit(network, BayesianModel("random", random_seed=1))
