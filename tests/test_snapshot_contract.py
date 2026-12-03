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


def test_skeleton_snapshot_passes_the_schema_and_shows_netmeta_estimates(tmp_path: Path) -> None:
    build_site_data(evidence_root=REPO / "evidence", out_dir=tmp_path)

    snapshot = json.loads((tmp_path / "snapshot.json").read_text())
    jsonschema.validate(snapshot, SCHEMA)

    [skeleton] = snapshot["livingMetaAnalyses"]
    [outcome] = skeleton["outcomes"]
    assert outcome["studyCount"] == 4
    assert outcome["reference"]["id"] == "placebo"
    shown = {e["treatment"]["id"]: e for e in outcome["estimates"]}
    for ref in NETMETA["random"]:
        estimate = shown[ref["treatment"]]
        assert estimate["estimate"] == pytest.approx(math.exp(ref["log_or"]), abs=0.01)
        assert estimate["lower"] == pytest.approx(math.exp(ref["lower"]), abs=0.01)
        assert estimate["upper"] == pytest.approx(math.exp(ref["upper"]), abs=0.01)


def test_a_snapshot_that_breaks_the_schema_is_never_written(tmp_path: Path) -> None:
    broken: Any = {"schemaVersion": 1, "livingMetaAnalyses": [{"id": "x"}]}

    with pytest.raises(SnapshotSchemaError):
        write_snapshot(broken, tmp_path)

    assert not (tmp_path / "snapshot.json").exists()


def test_the_prisma_counts_on_the_site_equal_the_screening_ledger_totals(tmp_path: Path) -> None:
    build_site_data(evidence_root=REPO / "evidence", out_dir=tmp_path)

    [skeleton] = json.loads((tmp_path / "snapshot.json").read_text())["livingMetaAnalyses"]
    ledger_file = REPO / "evidence" / "skeleton-demo" / "screening-ledger.jsonl"
    ledger = [json.loads(line) for line in ledger_file.read_text().splitlines()]
    final = [e["eligibility"]["decision"] if e["eligibility"] else "exclude" for e in ledger]
    assessed = [e for e in ledger if e["eligibility"]]

    screening = skeleton["screening"]
    assert screening["lastUpdated"] == max(e["screened_on"] for e in ledger)
    assert screening["prisma"] == {
        "recordsScreened": len(ledger),
        "excludedAtTriage": len(ledger) - len(assessed),
        "assessedForEligibility": len(assessed),
        "excludedAtEligibility": final.count("exclude") - (len(ledger) - len(assessed)),
        "exclusionReasons": screening["prisma"]["exclusionReasons"],
        "awaitingHumanDecision": final.count("uncertain"),
        "eligible": final.count("include"),
    }
    reasons = screening["prisma"]["exclusionReasons"]
    assert sum(r["count"] for r in reasons) == screening["prisma"]["excludedAtEligibility"]
