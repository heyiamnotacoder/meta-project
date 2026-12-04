"""Seam 2: the Stata-style multivariate REML model (`network`/`mvmeta`, ticket #7).

Checked against Stata's own published output (White 2015, the smoking network), against
R `metafor` REML on the migraine network, and against the `netmeta`-style model where
the two must agree.
"""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from meta_project.stats import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    FrequentistDiagnostics,
    FrequentistModel,
    NetworkFit,
    NotPooled,
    fit,
)

FIXTURES = Path(__file__).parent / "fixtures"
STATA_REML = FrequentistModel("random", style="stata-reml")
# Spec #1, Seed Reproduction tolerance (frequentist): within ±0.01.
TOLERANCE = 0.01
# Stata prints 7 significant digits. Its "standard" format is the exact model we fit, so
# the consistency model must agree far more closely than the spec's tolerance.
STATA_PRINTED = 1e-5
# Stata's node-splits and inconsistency model use its "augmented" format, which adds a
# near-empty reference arm to studies without one: a difference in the fifth decimal.
STATA_AUGMENTED = 1e-4


def _load(path: str) -> dict[str, Any]:
    reference: dict[str, Any] = json.loads((FIXTURES / path).read_text())
    return reference


def _network(reference: dict[str, Any]) -> BinaryNetwork:
    studies: dict[str, list[BinaryArm]] = {}
    for arm in reference["arms"]:
        studies.setdefault(arm["study"], []).append(
            BinaryArm(treatment=arm["treatment"], events=arm["events"], total=arm["total"])
        )
    return BinaryNetwork(
        reference=reference["reference"],
        studies=tuple(BinaryStudy(study_id=s, arms=tuple(a)) for s, a in studies.items()),
        better=reference["better"],
    )


def _assert_log_close(ours: float, theirs: float, tolerance: float = TOLERANCE) -> None:
    """Within tolerance on both the log and the ratio scale."""
    assert ours == pytest.approx(theirs, abs=tolerance)
    assert math.exp(ours) == pytest.approx(math.exp(theirs), abs=tolerance)


# Stata's published output: the smoking network (White 2015, Stata Journal, section 4.1).


@pytest.fixture(scope="module")
def smoking() -> tuple[dict[str, Any], NetworkFit]:
    reference = _load("stata/smoking.json")
    return reference, fit(_network(reference), STATA_REML)


def test_consistency_model_matches_stata(smoking: tuple[dict[str, Any], NetworkFit]) -> None:
    reference, network_fit = smoking
    expected = reference["consistency"]

    assert math.sqrt(network_fit.tau2) == pytest.approx(expected["tau"], abs=STATA_PRINTED)
    assert {e.treatment for e in network_fit.effects} == set(expected["effects"])
    for effect in network_fit.effects:
        want = expected["effects"][effect.treatment]
        assert effect.log_estimate == pytest.approx(want["log_or"], abs=STATA_PRINTED)
        assert effect.standard_error == pytest.approx(want["se"], abs=STATA_PRINTED)
        assert effect.lower == pytest.approx(want["lower"], abs=STATA_PRINTED)
        assert effect.upper == pytest.approx(want["upper"], abs=STATA_PRINTED)


def test_global_inconsistency_test_matches_stata(
    smoking: tuple[dict[str, Any], NetworkFit],
) -> None:
    reference, network_fit = smoking
    expected = reference["inconsistency"]

    assert isinstance(network_fit.diagnostics, FrequentistDiagnostics)
    test = network_fit.diagnostics.design_by_treatment
    assert test is not None
    assert test.df == expected["df"]
    assert test.q == pytest.approx(expected["chi2"], abs=0.005)  # printed to 2 decimals
    assert test.p_value == pytest.approx(expected["p_value"], abs=STATA_AUGMENTED)


def test_node_splits_match_stata_sidesplit(smoking: tuple[dict[str, Any], NetworkFit]) -> None:
    reference, network_fit = smoking

    expected = {(s["treatment"], s["versus"]): s for s in reference["sidesplit"]}
    assert len(network_fit.node_splits) == len(expected)
    for split in network_fit.node_splits:
        # Stata names each side once; we may orient it either way.
        want, sign = expected.get((split.treatment, split.versus)), 1.0
        if want is None:
            want, sign = expected[(split.versus, split.treatment)], -1.0
        pairs = [(split.direct, want["direct"]), (split.indirect, want["indirect"])]
        for interval, theirs in pairs:
            _assert_log_close(sign * interval.log_estimate, theirs["log_or"], STATA_AUGMENTED)
            low, high = sorted((sign * interval.lower, sign * interval.upper))
            half_width = 1.959963984540054 * theirs["se"]
            _assert_log_close(low, theirs["log_or"] - half_width, STATA_AUGMENTED)
            _assert_log_close(high, theirs["log_or"] + half_width, STATA_AUGMENTED)
        assert split.p_value == pytest.approx(want["p_value"], abs=0.001)  # printed to 3 decimals


# R `metafor` REML on a larger network with multi-arm studies (the netmeta fixture's data).


@pytest.fixture(scope="module")
def migraine() -> tuple[dict[str, Any], NetworkFit]:
    reference = _load("stata/migraine-reml.json")
    return reference, fit(_network(_load("netmeta/migraine.json")), STATA_REML)


def test_league_table_matches_metafor_reml(migraine: tuple[dict[str, Any], NetworkFit]) -> None:
    reference, network_fit = migraine

    assert network_fit.tau2 == pytest.approx(reference["tau2"], abs=1e-6)
    expected = {(c["treatment"], c["versus"]): c for c in reference["league"]}
    league = {(c.treatment, c.versus): c for c in network_fit.league}
    assert set(league) == set(expected)
    for pair, comparison in league.items():
        want = expected[pair]
        _assert_log_close(comparison.log_estimate, want["log_or"], 1e-6)
        _assert_log_close(comparison.lower, want["lower"], 1e-6)
        _assert_log_close(comparison.upper, want["upper"], 1e-6)


# Where the two frequentist models must agree.


def test_common_effects_model_is_the_netmeta_one() -> None:
    # With τ² = 0 both are the same generalised least squares fit (Rücker 2012).
    network = _network(_load("netmeta/migraine.json"))

    stata = fit(network, FrequentistModel("common", style="stata-reml"))
    netmeta = fit(network, FrequentistModel("common"))

    assert stata.tau2 == fit(network, STATA_REML).tau2  # still reported, as netmeta does
    for ours, theirs in zip(stata.league, netmeta.league, strict=True):
        assert (ours.treatment, ours.versus) == (theirs.treatment, theirs.versus)
        assert ours.log_estimate == pytest.approx(theirs.log_estimate, abs=1e-9)
        assert ours.upper == pytest.approx(theirs.upper, abs=1e-9)
    # Cochran's Q, its df and I² describe the data, not the heterogeneity estimator.
    assert isinstance(stata.diagnostics, FrequentistDiagnostics)
    assert isinstance(netmeta.diagnostics, FrequentistDiagnostics)
    assert stata.diagnostics.q == pytest.approx(netmeta.diagnostics.q, abs=1e-9)
    assert stata.diagnostics.df == netmeta.diagnostics.df


# Study handling that differs from the netmeta-style model.


def _arms(*arms: tuple[str, int, int]) -> tuple[BinaryArm, ...]:
    return tuple(BinaryArm(t, e, n) for t, e, n in arms)


OTHERS = (
    BinaryStudy("S2", _arms(("placebo", 10, 100), ("a", 20, 100))),
    BinaryStudy("S3", _arms(("placebo", 12, 90), ("b", 30, 95))),
    BinaryStudy("S4", _arms(("a", 14, 80), ("b", 21, 85))),
)


@pytest.mark.parametrize(
    "trial",
    [
        pytest.param(
            BinaryStudy("S1", _arms(("placebo", 0, 30), ("a", 0, 30))), id="no events at all"
        ),
        pytest.param(
            BinaryStudy("S1", _arms(("placebo", 0, 30), ("a", 0, 30), ("b", 5, 30))),
            id="two event-free arms",
        ),
    ],
)
def test_event_free_arms_are_pooled_with_the_continuity_correction(trial: BinaryStudy) -> None:
    # Stata's `network setup` adds 0.5 to every cell of the trial and keeps it.
    with_trial = fit(BinaryNetwork("placebo", (trial, *OTHERS), "higher"), STATA_REML)
    without = fit(BinaryNetwork("placebo", OTHERS, "higher"), STATA_REML)

    assert with_trial.not_pooled == ()
    assert with_trial.league != without.league


def test_a_side_with_no_indirect_evidence_is_not_split() -> None:
    lone_trial = BinaryStudy("S1", _arms(("placebo", 10, 100), ("a", 20, 100), ("b", 30, 100)))

    network_fit = fit(BinaryNetwork("placebo", (lone_trial,), "higher"), STATA_REML)

    assert network_fit.node_splits == ()
    assert isinstance(network_fit.diagnostics, FrequentistDiagnostics)
    assert network_fit.diagnostics.design_by_treatment is None


def test_a_trial_that_does_not_connect_is_reported_and_left_out() -> None:
    island = BinaryStudy("S5", _arms(("c", 10, 50), ("d", 15, 50)))

    network_fit = fit(BinaryNetwork("placebo", (*OTHERS, island), "higher"), STATA_REML)

    assert network_fit.not_pooled == (NotPooled("S5", "not-connected"),)
    assert {e.treatment for e in network_fit.effects} == {"a", "b"}
