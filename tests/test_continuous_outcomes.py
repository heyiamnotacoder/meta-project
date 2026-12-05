"""Continuous Outcomes (#31) from the evidence store to the site snapshot: a study file's
mean, SD and n per arm, validated against the Outcome's kind, fitted as a mean or
standardised mean difference, and shown on the difference scale (no effect at 0)."""

import json
from pathlib import Path

import pytest

from meta_project import stats
from meta_project.evidence import ArmMean, EvidenceError, EvidenceStore
from meta_project.pipeline import build_site_data

LMA = "itch"

DEFINITION = f"""\
id: {LMA}
title: Continuous test
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - {{id: placebo, name: Placebo}}
  - {{id: alfa, name: Alfadrug}}
  - {{id: beta, name: Betadrug}}
outcomes:
  - {{id: itch, name: Itch score, kind: continuous, effect_measure: SMD, better: lower}}
  - {{id: easi, name: EASI change, kind: continuous, effect_measure: MD, better: lower}}
  - {{id: response, name: Response, kind: binary, effect_measure: OR, better: higher}}
"""

# (treatment, mean, sd, n)
ITCH = {
    "S1": [("placebo", 6.1, 2.0, 50), ("alfa", 4.2, 2.2, 52)],
    "S2": [("placebo", 5.8, 1.8, 40), ("beta", 4.9, 2.1, 41)],
    "S3": [("alfa", 4.0, 2.5, 30), ("beta", 4.6, 2.4, 31)],
}


def _study(study_id: str, outcomes: dict[str, list[str]]) -> str:
    lines = [f"id: {study_id}", f"label: Trial {study_id}", "outcomes:"]
    for outcome_id, arms in outcomes.items():
        lines.append(f"  {outcome_id}:")
        lines += [f"    - {arm}" for arm in arms]
    return "\n".join(lines) + "\n"


def _means(arms: list[tuple[str, float, float, int]]) -> list[str]:
    return [f"{{treatment: {t}, mean: {m}, sd: {sd}, total: {n}}}" for t, m, sd, n in arms]


def _write(root: Path, studies: dict[str, str], definition: str = DEFINITION) -> Path:
    folder = root / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(definition, encoding="utf-8")
    for study_id, text in studies.items():
        (folder / "studies" / f"{study_id}.yaml").write_text(text, encoding="utf-8")
    return root


def _itch_store(root: Path) -> Path:
    return _write(root, {s: _study(s, {"itch": _means(arms)}) for s, arms in ITCH.items()})


def test_a_study_file_holds_mean_sd_and_n_per_arm(tmp_path: Path) -> None:
    state = EvidenceStore(_itch_store(tmp_path)).load(LMA)

    [s1, *_] = state.studies
    assert s1.outcomes["itch"] == (ArmMean("placebo", 6.1, 2.0, 50), ArmMean("alfa", 4.2, 2.2, 52))
    assert state.definition.outcomes[0].effect_measure == "SMD"


def test_the_site_shows_the_smd_on_the_difference_scale(tmp_path: Path) -> None:
    out = build_site_data(_itch_store(tmp_path), tmp_path / "site")

    [analysis] = json.loads(out.read_text())["livingMetaAnalyses"]
    itch = next(o for o in analysis["outcomes"] if o["id"] == "itch")
    network = stats.ContinuousNetwork(
        "placebo",
        tuple(
            stats.ContinuousStudy(s, tuple(stats.ContinuousArm(*arm) for arm in arms))
            for s, arms in ITCH.items()
        ),
        "lower",
        "SMD",
    )
    fitted = stats.fit(network, stats.FrequentistModel("random"))
    assert itch["effectMeasure"] == "SMD"
    assert [(e["treatment"]["id"], e["estimate"], e["lower"]) for e in itch["estimates"]] == [
        (e.treatment, pytest.approx(e.estimate), pytest.approx(e.lower)) for e in fitted.effects
    ]
    assert all(e["estimate"] < 0 for e in itch["estimates"])  # both lower itch than placebo
    assert itch["ranking"]["scores"][0]["treatment"] == "alfa"
    assert itch["certainty"] == []  # its rules are set on the OR scale (#51)


BAD_STUDIES: dict[str, tuple[str, str]] = {
    "counts for a continuous Outcome": (
        _study("S1", {"itch": ["{treatment: placebo, events: 3, total: 50}"]}),
        "itch",
    ),
    "means for a binary Outcome": (
        _study("S1", {"response": _means([("placebo", 1.0, 1.0, 20)])}),
        "response",
    ),
    "a zero SD": (_study("S1", {"itch": _means([("placebo", 6.1, 0.0, 50)])}), "SD"),
    "a one-participant arm": (_study("S1", {"itch": _means([("placebo", 6.1, 2.0, 1)])}), "total"),
}


@pytest.mark.parametrize("case", BAD_STUDIES)
def test_arm_data_must_fit_the_outcome(tmp_path: Path, case: str) -> None:
    text, message = BAD_STUDIES[case]

    with pytest.raises(EvidenceError, match=message):
        EvidenceStore(_write(tmp_path, {"S1": text})).load(LMA)


def test_an_outcome_kind_takes_only_its_own_effect_measures(tmp_path: Path) -> None:
    definition = DEFINITION.replace("effect_measure: MD", "effect_measure: OR")

    with pytest.raises(EvidenceError, match="effect measure"):
        EvidenceStore(_write(tmp_path, {}, definition)).load(LMA)
