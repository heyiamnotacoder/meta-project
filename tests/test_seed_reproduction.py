"""Seed Reproduction: the Seed's published pooled estimates against ours (#9)."""

import json
import re
import shutil
from pathlib import Path

import pytest

from meta_project.evidence import (
    EvidenceStore,
    OutcomeReproduction,
    PublishedEstimate,
    ReproducedEstimate,
    Trace,
)
from meta_project.pipeline import build_site_data, main
from meta_project.seed import matches

REPO = Path(__file__).resolve().parent.parent
TOPICAL = "topical-ad"


@pytest.mark.parametrize(
    ("printed", "ours", "expected"),
    [
        ("1.55", 1.554, True),
        ("1.55", 1.561, False),  # more than 0.01 away
        ("35.90", 35.89, True),
        ("35.9", 35.97, True),  # printed to one decimal: within one unit of it
        ("35.9", 36.05, False),
        ("82.38", 82.15, False),
    ],
)
def test_a_match_is_within_001_or_the_precision_the_seed_printed(
    printed: str, ours: float, expected: bool
) -> None:
    assert matches(printed, ours) is expected


@pytest.fixture(scope="module")
def reproduced(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("evidence")
    shutil.copytree(REPO / "evidence" / TOPICAL, root / TOPICAL)
    main(
        [
            "--evidence",
            str(root),
            "seed-reproduce",
            TOPICAL,
            "--seed-sources",
            str(REPO / "seed-sources"),
        ]
    )
    return root


@pytest.mark.seed_workbooks
def test_the_seeds_estimates_are_reproduced_or_their_mismatches_traced(reproduced: Path) -> None:
    reproduction = EvidenceStore(reproduced).load(TOPICAL).seed_reproduction
    assert reproduction is not None
    by_outcome = {o.outcome: o for o in reproduction.outcomes}
    for outcome in (
        "withdrawals-adverse-events",
        "pigmentation-changes",
        "skin-thinning",
        "patient-symptoms-binary",
    ):
        assert by_outcome[outcome].matched == len(by_outcome[outcome].estimates) > 0, outcome
    assert reproduction.accounted_for


def test_a_mismatch_no_trace_names_is_not_accounted_for() -> None:
    def estimate(treatment: str, matches: bool) -> ReproducedEstimate:
        return ReproducedEstimate(
            PublishedEstimate(treatment, "1.50", "1.20", "1.90"), 1.6, 1.2, 1.9, matches
        )

    outcome = OutcomeReproduction(
        outcome="itch",
        source="seed-sources/x/SoF.xlsx",
        estimates=(estimate("a", False), estimate("b", False), estimate("c", True)),
        trace=Trace(why="a's trials differ", treatments=("a",)),
    )

    assert outcome.untraced == ("b",)
    assert not outcome.accounted_for


@pytest.mark.seed_workbooks
def test_a_signed_off_and_reproduced_seed_goes_live_with_its_citation_and_no_arm_data(
    reproduced: Path, tmp_path: Path
) -> None:
    evidence = tmp_path / "evidence"
    shutil.copytree(reproduced, evidence)
    definition = evidence / TOPICAL / "living-meta-analysis.yaml"
    # The page as published once registered: whatever launch step the repository's pilot
    # has reached, a Proof of Concept is kept off the site (ADR-0021).
    text = re.sub(r"^(proof_of_concept|prospero):.*\n", "", definition.read_text(), flags=re.M)
    text = re.sub(r"^  data_signed_off:.*\n", "", text, flags=re.M)
    definition.write_text(
        text.replace(
            "  republish: derived-estimates-only\n",
            "  republish: derived-estimates-only\n  data_signed_off: {by: M, date: 2026-12-04}\n",
        )
    )

    build_site_data(evidence, tmp_path / "site")

    [topical] = json.loads((tmp_path / "site" / "snapshot.json").read_text())["livingMetaAnalyses"]
    assert topical["seed"]["doi"] == "10.1002/14651858.CD015064.pub2"
    assert "derived estimates" in topical["seed"]["licence"]
    assert len(topical["seed"]["reproduction"]) == 9
    # The licence allows derived estimates and citations only: studies are listed by
    # citation, never with their arm counts.
    assert {key for study in topical["studies"] for key in study} == {
        "id",
        "label",
        "report",
        "registryIds",
    }
