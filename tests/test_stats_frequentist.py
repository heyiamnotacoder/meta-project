"""Seam 2: the NMA engines, checked against saved R `netmeta` reference outputs."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from meta_project.stats import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    FrequentistModel,
    UnsupportedNetworkError,
    fit,
)

FIXTURE = Path(__file__).parent / "fixtures" / "netmeta" / "skeleton.json"
# Spec #1, Seed Reproduction tolerance (frequentist): within ±0.01 on the ratio scale.
TOLERANCE = 0.01


def _load_reference() -> dict[str, Any]:
    reference: dict[str, Any] = json.loads(FIXTURE.read_text())
    return reference


def _network_from_reference(reference: dict[str, Any]) -> BinaryNetwork:
    studies: dict[str, list[BinaryArm]] = {}
    for arm in reference["arms"]:
        studies.setdefault(arm["study"], []).append(
            BinaryArm(treatment=arm["treatment"], events=arm["events"], total=arm["total"])
        )
    return BinaryNetwork(
        reference=reference["reference"],
        studies=tuple(BinaryStudy(study_id=s, arms=tuple(a)) for s, a in studies.items()),
    )


@pytest.mark.parametrize(
    "model", [FrequentistModel("common"), FrequentistModel("random")], ids=lambda m: m.effects
)
def test_skeleton_network_matches_netmeta(model: FrequentistModel) -> None:
    reference = _load_reference()
    network = _network_from_reference(reference)

    network_fit = fit(network, model)

    assert network_fit.reference == "placebo"
    assert network_fit.tau2 == pytest.approx(reference["tau2"], abs=TOLERANCE)
    expected = {e["treatment"]: e for e in reference[model.effects]}
    assert {e.treatment for e in network_fit.effects} == set(expected)
    for effect in network_fit.effects:
        want = expected[effect.treatment]
        for ours, theirs in [
            (effect.log_estimate, want["log_or"]),
            (effect.lower, want["lower"]),
            (effect.upper, want["upper"]),
        ]:
            assert math.exp(ours) == pytest.approx(math.exp(theirs), abs=TOLERANCE)
            assert ours == pytest.approx(theirs, abs=TOLERANCE)


def _two_arm(study_id: str, a: str, b: str) -> BinaryStudy:
    return BinaryStudy(
        study_id=study_id,
        arms=(BinaryArm(a, 10, 100), BinaryArm(b, 20, 100)),
    )


@pytest.mark.parametrize(
    "studies",
    [
        pytest.param(
            (
                _two_arm("S1", "placebo", "a"),
                _two_arm("S2", "b", "c"),
            ),
            id="disconnected network",
        ),
        pytest.param(
            (
                BinaryStudy(
                    "S1",
                    (
                        BinaryArm("placebo", 10, 100),
                        BinaryArm("a", 20, 100),
                        BinaryArm("b", 25, 100),
                    ),
                ),
                _two_arm("S2", "placebo", "a"),
            ),
            id="multi-arm study",
        ),
        pytest.param(
            (
                BinaryStudy("S1", (BinaryArm("placebo", 0, 100), BinaryArm("a", 20, 100))),
                _two_arm("S2", "placebo", "a"),
            ),
            id="zero-event arm",
        ),
    ],
)
def test_networks_the_engine_cannot_fit_faithfully_are_refused(
    studies: tuple[BinaryStudy, ...],
) -> None:
    with pytest.raises(UnsupportedNetworkError):
        fit(BinaryNetwork(reference="placebo", studies=studies), FrequentistModel("random"))
