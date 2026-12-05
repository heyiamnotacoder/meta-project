"""Seam 2: the frequentist NMA engine, checked against saved R `netmeta` reference outputs
and small hand-checkable networks."""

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
    NoConnectedEvidenceError,
    NotPooled,
    UnsupportedNetworkError,
    fit,
)

FIXTURES = Path(__file__).parent / "fixtures" / "netmeta"
# Spec #1, Seed Reproduction tolerance (frequentist) and ticket #6: within ±0.01.
TOLERANCE = 0.01
Z_975 = 1.959963984540054


def _load(name: str) -> dict[str, Any]:
    reference: dict[str, Any] = json.loads((FIXTURES / name).read_text())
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


def _assert_log_close(ours: float, theirs: float) -> None:
    """Within tolerance on both the log and the ratio scale."""
    assert ours == pytest.approx(theirs, abs=TOLERANCE)
    assert math.exp(ours) == pytest.approx(math.exp(theirs), abs=TOLERANCE)


CASES = [
    pytest.param("migraine.json", effects, id=f"migraine-{effects}")
    for effects in ("common", "random")
] + [
    pytest.param("edge-cases.json", effects, id=f"edge-cases-{effects}")
    for effects in ("common", "random")
]


@pytest.fixture(scope="module")
def fits() -> dict[tuple[str, str], tuple[dict[str, Any], NetworkFit]]:
    out = {}
    for name in ("migraine.json", "edge-cases.json"):
        reference = _load(name)
        for effects in ("common", "random"):
            model = FrequentistModel(effects)
            out[(name, effects)] = (reference, fit(_network(reference), model))
    return out


@pytest.mark.parametrize(("fixture", "effects"), CASES)
def test_league_table_matches_netmeta(
    fits: dict[tuple[str, str], tuple[dict[str, Any], NetworkFit]], fixture: str, effects: str
) -> None:
    reference, network_fit = fits[(fixture, effects)]

    expected = {(c["treatment"], c["versus"]): c for c in reference[effects]["league"]}
    league = {(c.treatment, c.versus): c for c in network_fit.league}
    assert set(league) == set(expected)
    for pair, comparison in league.items():
        want = expected[pair]
        _assert_log_close(comparison.log_estimate, want["log_or"])
        _assert_log_close(comparison.lower, want["lower"])
        _assert_log_close(comparison.upper, want["upper"])

    # The forest plot's effects vs the reference are the league table's reference column.
    assert {e.treatment for e in network_fit.effects} == {
        t for t in reference["pooled_treatments"] if t != reference["reference"]
    }
    for effect in network_fit.effects:
        _assert_log_close(effect.log_estimate, expected[(effect.treatment, "placebo")]["log_or"])


@pytest.mark.parametrize(("fixture", "effects"), CASES)
def test_heterogeneity_matches_netmeta(
    fits: dict[tuple[str, str], tuple[dict[str, Any], NetworkFit]], fixture: str, effects: str
) -> None:
    reference, network_fit = fits[(fixture, effects)]

    assert network_fit.tau2 == pytest.approx(reference["tau2"], abs=TOLERANCE)
    diagnostics = network_fit.diagnostics
    assert isinstance(diagnostics, FrequentistDiagnostics)
    assert diagnostics.q == pytest.approx(reference["Q"], abs=TOLERANCE)
    assert diagnostics.df == reference["df"]
    assert diagnostics.i2 is not None
    # Spec #1: I² within ±2 percentage points.
    assert diagnostics.i2 == pytest.approx(reference["I2"], abs=0.02)


@pytest.mark.parametrize(("fixture", "effects"), CASES)
def test_p_score_rankings_match_netmeta(
    fits: dict[tuple[str, str], tuple[dict[str, Any], NetworkFit]], fixture: str, effects: str
) -> None:
    reference, network_fit = fits[(fixture, effects)]

    assert network_fit.ranking.method == "P-score"
    expected = reference[effects]["p_scores"]
    scores = network_fit.ranking.scores
    assert {s.treatment for s in scores} == set(expected)
    for score in scores:
        assert score.score == pytest.approx(expected[score.treatment], abs=TOLERANCE)
    assert [s.score for s in scores] == sorted((s.score for s in scores), reverse=True)


@pytest.mark.parametrize(("fixture", "effects"), CASES)
def test_consistency_diagnostics_match_netmeta(
    fits: dict[tuple[str, str], tuple[dict[str, Any], NetworkFit]], fixture: str, effects: str
) -> None:
    reference, network_fit = fits[(fixture, effects)]

    expected = {(s["treatment"], s["versus"]): s for s in reference[effects]["node_splits"]}
    ours = {(s.treatment, s.versus): s for s in network_fit.node_splits}
    # netmeta lists each comparison once; we may orient it either way.
    for (treatment, versus), split in ours.items():
        want = expected.get((treatment, versus))
        sign = 1.0
        if want is None:
            want, sign = expected[(versus, treatment)], -1.0
        for ours_interval, theirs in [
            (split.direct, want["direct"]),
            (split.indirect, want["indirect"]),
        ]:
            _assert_log_close(sign * ours_interval.log_estimate, theirs["log_or"])
            low, high = sorted((sign * ours_interval.lower, sign * ours_interval.upper))
            _assert_log_close(low, theirs["lower"])
            _assert_log_close(high, theirs["upper"])
        assert split.p_value == pytest.approx(want["p_value"], abs=TOLERANCE)
    assert len(ours) == len(expected)

    assert isinstance(network_fit.diagnostics, FrequentistDiagnostics)
    test = network_fit.diagnostics.design_by_treatment
    want_test = reference[effects]["design_by_treatment"]
    assert test is not None
    assert test.q == pytest.approx(want_test["q"], abs=TOLERANCE)
    assert test.df == want_test["df"]
    assert test.p_value == pytest.approx(want_test["p_value"], abs=TOLERANCE)


def test_studies_that_cannot_be_pooled_are_reported(
    fits: dict[tuple[str, str], tuple[dict[str, Any], NetworkFit]],
) -> None:
    _, migraine = fits[("migraine.json", "random")]
    _, edge_cases = fits[("edge-cases.json", "random")]

    # Goldstein 1998 has only its placebo arm left after the eligibility filter.
    assert migraine.not_pooled == (NotPooled("Goldstein 1998", "fewer-than-two-arms"),)
    assert edge_cases.not_pooled == (NotPooled("S5", "no-events-in-any-arm"),)


# Small hand-checkable networks (spec #1, Seam 2).


def _arms(*arms: tuple[str, int, int]) -> tuple[BinaryArm, ...]:
    return tuple(BinaryArm(t, e, n) for t, e, n in arms)


def _log_or(treated: tuple[float, float], control: tuple[float, float]) -> tuple[float, float]:
    """Log OR and its standard error from (events, non-events) of two arms."""
    (a, b), (c, d) = treated, control
    return math.log((a * d) / (b * c)), math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)


def test_a_lone_multi_arm_trial_gives_its_own_effects_without_double_counting() -> None:
    trial = BinaryStudy("S1", _arms(("placebo", 10, 100), ("a", 20, 100), ("b", 30, 100)))

    network_fit = fit(BinaryNetwork("placebo", (trial,), "higher"), FrequentistModel("common"))

    # Treating the three comparisons as independent would shrink these standard errors.
    for effect, events in [(network_fit.effects[0], 20), (network_fit.effects[1], 30)]:
        log_or, se = _log_or((events, 100 - events), (10, 90))
        assert effect.log_estimate == pytest.approx(log_or, abs=1e-9)
        assert effect.standard_error == pytest.approx(se, abs=1e-9)
    assert isinstance(network_fit.diagnostics, FrequentistDiagnostics)
    assert network_fit.diagnostics.df == 0
    assert network_fit.diagnostics.i2 is None


def test_a_zero_event_arm_gets_a_continuity_correction_of_one_half() -> None:
    trial = BinaryStudy("S1", _arms(("placebo", 0, 20), ("a", 5, 20)))

    network_fit = fit(BinaryNetwork("placebo", (trial,), "higher"), FrequentistModel("common"))

    log_or, se = _log_or((5.5, 15.5), (0.5, 20.5))
    [effect] = network_fit.effects
    assert effect.log_estimate == pytest.approx(log_or, abs=1e-9)
    assert effect.standard_error == pytest.approx(se, abs=1e-9)
    assert effect.upper == pytest.approx(log_or + Z_975 * se, abs=1e-9)


def test_a_trial_that_does_not_connect_is_reported_and_left_out_of_the_fit() -> None:
    connected = (
        BinaryStudy("S1", _arms(("placebo", 10, 100), ("a", 20, 100))),
        BinaryStudy("S2", _arms(("placebo", 12, 90), ("a", 30, 95))),
    )
    island = BinaryStudy("S3", _arms(("b", 10, 50), ("c", 15, 50)))
    model = FrequentistModel("random")

    with_island = fit(BinaryNetwork("placebo", (*connected, island), "higher"), model)
    without = fit(BinaryNetwork("placebo", connected, "higher"), model)

    assert with_island.not_pooled == (NotPooled("S3", "not-connected"),)
    assert with_island.effects == without.effects
    assert with_island.league == without.league
    assert {s.treatment for s in with_island.ranking.scores} == {"placebo", "a"}


def test_when_nothing_connects_to_the_reference_every_study_is_listed_with_its_reason() -> None:
    island = BinaryStudy("S1", _arms(("a", 10, 100), ("b", 20, 100)))
    single_arm = BinaryStudy("S2", _arms(("placebo", 10, 100)))

    with pytest.raises(NoConnectedEvidenceError) as raised:
        fit(BinaryNetwork("placebo", (island, single_arm), "higher"), FrequentistModel("random"))

    assert raised.value.not_pooled == (
        NotPooled("S1", "not-connected"),
        NotPooled("S2", "fewer-than-two-arms"),
    )


def test_a_multi_arm_trial_with_two_event_free_arms_is_reported_and_left_out() -> None:
    # netmeta drops the event-free comparison and then cannot fit the trial at all.
    trial = BinaryStudy("S1", _arms(("placebo", 0, 30), ("a", 0, 30), ("b", 5, 30)))
    others = (
        BinaryStudy("S2", _arms(("placebo", 10, 100), ("a", 20, 100))),
        BinaryStudy("S3", _arms(("placebo", 12, 90), ("b", 30, 95))),
    )
    model = FrequentistModel("random")

    with_trial = fit(BinaryNetwork("placebo", (trial, *others), "higher"), model)

    assert with_trial.not_pooled == (NotPooled("S1", "no-events-in-two-arms"),)
    assert with_trial.league == fit(BinaryNetwork("placebo", others, "higher"), model).league


@pytest.mark.parametrize(
    "studies",
    [
        pytest.param(
            (BinaryStudy("S1", _arms(("placebo", 10, 100), ("a", 20, 100), ("a", 25, 100))),),
            id="two arms of the same Treatment",
        ),
        pytest.param(
            (BinaryStudy("S1", _arms(("a", 10, 100), ("b", 20, 100))),),
            id="no study includes the reference",
        ),
    ],
)
def test_networks_the_engine_cannot_fit_faithfully_are_refused(
    studies: tuple[BinaryStudy, ...],
) -> None:
    with pytest.raises(UnsupportedNetworkError):
        fit(BinaryNetwork("placebo", studies, "higher"), FrequentistModel("random"))
