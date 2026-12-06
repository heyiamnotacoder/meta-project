"""Contrast-level study data (#33) from the evidence store to the site snapshot: a study
file can give an Outcome's effect estimates vs a baseline arm instead of its arms, and the
site pools them with the arm-level studies (ADR-0017)."""

import json
import math
from pathlib import Path

import pytest

from meta_project import stats
from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    BaselineArm,
    ContrastData,
    EvidenceError,
    EvidenceStore,
    IncludedStudy,
)
from meta_project.pipeline import build_site_data

LMA = "itch"

DEFINITION = f"""\
id: {LMA}
title: Contrast-level test
condition: Test condition
framework: frequentist
model:
  effects: common
reference_treatment: placebo
treatments:
  - {{id: placebo, name: Placebo}}
  - {{id: alfa, name: Alfadrug}}
  - {{id: beta, name: Betadrug}}
outcomes:
  - {{id: response, name: Response, kind: binary, effect_measure: OR, better: higher}}
  - {{id: itch, name: Itch score, kind: continuous, effect_measure: MD, better: lower}}
"""

PARALLEL = """\
id: S1
label: Parallel trial
outcomes:
  response:
    - {treatment: placebo, events: 10, total: 50}
    - {treatment: alfa, events: 20, total: 50}
"""

PAIRED = """\
id: X1
label: Crossover trial
design: crossover
outcomes:
  response:
    baseline: {treatment: placebo, total: 24}
    contrasts:
      - {treatment: beta, estimate: 0.8, se: 0.35, total: 24}
"""

THREE_ARM = """\
id: X2
label: Three-arm cluster trial
design: cluster
outcomes:
  itch:
    baseline: {treatment: placebo, se: 0.1}
    contrasts:
      - {treatment: alfa, estimate: -1.1, se: 0.3}
      - {treatment: beta, estimate: -0.7, se: 0.32}
"""


def _write(root: Path, studies: dict[str, str]) -> Path:
    folder = root / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    for study_id, text in studies.items():
        (folder / "studies" / f"{study_id}.yaml").write_text(text, encoding="utf-8")
    return root


def test_a_study_file_can_hold_contrast_level_data(tmp_path: Path) -> None:
    state = EvidenceStore(_write(tmp_path, {"X1": PAIRED, "X2": THREE_ARM})).load(LMA)

    x1, x2 = state.studies
    assert x1.outcomes["response"] == ContrastData(
        BaselineArm("placebo", total=24), (ArmContrast("beta", 0.8, 0.35, total=24),)
    )
    assert x2.outcomes["itch"] == ContrastData(
        BaselineArm("placebo", standard_error=0.1),
        (ArmContrast("alfa", -1.1, 0.3), ArmContrast("beta", -0.7, 0.32)),
    )


def test_contrast_level_data_survives_a_round_trip(tmp_path: Path) -> None:
    store = EvidenceStore(_write(tmp_path, {}))
    study = IncludedStudy(
        id="X3",
        label="Cluster trial",
        outcomes={
            "itch": ContrastData(
                BaselineArm("alfa", standard_error=0.05, total=120),
                (ArmContrast("placebo", 0.9, 0.2, total=118), ArmContrast("beta", 0.2, 0.21)),
            ),
            "response": (ArmCount("placebo", 4, 30), ArmCount("alfa", 9, 31)),
        },
        design="cluster",
    )

    store.write_study(LMA, study)

    assert store.load(LMA).studies == (study,)


BAD = {
    "an unknown Treatment": (
        PAIRED.replace("treatment: beta", "treatment: gamma"),
        "unknown Treatment",
    ),
    "two contrasts without the baseline's standard error": (
        THREE_ARM.replace(
            "baseline: {treatment: placebo, se: 0.1}", "baseline: {treatment: placebo}"
        ),
        "baseline arm's standard error",
    ),
    "a baseline standard error above a contrast's": (
        THREE_ARM.replace("se: 0.1}", "se: 0.31}"),
        "below every contrast's",
    ),
    "a zero standard error": (PAIRED.replace("se: 0.35", "se: 0"), "standard error"),
    "a Treatment twice": (
        PAIRED.replace("treatment: beta", "treatment: placebo"),
        "twice",
    ),
    "an unexpected field": (PAIRED.replace("se: 0.35", "se: 0.35, lower: 0.1"), "exactly"),
}


@pytest.mark.parametrize("case", BAD)
def test_contrast_level_data_is_checked(tmp_path: Path, case: str) -> None:
    text, message = BAD[case]

    with pytest.raises(EvidenceError, match=message):
        EvidenceStore(_write(tmp_path, {"X1": text})).load(LMA)


def test_the_site_pools_contrast_level_with_arm_level_studies(tmp_path: Path) -> None:
    out = build_site_data(_write(tmp_path, {"S1": PARALLEL, "X1": PAIRED}), tmp_path / "site")

    [analysis] = json.loads(out.read_text())["livingMetaAnalyses"]
    response = next(o for o in analysis["outcomes"] if o["id"] == "response")
    fitted = stats.fit(
        stats.BinaryNetwork(
            "placebo",
            (
                stats.BinaryStudy(
                    "S1", (stats.BinaryArm("placebo", 10, 50), stats.BinaryArm("alfa", 20, 50))
                ),
                stats.ContrastStudy("X1", "placebo", (stats.ArmContrast("beta", 0.8, 0.35),)),
            ),
            "higher",
        ),
        stats.FrequentistModel("common"),
    )
    shown = {e["treatment"]["id"]: e["estimate"] for e in response["estimates"]}
    assert shown == {e.treatment: pytest.approx(math.exp(e.estimate)) for e in fitted.effects}
    nodes = {n["treatment"]["id"]: n for n in response["network"]["treatments"]}
    assert nodes["beta"]["participants"] == 24
    assert nodes["placebo"]["participants"] == 50 + 24
