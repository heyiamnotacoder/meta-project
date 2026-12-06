"""Seam 2: networks mixing arm-level and contrast-level studies (#33).

A contrast-level study gives each arm's effect vs its baseline arm, with its standard error
(and, with two or more contrasts, the baseline arm's standard error: their covariance), as
`gemtc`'s `data.re` does. Checked against R `netmeta` (TE/seTE for every pair of arms) and
R `metafor` REML on Stata `network setup`-style contrasts, on the migraine (OR) and Stowe
2010 (MD, SMD) networks with made-up contrast-level studies added.
"""

import json
import math
from pathlib import Path
from typing import Any, get_args

import pytest

from meta_project.stats import (
    ArmContrast,
    BayesianModel,
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    ContinuousArm,
    ContinuousNetwork,
    ContinuousStudy,
    ContrastStudy,
    Effects,
    FrequentistDiagnostics,
    FrequentistModel,
    FrequentistStyle,
    Network,
    NetworkFit,
    UnsupportedNetworkError,
    comparison_evidence,
    fit,
)

FIXTURES = Path(__file__).parent / "fixtures"
EXACT = 1e-6
MEASURES = ("OR", "MD", "SMD")
STYLES: tuple[FrequentistStyle, ...] = get_args(FrequentistStyle)


def _load(path: str) -> dict[str, Any]:
    reference: dict[str, Any] = json.loads((FIXTURES / path).read_text())
    return reference


def _contrast_study(data: dict[str, Any]) -> ContrastStudy:
    return ContrastStudy(
        study_id=data["study"],
        baseline=data["baseline"],
        contrasts=tuple(
            ArmContrast(c["treatment"], c["estimate"], c["se"]) for c in data["contrasts"]
        ),
        baseline_standard_error=data["baseline_se"],
    )


def _network(reference: dict[str, Any]) -> Network:
    """The fixture's arm-level studies, then its contrast-level ones."""
    contrast_studies = tuple(_contrast_study(s) for s in reference["contrast_studies"])
    if reference["measure"] == "OR":
        binary: dict[str, list[BinaryArm]] = {}
        for arm in reference["arms"]:
            binary.setdefault(arm["study"], []).append(
                BinaryArm(arm["treatment"], arm["events"], arm["total"])
            )
        return BinaryNetwork(
            reference=reference["reference"],
            studies=(
                *(BinaryStudy(s, tuple(a)) for s, a in binary.items()),
                *contrast_studies,
            ),
            better=reference["better"],
        )
    continuous: dict[str, list[ContinuousArm]] = {}
    for arm in reference["arms"]:
        continuous.setdefault(arm["study"], []).append(
            ContinuousArm(arm["treatment"], arm["mean"], arm["sd"], arm["total"])
        )
    return ContinuousNetwork(
        reference=reference["reference"],
        studies=(
            *(ContinuousStudy(s, tuple(a)) for s, a in continuous.items()),
            *contrast_studies,
        ),
        better=reference["better"],
        measure="MD" if reference["measure"] == "MD" else "SMD",
    )


def _assert_league(fitted: NetworkFit, league: list[dict[str, Any]]) -> None:
    expected = {(c["treatment"], c["versus"]): c for c in league}
    ours = {(c.treatment, c.versus): c for c in fitted.league}
    assert set(ours) == set(expected)
    for pair, comparison in ours.items():
        want = expected[pair]
        assert comparison.estimate == pytest.approx(want["estimate"], abs=EXACT)
        assert comparison.lower == pytest.approx(want["lower"], abs=EXACT)
        assert comparison.upper == pytest.approx(want["upper"], abs=EXACT)


@pytest.mark.parametrize("effects", get_args(Effects))
@pytest.mark.parametrize("measure", MEASURES)
def test_netmeta_style_matches_netmeta_on_a_mixed_network(measure: str, effects: Effects) -> None:
    reference = _load(f"netmeta/contrast-level-{measure.lower()}.json")

    fitted = fit(_network(reference), FrequentistModel(effects))

    assert fitted.tau2 == pytest.approx(reference["tau2"], abs=EXACT)
    assert isinstance(fitted.diagnostics, FrequentistDiagnostics)
    assert fitted.diagnostics.q == pytest.approx(reference["Q"], abs=EXACT)
    assert fitted.diagnostics.df == reference["df"]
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
    assert test is not None
    assert test.q == pytest.approx(reference[effects]["design_by_treatment"]["q"], abs=EXACT)


@pytest.mark.parametrize("measure", MEASURES)
def test_stata_style_matches_metafor_reml_on_a_mixed_network(measure: str) -> None:
    reference = _load(f"stata/contrast-level-reml-{measure.lower()}.json")
    network = _network(_load(f"netmeta/contrast-level-{measure.lower()}.json"))

    fitted = fit(network, FrequentistModel("random", style="stata-reml"))

    assert fitted.tau2 == pytest.approx(reference["tau2"], abs=EXACT)
    _assert_league(fitted, reference["league"])


# A study's contrasts are the same data as its arms: both styles must agree on them.


def _three_arm_trial() -> ContinuousStudy:
    return ContinuousStudy(
        "T3",
        (
            ContinuousArm("a", 4.0, 2.0, 30),
            ContinuousArm("placebo", 6.5, 2.5, 28),
            ContinuousArm("b", 5.0, 3.0, 31),
        ),
    )


def _as_contrasts(study: ContinuousStudy) -> ContrastStudy:
    """The trial's mean differences vs its first arm, as a contrast-level study."""
    base, *others = study.arms
    base_variance = base.sd**2 / base.total
    return ContrastStudy(
        study.study_id,
        base.treatment,
        tuple(
            ArmContrast(
                arm.treatment,
                arm.mean - base.mean,
                math.sqrt(arm.sd**2 / arm.total + base_variance),
            )
            for arm in others
        ),
        baseline_standard_error=math.sqrt(base_variance),
    )


@pytest.mark.parametrize("style", STYLES)
def test_a_multi_arm_trial_as_contrasts_fits_exactly_as_its_arms(style: FrequentistStyle) -> None:
    others = (
        ContinuousStudy(
            "P1", (ContinuousArm("placebo", 6.0, 2.4, 40), ContinuousArm("a", 4.4, 2.2, 41))
        ),
        ContinuousStudy(
            "P2", (ContinuousArm("b", 5.1, 2.6, 25), ContinuousArm("placebo", 6.2, 2.3, 26))
        ),
        ContinuousStudy("P3", (ContinuousArm("a", 4.0, 2.0, 22), ContinuousArm("b", 5.5, 2.9, 20))),
    )
    as_arms = ContinuousNetwork("placebo", (*others, _three_arm_trial()), "lower", "MD")
    as_contrasts = ContinuousNetwork(
        "placebo", (*others, _as_contrasts(_three_arm_trial())), "lower", "MD"
    )

    arms_fit = fit(as_arms, FrequentistModel("random", style=style))
    contrasts_fit = fit(as_contrasts, FrequentistModel("random", style=style))

    assert contrasts_fit.tau2 == pytest.approx(arms_fit.tau2, abs=1e-10)
    for ours, theirs in zip(contrasts_fit.league, arms_fit.league, strict=True):
        assert (ours.treatment, ours.versus) == (theirs.treatment, theirs.versus)
        assert ours.estimate == pytest.approx(theirs.estimate, abs=1e-10)
        assert ours.lower == pytest.approx(theirs.lower, abs=1e-10)


def test_a_contrast_level_study_gets_its_share_and_its_own_direct_estimate() -> None:
    paired = ContrastStudy("X1", "placebo", (ArmContrast("a", -1.2, 0.4),))
    parallel = ContinuousStudy(
        "P1", (ContinuousArm("placebo", 6.0, 2.4, 40), ContinuousArm("a", 4.4, 2.2, 41))
    )
    network = ContinuousNetwork("placebo", (parallel, paired), "lower", "MD")

    [evidence] = comparison_evidence(network, "common")

    assert (evidence.treatment, evidence.versus) == ("a", "placebo")
    assert set(evidence.contributions) == {"P1", "X1"}
    [x1] = [d for d in evidence.direct if d.study_id == "X1"]
    assert (x1.estimate, x1.standard_error) == (-1.2, 0.4)


def test_a_head_to_head_contrast_study_connects_like_a_trial() -> None:
    linking = ContrastStudy("X1", "a", (ArmContrast("b", 0.3, 0.2),))
    placebo_trial = BinaryStudy("P1", (BinaryArm("placebo", 10, 50), BinaryArm("a", 20, 50)))
    lone = ContrastStudy("X2", "c", (ArmContrast("d", 0.1, 0.3),))
    network = BinaryNetwork("placebo", (placebo_trial, linking, lone), "higher")

    fitted = fit(network, FrequentistModel("common"))

    assert {e.treatment for e in fitted.effects} == {"a", "b"}
    assert [(n.study_id, n.reason) for n in fitted.not_pooled] == [("X2", "not-connected")]


# What a contrast-level study must give.


def test_two_contrasts_need_the_baseline_arms_standard_error() -> None:
    with pytest.raises(UnsupportedNetworkError, match="baseline arm's standard error"):
        ContrastStudy("X1", "placebo", (ArmContrast("a", 1.0, 0.3), ArmContrast("b", 1.2, 0.3)))


def test_the_baseline_standard_error_must_be_below_every_contrasts() -> None:
    # se_k^2 - se_b^2 is arm k's own variance; it can't be zero or negative.
    with pytest.raises(UnsupportedNetworkError, match="below"):
        ContrastStudy(
            "X1",
            "placebo",
            (ArmContrast("a", 1.0, 0.3), ArmContrast("b", 1.2, 0.2)),
            baseline_standard_error=0.25,
        )


@pytest.mark.parametrize("standard_error", [0.0, -0.1, math.inf, math.nan])
def test_a_contrast_needs_a_positive_finite_standard_error(standard_error: float) -> None:
    with pytest.raises(UnsupportedNetworkError, match="standard error"):
        ArmContrast("a", 1.0, standard_error)


def test_the_bayesian_engine_does_not_fit_contrast_level_studies_yet() -> None:
    placebo_trial = BinaryStudy("P1", (BinaryArm("placebo", 10, 50), BinaryArm("a", 20, 50)))
    paired = ContrastStudy("X1", "placebo", (ArmContrast("a", 0.5, 0.3),))
    network = BinaryNetwork("placebo", (placebo_trial, paired), "higher")

    with pytest.raises(UnsupportedNetworkError, match="#33"):
        fit(network, BayesianModel("random", random_seed=1))
