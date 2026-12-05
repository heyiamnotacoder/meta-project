"""Seam 2: the Bayesian NMA engine, checked against saved R `gemtc` reference outputs.

Three gemtc models: binomial likelihood with logit link on the smoking network (odds
ratios), and normal likelihood on the Parkinson's network with identity link (mean
differences) and smd link (standardised mean differences), #31.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from meta_project.stats import (
    BayesianDiagnostics,
    BayesianModel,
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    ContinuousArm,
    ContinuousNetwork,
    ContinuousStudy,
    Effects,
    Network,
    NetworkFit,
    NotConvergedError,
    SamplerSettings,
    fit,
)

FIXTURES = Path(__file__).parent / "fixtures" / "gemtc"
# Spec #1, Seed Reproduction tolerance (Bayesian): each posterior median and 95% CrI bound
# within ±0.02 on the log-OR scale, or 2x the Monte Carlo standard error if larger;
# SUCRA within ±3 percentage points. The smoking network is checked against it as is.
TOLERANCE = 0.02
SEED_REPRODUCTION = 2
"""Monte Carlo standard errors a CrI bound may miss by, under spec #1."""
SUCRA_TOLERANCE = 0.03
# Node-split p-values are tail probabilities from two separate MCMC runs, so they get a
# looser check: they must agree on whether the comparison is inconsistent.
P_VALUE_TOLERANCE = 0.05
RANDOM_SEED = 20261203


def _load(name: str) -> dict[str, Any]:
    reference: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text())
    return reference


def _smoking() -> BinaryNetwork:
    reference = _load("smoking")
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


def _parkinson(measure: str) -> ContinuousNetwork:
    reference = _load("parkinson")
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


@dataclass(frozen=True)
class Case:
    """One gemtc reference fit: the network, the effects model, our run length and gemtc's
    output."""

    network: Network
    effects: Effects
    expected: dict[str, Any]
    sampler: SamplerSettings
    mcse_multiple: float = SEED_REPRODUCTION
    """Monte Carlo standard errors a posterior CrI bound may miss gemtc's by."""
    node_split_width_share: float = 0.0
    """Share of gemtc's node-split CrI width a bound may miss by (it has no MCSE)."""
    relative_effects: dict[str, Any] | None = None
    """gemtc's fit of the same data given as relative effects (`data.re`), for MD only."""


def _case(name: str) -> Case:
    dataset, measure, effects_name = name.split("-")
    effects: Effects = "common" if effects_name == "common" else "random"
    if dataset == "smoking":
        return Case(_smoking(), effects, _load("smoking")[effects], SamplerSettings())
    reference = _load("parkinson")
    relative_effects = reference["MD_relative_effects"][effects] if measure == "MD" else None
    # A check of the normal-likelihood model, not a Seed Reproduction (the MD tolerance is
    # #10's to set), on a network sparser than any Seed's (ADR-0015):
    # - Seven studies barely inform the heterogeneity SD, whose long tail then sets the
    #   random-effects CrI bounds. At the default run length their Monte Carlo error is about
    #   0.05, so the random-effects runs are four times longer.
    # - About sixty bounds are checked at once, so a bound may miss by 3 MCSE, not 2: the
    #   common-effect MD model, whose exact posterior is known, misses it by 2.4 MCSE at
    #   this seed and by less than 1 at four others.
    # - Node-split bounds have no MCSE of their own; even 160,000 draws leave them up to
    #   0.075 from gemtc's (whose own SMD heterogeneity SD has R-hat 1.03) on intervals 1 to
    #   6 units wide, so they may miss by 3% of the width.
    sampler = SamplerSettings(draws=10000) if effects == "random" else SamplerSettings()
    return Case(
        _parkinson(measure),
        effects,
        reference[measure][effects],
        sampler,
        mcse_multiple=3,
        node_split_width_share=0.03,
        relative_effects=relative_effects,
    )


CASES = [
    "smoking-OR-common",
    "smoking-OR-random",
    "parkinson-MD-common",
    "parkinson-MD-random",
    "parkinson-SMD-common",
    "parkinson-SMD-random",
]


@pytest.fixture(scope="module", params=CASES)
def fitted_case(request: pytest.FixtureRequest) -> tuple[NetworkFit, Case]:
    case = _case(request.param)
    model = BayesianModel(effects=case.effects, random_seed=RANDOM_SEED, sampler=case.sampler)
    network_fit = fit(case.network, model)
    return network_fit, case


def _diagnostics(network_fit: NetworkFit) -> BayesianDiagnostics:
    assert isinstance(network_fit.diagnostics, BayesianDiagnostics)
    return network_fit.diagnostics


def test_posterior_medians_and_credible_intervals_match_gemtc(
    fitted_case: tuple[NetworkFit, Case],
) -> None:
    network_fit, case = fitted_case
    _assert_effects_match(network_fit, case.expected, case.mcse_multiple)


def test_a_mean_difference_from_arms_matches_gemtc_fed_relative_effects(
    fitted_case: tuple[NetworkFit, Case],
) -> None:
    """gemtc also takes an MD as relative effects built from arm means (`data.re`); with
    its vague priors that is the same model, so our arm-level fit must match both."""
    network_fit, case = fitted_case
    if case.relative_effects is None:
        pytest.skip("only mean differences have a relative-effects form in gemtc")

    _assert_effects_match(network_fit, case.relative_effects, case.mcse_multiple)


def test_om_scale_matches_gemtc(fitted_case: tuple[NetworkFit, Case]) -> None:
    network_fit, case = fitted_case
    expected = case.expected

    assert _diagnostics(network_fit).om_scale == pytest.approx(expected["om_scale"], abs=1e-12)


def _assert_effects_match(
    network_fit: NetworkFit, expected: dict[str, Any], mcse_multiple: float
) -> None:
    mcse = {e.treatment: e for e in _diagnostics(network_fit).monte_carlo_error}
    assert {e.treatment for e in network_fit.effects} == {
        e["treatment"] for e in expected["effects"]
    }
    for want in expected["effects"]:
        ours = next(e for e in network_fit.effects if e.treatment == want["treatment"])
        error = mcse[ours.treatment]
        for value, theirs, se in [
            (ours.estimate, want["median"], error.estimate),
            (ours.lower, want["lower"], error.lower),
            (ours.upper, want["upper"], error.upper),
        ]:
            assert value == pytest.approx(theirs, abs=max(TOLERANCE, mcse_multiple * se))


def test_heterogeneity_matches_gemtc(fitted_case: tuple[NetworkFit, Case]) -> None:
    network_fit, case = fitted_case
    expected = case.expected
    tau = expected["sd"]["median"] if "sd" in expected else 0.0

    assert math.sqrt(network_fit.tau2) == pytest.approx(tau, abs=TOLERANCE)


def test_sucra_matches_gemtc(fitted_case: tuple[NetworkFit, Case]) -> None:
    network_fit, case = fitted_case
    expected = case.expected

    assert network_fit.ranking.method == "SUCRA"
    ours = {s.treatment: s.score for s in network_fit.ranking.scores}
    assert ours == pytest.approx(
        {s["treatment"]: s["score"] for s in expected["sucra"]}, abs=SUCRA_TOLERANCE
    )
    scores = [s.score for s in network_fit.ranking.scores]
    assert scores == sorted(scores, reverse=True), "rankings are listed best first"


def test_node_splits_match_gemtc(fitted_case: tuple[NetworkFit, Case]) -> None:
    network_fit, case = fitted_case
    expected = case.expected
    node_split_width_share = case.node_split_width_share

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
                sign * interval.estimate,
                (sorted((sign * interval.lower, sign * interval.upper))),
            )
            # Node-split posteriors are wider than the network's, so allow twice the tolerance.
            assert ours_median == pytest.approx(theirs["median"], abs=2 * TOLERANCE)
            width = theirs["upper"] - theirs["lower"]
            assert ours_bounds == pytest.approx(
                [theirs["lower"], theirs["upper"]],
                abs=max(3 * TOLERANCE, node_split_width_share * width),
            )
        assert split.p_value == pytest.approx(want["p_value"], abs=P_VALUE_TOLERANCE)


def test_league_table_holds_every_ordered_pair_consistently(
    fitted_case: tuple[NetworkFit, Case],
) -> None:
    network_fit, _ = fitted_case
    league = {(c.treatment, c.versus): c for c in network_fit.league}
    treatments = [network_fit.reference, *(e.treatment for e in network_fit.effects)]

    assert set(league) == {(t, v) for t in treatments for v in treatments if t != v}
    for effect in network_fit.effects:
        assert league[(effect.treatment, network_fit.reference)].estimate == effect.estimate
    for (t, v), comparison in league.items():
        assert league[(v, t)].estimate == pytest.approx(-comparison.estimate, abs=1e-9)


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
    network = _smoking()
    too_short = SamplerSettings(chains=2, warmup=10, draws=20, max_draws=40)

    with pytest.raises(NotConvergedError) as failure:
        fit(network, BayesianModel(effects="random", random_seed=RANDOM_SEED, sampler=too_short))

    assert min(p.ess for p in failure.value.convergence) < 1000
    assert "effective sample size" in str(failure.value)
