"""Network growth rules (#15): how the analysis treats evidence that can't (yet) be pooled.

Checked from the evidence store to the schema-checked site snapshot, because what the
reader sees is the behaviour: which Outcomes a study entered, and which Included Studies
are listed as not pooled, with the reason.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from meta_project.evidence import EvidenceError, EvidenceStore
from meta_project.pipeline import build_site_data

LMA = "growth"

DEFINITION = f"""\
id: {LMA}
title: Growth test
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - {{id: placebo, name: Placebo}}
  - {{id: alfa, name: Alfadrug}}
  - {{id: beta, name: Betadrug}}
  - {{id: gamma, name: Gammadrug}}
  - {{id: delta, name: Deltadrug}}
outcomes:
  - {{id: response, name: Response, kind: binary, effect_measure: OR, better: higher}}
  - {{id: remission, name: Remission, kind: binary, effect_measure: OR, better: higher}}
  - {{id: sae, name: Serious adverse events, kind: binary, effect_measure: OR, better: lower}}
  - {{id: itch, name: Itch, kind: binary, effect_measure: OR, better: higher}}
"""

Arms = list[tuple[str, int, int]]
# Two placebo-controlled trials that report every Outcome except itch.
BASE: dict[str, dict[str, Any]] = {
    "S1": {o: [("placebo", 10, 100), ("alfa", 25, 100)] for o in ("response", "remission", "sae")},
    "S2": {o: [("placebo", 12, 90), ("beta", 20, 95)] for o in ("response", "remission", "sae")},
}
ISLAND: Arms = [("gamma", 15, 60), ("delta", 9, 60)]
"""Two active drugs that no other trial links to placebo."""


def _write(root: Path, studies: dict[str, dict[str, Any]]) -> Path:
    """An evidence store with one Living Meta-analysis. Each study maps Outcome ids to arms,
    plus optional `not_extractable` / `unusable_design` maps of Outcome id to a sentence."""
    folder = root / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    for study_id, study in studies.items():
        lines = [f"id: {study_id}", f"label: Trial {study_id}", "outcomes:"]
        for key, value in study.items():
            if key in ("not_extractable", "unusable_design"):
                continue
            lines.append(f"  {key}:")
            lines += [f"    - {{treatment: {t}, events: {e}, total: {n}}}" for t, e, n in value]
        for key in ("not_extractable", "unusable_design"):
            if key in study:
                lines.append(f"{key}:")
                lines += [f"  {o}: {sentence}" for o, sentence in study[key].items()]
        (folder / "studies" / f"{study_id}.yaml").write_text("\n".join(lines) + "\n")
    return root


def _outcomes(evidence_root: Path) -> dict[str, dict[str, Any]]:
    """Build the site snapshot (schema-checked on write) and return its Outcomes by id."""
    out = build_site_data(evidence_root, evidence_root.parent / f"{evidence_root.name}-site")
    [analysis] = json.loads(out.read_text())["livingMetaAnalyses"]
    return {o["id"]: o for o in analysis["outcomes"]}


def _not_pooled(outcome: dict[str, Any]) -> list[tuple[str, str]]:
    return [(entry["study"]["id"], entry["reason"]) for entry in outcome["notPooled"]]


def test_a_study_enters_only_the_outcomes_it_reports_and_the_rest_are_listed_with_why(
    tmp_path: Path,
) -> None:
    # S3 has data for response, reports remission and sae without usable data, no itch.
    s3 = {
        "response": [("placebo", 8, 80), ("alfa", 22, 82)],
        "not_extractable": {"remission": "Only a p-value is reported."},
        "unusable_design": {"sae": "Crossover trial with neither paired nor first-period data."},
    }
    outcomes = _outcomes(_write(tmp_path / "evidence", {**BASE, "S3": s3}))

    assert outcomes["response"]["studyCount"] == 3
    assert _not_pooled(outcomes["response"]) == []
    assert outcomes["remission"]["studyCount"] == 2
    assert outcomes["remission"]["notPooled"] == [
        {
            "study": {"id": "S3", "label": "Trial S3"},
            "reason": "data-not-extractable",
            "reasonLabel": "Reported, data not extractable",
            "detail": "Only a p-value is reported.",
        }
    ]
    assert outcomes["sae"]["studyCount"] == 2
    assert _not_pooled(outcomes["sae"]) == [("S3", "unusable-design")]
    assert outcomes["itch"]["notPooled"] == []


def test_a_trial_that_does_not_connect_is_listed_until_a_linking_trial_brings_it_in(
    tmp_path: Path,
) -> None:
    linking: Arms = [("placebo", 7, 70), ("gamma", 21, 70)]
    before = _outcomes(_write(tmp_path / "before", {**BASE, "S3": {"response": ISLAND}}))
    after = _outcomes(
        _write(
            tmp_path / "after", {**BASE, "S3": {"response": ISLAND}, "S4": {"response": linking}}
        )
    )

    response = before["response"]
    assert _not_pooled(response) == [("S3", "not-connected")]
    assert response["notPooled"][0]["reasonLabel"] == "Not connected to the network"
    assert response["studyCount"] == 2
    assert {e["treatment"]["id"] for e in response["estimates"]} == {"alfa", "beta"}
    pooled = {n["treatment"]["id"]: n["pooled"] for n in response["network"]["treatments"]}
    assert pooled == {"placebo": True, "alfa": True, "beta": True, "gamma": False, "delta": False}

    response = after["response"]
    assert _not_pooled(response) == []
    assert response["studyCount"] == 4
    assert {e["treatment"]["id"] for e in response["estimates"]} == {
        "alfa",
        "beta",
        "gamma",
        "delta",
    }


def test_an_outcome_that_nothing_connects_to_the_reference_lists_its_studies_without_estimates(
    tmp_path: Path,
) -> None:
    # Only S3 reports itch, and it compares two active drugs.
    outcomes = _outcomes(_write(tmp_path / "evidence", {**BASE, "S3": {"itch": ISLAND}}))

    itch = outcomes["itch"]
    assert itch["studyCount"] == 0
    assert (itch["model"], itch["ranking"], itch["estimates"], itch["league"]) == (
        None,
        None,
        [],
        [],
    )
    assert _not_pooled(itch) == [("S3", "not-connected")]
    assert not any(n["pooled"] for n in itch["network"]["treatments"])
    assert outcomes["response"]["studyCount"] == 2


@pytest.mark.parametrize(
    "s3",
    [
        pytest.param(
            {"response": ISLAND, "not_extractable": {"response": "No numbers."}},
            id="data for an Outcome also marked not extractable",
        ),
        pytest.param(
            {
                "not_extractable": {"sae": "No numbers."},
                "unusable_design": {"sae": "Cluster trial, no ICC."},
            },
            id="an Outcome given two reasons",
        ),
        pytest.param(
            {"response": ISLAND, "unusable_design": {"pruritus": "Cluster trial, no ICC."}},
            id="an unknown Outcome",
        ),
        pytest.param(
            {"response": ISLAND, "not_extractable": {"sae": "''"}},
            id="no sentence for the reader",
        ),
    ],
)
def test_a_contradictory_reported_without_data_mark_is_refused(
    tmp_path: Path, s3: dict[str, Any]
) -> None:
    _write(tmp_path, {**BASE, "S3": s3})

    with pytest.raises(EvidenceError):
        EvidenceStore(tmp_path).load(LMA)
