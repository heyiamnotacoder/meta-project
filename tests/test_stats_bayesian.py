"""Seam 2: the Bayesian NMA engine, checked against saved R `gemtc` reference outputs."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from meta_project.stats import (
    BayesianDiagnostics,
    BayesianModel,
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    NetworkFit,
    NotConvergedError,
    SamplerSettings,
    fit,
)

FIXTURE = Path(__file__).parent / "fixtures" / "gemtc" / "smoking.json"
# Spec #1, Seed Reproduction tolerance (Bayesian): each posterior median and 95% CrI bound
# within ±0.02 on the log-OR scale, or 2x the Monte Carlo standard error if larger;
# SUCRA within ±3 percentage points.
LOG_TOLERANCE = 0.02
SUCRA_TOLERANCE = 0.03
# Node-split p-values are tail probabilities from two separate MCMC runs, so they get a
# looser check: they must agree on whether the comparison is inconsistent.
P_VALUE_TOLERANCE = 0.05
RANDOM_SEED = 20261203


def _load_reference() -> dict[str, Any]:
    reference: dict[str, Any] = json.loads(FIXTURE.read_text())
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
        better="higher",
    )


@pytest.fixture(scope="module", params=["common", "random"])
def fitted(request: pytest.FixtureRequest) -> tuple[NetworkFit, dict[str, Any]]:
    reference = _load_reference()
    effects = request.param
    network_fit = fit(_network(reference), BayesianModel(effects=effects, random_seed=RANDOM_SEED))
    return network_fit, reference[effects]


def _diagnostics(network_fit: NetworkFit) -> BayesianDiagnostics:
    assert isinstance(network_fit.diagnostics, BayesianDiagnostics)
    return network_fit.diagnostics


def test_posterior_medians_and_credible_intervals_match_gemtc(
    fitted: tuple[NetworkFit, dict[str, Any]],
) -> None:
    network_fit, expected = fitted
    mcse = {e.treatment: e for e in _diagnostics(network_fit).monte_carlo_error}

    assert network_fit.reference == "A"
    assert {e.treatment for e in network_fit.effects} == {
        e["treatment"] for e in expected["effects"]
    }
    for want in expected["effects"]:
        ours = next(e for e in network_fit.effects if e.treatment == want["treatment"])
        error = mcse[ours.treatment]
        for value, theirs, se in [
            (ours.log_estimate, want["median"], error.estimate),
            (ours.lower, want["lower"], error.lower),
            (ours.upper, want["upper"], error.upper),
        ]:
            assert value == pytest.approx(theirs, abs=max(LOG_TOLERANCE, 2 * se))


def test_heterogeneity_matches_gemtc(fitted: tuple[NetworkFit, dict[str, Any]]) -> None:
    network_fit, expected = fitted
    tau = expected["sd"]["median"] if "sd" in expected else 0.0

    assert math.sqrt(network_fit.tau2) == pytest.approx(tau, abs=LOG_TOLERANCE)


def test_sucra_matches_gemtc(fitted: tuple[NetworkFit, dict[str, Any]]) -> None:
    network_fit, expected = fitted

    assert network_fit.ranking.method == "SUCRA"
    ours = {s.treatment: s.score for s in network_fit.ranking.scores}
    assert ours == pytest.approx(
        {s["treatment"]: s["score"] for s in expected["sucra"]}, abs=SUCRA_TOLERANCE
    )
    scores = [s.score for s in network_fit.ranking.scores]
    assert scores == sorted(scores, reverse=True), "rankings are listed best first"


def test_node_splits_match_gemtc(fitted: tuple[NetworkFit, dict[str, Any]]) -> None:
    network_fit, expected = fitted

    ours = {frozenset((s.treatment, s.versus)): s for s in network_fit.node_splits}
    assert set(ours) == {frozenset((s["t1"], s["t2"])) for s in expected["node_splits"]}
    for want in expected["node_splits"]:
        split = ours[frozenset((want["t1"], want["t2"]))]
        # gemtc reports d.t1.t2, the effect of t2 vs t1.
        sign = 1.0 if (split.versus, split.treatment) == (want["t1"], want["t2"]) else -1.0
        for interval, theirs in [
            (split.direct, want["direct"]),
            (split.indirect, want["indirect"]),
        ]:
            ours_median, ours_bounds = (
                sign * interval.log_estimate,
                (sorted((sign * interval.lower, sign * interval.upper))),
            )
            # Node-split posteriors are wider than the network's, so allow twice the tolerance.
            assert ours_median == pytest.approx(theirs["median"], abs=2 * LOG_TOLERANCE)
            assert ours_bounds == pytest.approx(
                [theirs["lower"], theirs["upper"]], abs=3 * LOG_TOLERANCE
            )
        assert split.p_value == pytest.approx(want["p_value"], abs=P_VALUE_TOLERANCE)


def test_league_table_holds_every_ordered_pair_consistently(
    fitted: tuple[NetworkFit, dict[str, Any]],
) -> None:
    network_fit, _ = fitted
    league = {(c.treatment, c.versus): c for c in network_fit.league}
    treatments = ["A", "B", "C", "D"]

    assert set(league) == {(t, v) for t in treatments for v in treatments if t != v}
    for effect in network_fit.effects:
        assert league[(effect.treatment, "A")].log_estimate == effect.log_estimate
    for (t, v), comparison in league.items():
        assert league[(v, t)].log_estimate == pytest.approx(-comparison.log_estimate, abs=1e-9)


def test_the_same_seed_gives_identical_output() -> None:
    network = BinaryNetwork(
        reference="placebo",
        studies=(
            _two_arm("S1", "placebo", "a", 10, 30),
            _two_arm("S2", "placebo", "b", 12, 20),
            _two_arm("S3", "a", "b", 25, 22),
        ),
        better="higher",
    )
    model = BayesianModel(effects="common", random_seed=7)

    assert fit(network, model) == fit(network, model)


def _two_arm(study_id: str, a: str, b: str, events_a: int, events_b: int) -> BinaryStudy:
    return BinaryStudy(study_id, (BinaryArm(a, events_a, 100), BinaryArm(b, events_b, 100)))


def test_a_run_that_fails_to_converge_is_an_explicit_failure() -> None:
    network = _network(_load_reference())
    too_short = SamplerSettings(chains=2, warmup=10, draws=20, max_draws=40)

    with pytest.raises(NotConvergedError) as failure:
        fit(network, BayesianModel(effects="random", random_seed=RANDOM_SEED, sampler=too_short))

    assert min(p.ess for p in failure.value.convergence) < 1000
    assert "effective sample size" in str(failure.value)
