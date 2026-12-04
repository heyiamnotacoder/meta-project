"""Seam 3: the JSON contract between the Python pipeline and the site."""

import json
import math
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from meta_project.pipeline import build_site_data
from meta_project.reporting import SnapshotSchemaError, write_snapshot

REPO = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((REPO / "schema" / "snapshot.schema.json").read_text())
NETMETA = json.loads((REPO / "tests" / "fixtures" / "netmeta" / "skeleton.json").read_text())
# I² = (Q - df) / Q from the same netmeta run.
NETMETA_I2 = (NETMETA["Q"] - NETMETA["df"]) / NETMETA["Q"]


def test_skeleton_snapshot_passes_the_schema_and_shows_netmeta_estimates(tmp_path: Path) -> None:
    build_site_data(evidence_root=REPO / "evidence", out_dir=tmp_path)

    snapshot = json.loads((tmp_path / "snapshot.json").read_text())
    jsonschema.validate(snapshot, SCHEMA)

    [skeleton] = snapshot["livingMetaAnalyses"]
    [outcome] = skeleton["outcomes"]
    assert outcome["studyCount"] == 4
    assert [(s["id"], s["report"]) for s in skeleton["studies"]] == [
        ("DEMO-1", "journal_publication"),
        ("DEMO-2", "journal_publication"),
        ("DEMO-3", "journal_publication"),
        ("DEMO-4", "registry_result"),
    ]
    assert outcome["reference"]["id"] == "placebo"
    shown = {e["treatment"]["id"]: e for e in outcome["estimates"]}
    for ref in NETMETA["random"]:
        estimate = shown[ref["treatment"]]
        assert estimate["estimate"] == pytest.approx(math.exp(ref["log_or"]), abs=0.01)
        assert estimate["lower"] == pytest.approx(math.exp(ref["lower"]), abs=0.01)
        assert estimate["upper"] == pytest.approx(math.exp(ref["upper"]), abs=0.01)


def test_skeleton_snapshot_has_what_the_network_diagram_league_table_and_rankings_need(
    tmp_path: Path,
) -> None:
    build_site_data(evidence_root=REPO / "evidence", out_dir=tmp_path)

    [outcome] = json.loads((tmp_path / "snapshot.json").read_text())["livingMetaAnalyses"][0][
        "outcomes"
    ]
    nodes = {n["treatment"]["id"]: n for n in outcome["network"]["treatments"]}
    assert set(nodes) == {"placebo", "alfadrug", "betadrug"}
    assert nodes["alfadrug"]["studyCount"] == 3
    assert nodes["alfadrug"]["participants"] == 100 + 118 + 105
    assert all(n["pooled"] for n in nodes.values())
    edges = {
        tuple(sorted(e["treatments"])): e["studyCount"] for e in outcome["network"]["comparisons"]
    }
    assert edges == {
        ("alfadrug", "placebo"): 2,
        ("betadrug", "placebo"): 1,
        ("alfadrug", "betadrug"): 1,
    }

    # Every ordered pair, and reciprocal: B vs A is 1 / (A vs B).
    league = {(c["treatment"], c["versus"]): c for c in outcome["league"]}
    assert len(league) == 3 * 2
    forward, backward = league[("alfadrug", "betadrug")], league[("betadrug", "alfadrug")]
    assert forward["estimate"] == pytest.approx(1 / backward["estimate"])
    assert forward["lower"] == pytest.approx(1 / backward["upper"])

    assert outcome["ranking"]["method"] == "P-score"
    assert [s["treatment"] for s in outcome["ranking"]["scores"]][-1] == "placebo"
    assert outcome["model"]["i2"] == pytest.approx(NETMETA_I2, abs=0.02)


def test_a_snapshot_that_breaks_the_schema_is_never_written(tmp_path: Path) -> None:
    broken: Any = {"schemaVersion": 1, "livingMetaAnalyses": [{"id": "x"}]}

    with pytest.raises(SnapshotSchemaError):
        write_snapshot(broken, tmp_path)

    assert not (tmp_path / "snapshot.json").exists()


def test_the_prisma_counts_on_the_site_equal_the_screening_ledger_totals(tmp_path: Path) -> None:
    build_site_data(evidence_root=REPO / "evidence", out_dir=tmp_path)

    [skeleton] = json.loads((tmp_path / "snapshot.json").read_text())["livingMetaAnalyses"]
    # The skeleton's hand-written ledger: 8 records, 1 preprint rejected by rule, 3 excluded
    # at triage; of the 4 assessed, 1 eligible, 1 uncertain, and 1 each excluded for
    # population and for comparator.
    assert skeleton["screening"] == {
        "lastUpdated": "2026-11-28",
        "prisma": {
            "recordsScreened": 8,
            "excludedAsPreprints": 1,
            "excludedAtTriage": 3,
            "assessedForEligibility": 4,
            "excludedAtEligibility": 2,
            "exclusionReasons": [
                {"category": "wrong_population", "label": "Ineligible population", "count": 1},
                {"category": "wrong_comparator", "label": "Ineligible comparator", "count": 1},
            ],
            "awaitingHumanDecision": 1,
            "eligible": 1,
        },
    }
