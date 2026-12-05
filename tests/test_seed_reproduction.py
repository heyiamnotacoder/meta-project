"""Seed Reproduction: the Seed's published pooled estimates against ours (#9)."""

import json
import shutil
from pathlib import Path

import pytest

from meta_project.evidence import EvidenceStore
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


def test_a_signed_off_and_reproduced_seed_goes_live_with_its_citation_and_no_arm_data(
    reproduced: Path, tmp_path: Path
) -> None:
    definition = reproduced / TOPICAL / "living-meta-analysis.yaml"
    definition.write_text(
        definition.read_text().replace(
            "  republish: derived-estimates-only\n",
            "  republish: derived-estimates-only\n  data_signed_off: {by: M, date: 2026-12-04}\n",
        )
    )

    build_site_data(reproduced, tmp_path)

    snapshot = (tmp_path / "snapshot.json").read_text()
    [topical] = json.loads(snapshot)["livingMetaAnalyses"]
    assert topical["seed"]["doi"] == "10.1002/14651858.CD015064.pub2"
    assert "derived estimates" in topical["seed"]["licence"]
    assert len(topical["seed"]["reproduction"]) == 7
    assert '"events"' not in snapshot
