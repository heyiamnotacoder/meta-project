"""Seam 3: the JSON contract between the Python pipeline and the site."""

import json
import math
import shutil
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from meta_project.pipeline import build_site_data
from meta_project.reporting import SnapshotSchemaError, write_snapshot

REPO = Path(__file__).resolve().parent.parent
SKELETONS = ("skeleton-demo", "skeleton-bayesian")
SCHEMA = json.loads((REPO / "schema" / "snapshot.schema.json").read_text())
NETMETA = json.loads((REPO / "tests" / "fixtures" / "netmeta" / "skeleton.json").read_text())
# I² = (Q - df) / Q from the same netmeta run.
NETMETA_I2 = (NETMETA["Q"] - NETMETA["df"]) / NETMETA["Q"]


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The site snapshot built from the repository's Skeletons, built once. Only the
    Skeletons are copied: they leave the site once a pilot is published (ADR-0016)."""
    evidence, out_dir = tmp_path_factory.mktemp("evidence"), tmp_path_factory.mktemp("site-data")
    for skeleton in SKELETONS:
        shutil.copytree(REPO / "evidence" / skeleton, evidence / skeleton)
    build_site_data(evidence_root=evidence, out_dir=out_dir)
    built: dict[str, Any] = json.loads((out_dir / "snapshot.json").read_text())
    return built


def _living_meta_analysis(snapshot: dict[str, Any], lma_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(a for a in snapshot["livingMetaAnalyses"] if a["id"] == lma_id)
    return found


def test_skeleton_snapshot_passes_the_schema_and_shows_netmeta_estimates(
    snapshot: dict[str, Any],
) -> None:
    jsonschema.validate(snapshot, SCHEMA)

    skeleton = _living_meta_analysis(snapshot, "skeleton-demo")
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
    snapshot: dict[str, Any],
) -> None:
    [outcome] = _living_meta_analysis(snapshot, "skeleton-demo")["outcomes"]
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


def test_bayesian_skeleton_snapshot_shows_credible_intervals_and_sucra(
    snapshot: dict[str, Any],
) -> None:
    bayesian = _living_meta_analysis(snapshot, "skeleton-bayesian")
    [outcome] = bayesian["outcomes"]

    assert bayesian["framework"] == "bayesian"
    assert outcome["interval"] == "credible"
    assert outcome["model"]["i2"] is None
    assert {e["treatment"]["id"] for e in outcome["estimates"]} == {"gammadrug", "deltadrug"}
    for e in outcome["estimates"]:
        assert e["lower"] < e["estimate"] < e["upper"]
    assert outcome["ranking"]["method"] == "SUCRA"
    assert [s["treatment"] for s in outcome["ranking"]["scores"]][-1] == "placebo"
    assert len(outcome["league"]) == 3 * 2


def test_a_snapshot_that_breaks_the_schema_is_never_written(tmp_path: Path) -> None:
    broken: Any = {"schemaVersion": 1, "livingMetaAnalyses": [{"id": "x"}]}

    with pytest.raises(SnapshotSchemaError):
        write_snapshot(broken, tmp_path)

    assert not (tmp_path / "snapshot.json").exists()


def test_the_prisma_counts_on_the_site_equal_the_screening_ledger_totals(
    snapshot: dict[str, Any],
) -> None:
    skeleton = _living_meta_analysis(snapshot, "skeleton-demo")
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
