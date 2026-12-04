"""RoB 2 per Included Study and certainty per comparison, from the evidence store to the
schema-checked site snapshot (#19, ADR-0012).

A Seed study keeps the Seed's own judgement. A study the pipeline included carries the
Pipeline Version that judged it. The certainty rules themselves are in `test_certainty`;
here it is checked that every comparison the site shows has a rating built from the stored
judgements.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from meta_project.evidence import EvidenceError, EvidenceStore
from meta_project.pipeline import build_site_data

LMA = "rob"
DEFINITION = f"""\
id: {LMA}
title: RoB test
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
  - {{id: response, name: Response, kind: binary, effect_measure: OR, better: higher}}
"""

SEED_ROB = """\
rob:
  by: seed
  overall: some-concerns
  domains:
    randomisation: low
    deviations_from_intervention: some-concerns
    missing_outcome_data: low
    outcome_measurement: low
    selection_of_reported_result: low
"""
PIPELINE_ROB = """\
rob:
  by: pipeline
  overall: high
  domains:
    randomisation: low
    deviations_from_intervention: low
    missing_outcome_data: high
    outcome_measurement: low
    selection_of_reported_result: some-concerns
  pipeline_version: rob-2026-12-04 (claude-opus-5-5)
  assessed_on: 2026-12-04
"""
ONLY_OVERALL = "rob: {by: seed, overall: low}\n"

STUDIES = {
    "S1": ([("placebo", 10, 100), ("alfa", 25, 100)], SEED_ROB),
    "S2": ([("placebo", 12, 90), ("beta", 20, 95)], ONLY_OVERALL),
    "S3": ([("alfa", 22, 80), ("beta", 18, 80)], PIPELINE_ROB),
}


def _write(root: Path, studies: dict[str, tuple[list[tuple[str, int, int]], str]]) -> Path:
    folder = root / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    for study_id, (arms, rob) in studies.items():
        lines = [f"id: {study_id}", f"label: Trial {study_id}", "outcomes:", "  response:"]
        lines += [f"    - {{treatment: {t}, events: {e}, total: {n}}}" for t, e, n in arms]
        (folder / "studies" / f"{study_id}.yaml").write_text("\n".join(lines) + "\n" + rob)
    return root


def _snapshot(evidence_root: Path) -> dict[str, Any]:
    out = build_site_data(evidence_root, evidence_root.parent / "site")
    [analysis] = json.loads(out.read_text())["livingMetaAnalyses"]
    return dict(analysis)


def test_each_study_shows_its_rob_2_judgement_and_who_made_it(tmp_path: Path) -> None:
    analysis = _snapshot(_write(tmp_path / "evidence", STUDIES))

    studies = {s["id"]: s for s in analysis["studies"]}
    assert studies["S1"]["label"] == "Trial S1"
    assert studies["S1"]["rob"] == {
        "overall": "some-concerns",
        "domains": {
            "randomisation": "low",
            "deviationsFromIntervention": "some-concerns",
            "missingOutcomeData": "low",
            "outcomeMeasurement": "low",
            "selectionOfReportedResult": "low",
        },
        "assessedBy": "seed",
        "pipelineVersion": None,
        "assessedOn": None,
    }
    assert studies["S2"]["rob"]["domains"] is None
    assert studies["S3"]["rob"]["assessedBy"] == "pipeline"
    assert studies["S3"]["rob"]["pipelineVersion"] == "rob-2026-12-04 (claude-opus-5-5)"
    assert studies["S3"]["rob"]["assessedOn"] == "2026-12-04"


def test_every_comparison_has_a_certainty_rating_with_its_five_domains(tmp_path: Path) -> None:
    analysis = _snapshot(_write(tmp_path / "evidence", STUDIES))

    [outcome] = analysis["outcomes"]
    rated = {(c["treatment"], c["versus"]): c for c in outcome["certainty"]}
    assert set(rated) == {("alfa", "placebo"), ("beta", "placebo"), ("beta", "alfa")}
    for rating in rated.values():
        assert rating["level"] in {"high", "moderate", "low", "very-low"}
        assert set(rating["domains"]) == {
            "withinStudyBias",
            "reportingBias",
            "imprecision",
            "heterogeneity",
            "incoherence",
        }
        assert all(d["reason"] for d in rating["domains"].values())
    # Three trials, none with ten direct studies: small-study effects can't be tested.
    assert {r["domains"]["reportingBias"]["concern"] for r in rated.values()} == {"not-assessed"}


def test_a_study_not_yet_assessed_leaves_the_comparisons_it_feeds_unrated(tmp_path: Path) -> None:
    studies = {**STUDIES, "S3": (STUDIES["S3"][0], "")}

    analysis = _snapshot(_write(tmp_path / "evidence", studies))

    assert {s["id"]: s["rob"] for s in analysis["studies"]}["S3"] is None
    [outcome] = analysis["outcomes"]
    # S3 (the alfa-beta trial) is in every comparison of this closed loop.
    assert {c["level"] for c in outcome["certainty"]} == {None}


@pytest.mark.parametrize(
    "rob",
    [
        pytest.param("rob: {by: pipeline, overall: low}\n", id="pipeline-without-version"),
        pytest.param("rob: {by: seed, overall: unclear}\n", id="not-a-rob-2-level"),
        pytest.param("rob: {by: someone, overall: low}\n", id="unknown-assessor"),
        pytest.param(
            "rob: {by: seed, overall: low, domains: {randomisation: low}}\n",
            id="some-domains-missing",
        ),
    ],
)
def test_a_malformed_rob_judgement_is_rejected(tmp_path: Path, rob: str) -> None:
    root = _write(tmp_path / "evidence", {**STUDIES, "S3": (STUDIES["S3"][0], rob)})

    with pytest.raises(EvidenceError):
        EvidenceStore(root).load(LMA)


def test_a_study_without_events_still_counts_where_the_stata_reml_model_pools_it(
    tmp_path: Path,
) -> None:
    # Stata-REML pools S4 (no events in either arm, 0.5 added to every cell); netmeta would
    # leave it out. Its RoB must still count, so with S4 unassessed nothing it feeds is rated.
    zero_events = ([("placebo", 0, 40), ("alfa", 0, 40)], "")
    root = _write(tmp_path / "evidence", {**STUDIES, "S4": zero_events})
    definition = root / LMA / "living-meta-analysis.yaml"
    definition.write_text(
        DEFINITION.replace("effects: random", "effects: random\n  style: stata-reml")
    )

    [outcome] = _snapshot(root)["outcomes"]

    assert outcome["notPooled"] == []
    rated = {(c["treatment"], c["versus"]): c["level"] for c in outcome["certainty"]}
    assert set(rated) == {("alfa", "placebo"), ("beta", "placebo"), ("beta", "alfa")}
    assert rated[("alfa", "placebo")] is None
