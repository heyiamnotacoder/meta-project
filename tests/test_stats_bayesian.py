"""Seam 2: the Bayesian NMA engine, checked against saved R `gemtc` reference outputs.

Three gemtc models: binomial likelihood with logit link on the smoking network (odds
ratios), and normal likelihood on the Parkinson's network with identity link (mean
differences) and smd link (standardised mean differences), #31. Both networks again with
made-up contrast-level studies added (gemtc's `data.re` beside `data.ab`), #33. The smoking
network is also fitted with a Seed's own priors: a fixed om.scale and a log-normal prior on
the between-study variance, as the systemic Seed set them (#10).
"""

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from meta_project.stats import (
    ArmContrast,
    BayesianDiagnostics,
    BayesianModel,
    BayesianPriors,
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    ContinuousArm,
    ContinuousNetwork,
    ContinuousStudy,
    ContrastStudy,
    Effects,
    LogNormalVariance,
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
SEED_PRIORS = BayesianPriors(
    om_scale=(math.log(30) / 1.96) ** 2 / 15,
    heterogeneity=LogNormalVariance(meanlog=-2.99, sdlog=1.74),
)
"""The systemic Seed's priors for its binary Outcomes (Drucker 2024's gemtc code)."""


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


def _contrast_studies(reference: dict[str, Any]) -> tuple[ContrastStudy, ...]:
    return tuple(
        ContrastStudy(
            s["study"],
            s["baseline"],
            tuple(ArmContrast(c["treatment"], c["estimate"], c["se"]) for c in s["contrasts"]),
            baseline_standard_error=s["baseline_se"],
        )
        for s in reference["contrast_studies"]
    )


def _with_contrast_studies(network: Network, reference: dict[str, Any]) -> Network:
    """`network` with the fixture's contrast-level studies added after its own."""
    if isinstance(network, BinaryNetwork):
        return BinaryNetwork(
            network.reference, (*network.studies, *_contrast_studies(reference)), network.better
        )
    return ContinuousNetwork(
        network.reference,
        (*network.studies, *_contrast_studies(reference)),
        network.better,
        network.measure,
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
    relative_effects: dict[str, Any] | None = None
    """gemtc's fit of the same data given as relative effects (`data.re`), for MD only."""
    priors: BayesianPriors = field(default_factory=BayesianPriors)
    node_split_bound_floor: float = 3 * TOLERANCE
    """How far a node-split CrI bound may miss gemtc's whatever its Monte Carlo error."""


def _case(name: str) -> Case:
    if name == "smoking-OR-seed-priors":
        expected = _load("smoking-seed-priors")["random"]
        return Case(_smoking(), "random", expected, SamplerSettings(), priors=SEED_PRIORS)
    dataset, measure, effects_name = name.split("-")
    effects: Effects = "common" if effects_name == "common" else "random"
    if dataset == "smoking":
        return Case(_smoking(), effects, _load("smoking")[effects], SamplerSettings())
    if dataset == "mixed":
        # The base networks plus contrast-level studies (gemtc data.ab + data.re). The MD and
        # SMD ones are as sparse as the Parkinson's network itself, so they get its run lengths,
        # and about sixty medians and bounds are checked per fit: at 3 MCSE one of them misses
        # by chance in about one run in seven (GitHub's machines draw differently from ours),
        # at 3.5 in about one in thirty-five.
        # Under random effects the MD network's A-E direct estimate rests on one contrast-level
        # study, so its CrI is the heterogeneity SD's tail. Its lower bound came out between
        # -3.19 and -3.24 in six of our runs at 20,000 draws (MCSE 0.016) and at -3.24 and
        # -3.26 in gemtc's two: about 0.03 apart (the SD's posterior median is 0.35 here and
        # 0.36 in gemtc). Its node-split bounds may miss by 0.1.
        mixed = _load(f"contrast-level-{measure.lower()}")
        base = _smoking() if measure == "OR" else _parkinson(measure)
        sparse_random = measure == "MD" and effects == "random"
        return Case(
            _with_contrast_studies(base, mixed),
            effects,
            mixed[effects],
            SamplerSettings(draws=20000) if sparse_random else SamplerSettings(),
            mcse_multiple=SEED_REPRODUCTION if measure == "OR" else 3.5,
            node_split_bound_floor=5 * TOLERANCE if sparse_random else 3 * TOLERANCE,
        )
    reference = _load("parkinson")
    relative_effects = reference["MD_relative_effects"][effects] if measure == "MD" else None
    # A check of the normal-likelihood model, not a Seed Reproduction (the MD tolerance is
    # #10's to set), on a network sparser than any Seed's (ADR-0019):
    # - Seven studies barely inform the heterogeneity SD, whose long tail then sets the
    #   random-effects CrI bounds. At the default run length their Monte Carlo error is about
    #   0.05, so the random-effects runs are four times longer.
    # - About sixty bounds are checked at once, so a bound may miss by 3 MCSE, not 2: the
    #   common-effect MD model, whose exact posterior is known, misses it by 2.4 MCSE at
    #   this seed and by less than 1 at four others.
    sampler = SamplerSettings(draws=10000) if effects == "random" else SamplerSettings()
    return Case(
        _parkinson(measure),
        effects,
        reference[measure][effects],
        sampler,
        mcse_multiple=3,
        relative_effects=relative_effects,
    )


CASES = [
    "smoking-OR-common",
    "smoking-OR-random",
    "smoking-OR-seed-priors",
    "parkinson-MD-common",
    "parkinson-MD-random",
    "parkinson-SMD-common",
    "parkinson-SMD-random",
    "mixed-OR-common",
    "mixed-OR-random",
    "mixed-MD-common",
    "mixed-MD-random",
    "mixed-SMD-common",
]


@pytest.fixture(scope="module", params=CASES)
def fitted_case(request: pytest.FixtureRequest) -> tuple[NetworkFit, Case]:
    case = _case(request.param)
    model = BayesianModel(
        effects=case.effects, random_seed=RANDOM_SEED, sampler=case.sampler, priors=case.priors
    )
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


def test_a_network_of_contrast_level_studies_only_matches_gemtc() -> None:
    """The Parkinson's network given only as relative effects (`data.re`), as gemtc fitted
    it: no arm-level study at all."""
    reference = _load("parkinson")
    studies: dict[str, list[dict[str, Any]]] = {}
    for arm in reference["arms"]:
        studies.setdefault(arm["study"], []).append(arm)

    def as_contrasts(study_id: str, arms: list[dict[str, Any]]) -> ContrastStudy:
        base, *others = arms
        base_variance = base["sd"] ** 2 / base["total"]
        return ContrastStudy(
            study_id,
            base["treatment"],
            tuple(
                ArmContrast(
                    arm["treatment"],
                    arm["mean"] - base["mean"],
                    math.sqrt(arm["sd"] ** 2 / arm["total"] + base_variance),
                )
                for arm in others
            ),
            baseline_standard_error=math.sqrt(base_variance) if len(others) > 1 else None,
        )

    network = ContinuousNetwork(
        reference["reference"],
        tuple(as_contrasts(s, arms) for s, arms in studies.items()),
        reference["better"],
        "MD",
    )
    expected = reference["MD_relative_effects"]["common"]

    # Longer runs: at the default length this seed's upper limits sit 3.4 MCSE from gemtc's.
    network_fit = fit(
        network,
        BayesianModel("common", random_seed=RANDOM_SEED, sampler=SamplerSettings(draws=10000)),
    )

    _assert_effects_match(network_fit, expected, 3)
    assert _diagnostics(network_fit).om_scale == pytest.approx(expected["om_scale"], abs=1e-12)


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
    errors = {
        frozenset((e.treatment, e.versus)): e
        for e in _diagnostics(network_fit).node_split_monte_carlo_error
    }

    ours = {frozenset((s.treatment, s.versus)): s for s in network_fit.node_splits}
    assert set(ours) == {frozenset((s["t1"], s["t2"])) for s in expected["node_splits"]}
    assert set(errors) == set(ours)
    for want in expected["node_splits"]:
        pair = frozenset((want["t1"], want["t2"]))
        split, error = ours[pair], errors[pair]
        # gemtc reports d.t1.t2, the effect of t2 vs t1. Turning ours round swaps its bounds.
        sign = 1.0 if (split.versus, split.treatment) == (want["t1"], want["t2"]) else -1.0
        for interval, se, theirs in [
            (split.direct, error.direct, want["direct"]),
            (split.indirect, error.indirect, want["indirect"]),
        ]:
            bounds = [(sign * interval.lower, se.lower), (sign * interval.upper, se.upper)]
            (lower, lower_se), (upper, upper_se) = sorted(bounds)
            # Node-split posteriors are wider than the network's, so allow twice the tolerance
            # for the median and more for the bounds, or the Monte Carlo error.
            bound_floor = case.node_split_bound_floor
            for value, value_se, target, floor in [
                (sign * interval.estimate, se.estimate, theirs["median"], 2 * TOLERANCE),
                (lower, lower_se, theirs["lower"], bound_floor),
                (upper, upper_se, theirs["upper"], bound_floor),
            ]:
                assert value == pytest.approx(target, abs=max(floor, case.mcse_multiple * value_se))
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
