"""RoB 2 per study and Outcome (or a Seed's RoB 1 per study), and certainty per comparison,
from the evidence store to the schema-checked site snapshot (#19, ADR-0012).

A Seed study keeps the Seed's own judgement. A study the pipeline included carries the
Pipeline Version that extracted and judged it. The certainty rules themselves are in
`test_certainty`; here it is checked that every comparison the site shows has a rating built
from the stored judgements.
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
rob2:
  response:
    overall: some-concerns
    domains:
      randomisation: low
      deviations_from_intended_interventions: some-concerns
      missing_outcome_data: low
      measurement_of_the_outcome: low
      selection_of_the_reported_result: low
"""
PIPELINE_ROB = """\
rob2:
  response:
    overall: high
    domains:
      randomisation: low
      deviations_from_intended_interventions: low
      missing_outcome_data: high
      measurement_of_the_outcome: low
      selection_of_the_reported_result: some-concerns
extraction:
  record: pubmed:1
  source_kind: abstract
  source_ref: pubmed:1
  extracted_on: 2026-12-04
  pipeline_version: extraction-v1 (claude-opus-5-5)
  model: claude-opus-5-5
"""
SEED_ROB_1 = """\
rob1:
  domains:
    random_sequence_generation: low
    allocation_concealment: unclear
    blinding_of_participants_and_personnel: low
    blinding_of_outcome_assessment: low
    incomplete_outcome_data: low
    selective_reporting: low
    other_bias: low
  support:
    allocation_concealment: Not described.
"""
DERIVED_OVERALL = """\
rob2:
  response:
    overall: low
    overall_derived: true
    domains: {randomisation: low}
"""

STUDIES = {
    "S1": ([("placebo", 10, 100), ("alfa", 25, 100)], SEED_ROB),
    "S2": ([("placebo", 12, 90), ("beta", 20, 95)], DERIVED_OVERALL),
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


def _rob(outcome: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["study"]["id"]: r for r in outcome["riskOfBias"]}


def test_each_study_shows_its_rob_2_judgement_for_the_outcome_and_who_made_it(
    tmp_path: Path,
) -> None:
    [outcome] = _snapshot(_write(tmp_path / "evidence", STUDIES))["outcomes"]

    rob = _rob(outcome)
    assert rob["S1"] == {
        "study": {"id": "S1", "label": "Trial S1"},
        "overall": "some-concerns",
        "overallDerived": False,
        "domains": [
            {"domain": "randomisation", "level": "low", "support": None},
            {
                "domain": "deviations_from_intended_interventions",
                "level": "some-concerns",
                "support": None,
            },
            {"domain": "missing_outcome_data", "level": "low", "support": None},
            {"domain": "measurement_of_the_outcome", "level": "low", "support": None},
            {"domain": "selection_of_the_reported_result", "level": "low", "support": None},
        ],
        "assessedBy": "seed",
        "pipelineVersion": None,
        "tool": "rob2",
    }
    assert rob["S2"]["overallDerived"] is True
    # A study the pipeline included was judged by the Pipeline Version that extracted it.
    assert rob["S3"]["assessedBy"] == "pipeline"
    assert rob["S3"]["pipelineVersion"] == "extraction-v1 (claude-opus-5-5)"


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

    [outcome] = analysis["outcomes"]
    assert (_rob(outcome)["S3"]["overall"], _rob(outcome)["S3"]["tool"]) == (None, None)
    # S3 (the alfa-beta trial) is in every comparison of this closed loop.
    assert {c["level"] for c in outcome["certainty"]} == {None}


def test_a_seed_study_judged_with_rob_1_shows_it_and_its_overall_feeds_certainty(
    tmp_path: Path,
) -> None:
    # The user's decision (#10): the Seed's RoB 1 is kept as given; certainty reads an
    # overall by the Cochrane rule, an unclear domain counting as some concerns.
    studies = {**STUDIES, "S3": (STUDIES["S3"][0], SEED_ROB_1)}

    [outcome] = _snapshot(_write(tmp_path / "evidence", studies))["outcomes"]

    s3 = _rob(outcome)["S3"]
    assert (s3["tool"], s3["overall"], s3["overallDerived"]) == ("rob1", "unclear", True)
    assert s3["domains"][1] == {
        "domain": "allocation_concealment",
        "level": "unclear",
        "support": "Not described.",
    }
    assert s3["domains"][0]["domain"] == "random_sequence_generation"
    assert None not in {c["level"] for c in outcome["certainty"]}
    reasons = {c["domains"]["withinStudyBias"]["reason"] for c in outcome["certainty"]}
    assert any("at unclear risk" in reason for reason in reasons)


def test_a_rob_2_judgement_for_the_outcome_wins_over_a_seeds_rob_1_for_the_study(
    tmp_path: Path,
) -> None:
    studies = {**STUDIES, "S1": (STUDIES["S1"][0], SEED_ROB + SEED_ROB_1)}

    [outcome] = _snapshot(_write(tmp_path / "evidence", studies))["outcomes"]

    assert (_rob(outcome)["S1"]["tool"], _rob(outcome)["S1"]["overall"]) == (
        "rob2",
        "some-concerns",
    )


@pytest.mark.parametrize(
    "rob",
    [
        pytest.param("rob2: {response: {overall: unclear}}\n", id="not-a-rob-2-level"),
        pytest.param(
            "rob2: {response: {overall: low, domains: {blinding: low}}}\n", id="not-a-rob-2-domain"
        ),
    ],
)
def test_a_malformed_rob_2_judgement_is_rejected(tmp_path: Path, rob: str) -> None:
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
