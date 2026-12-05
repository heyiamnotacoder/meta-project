"""Every committed back-test set loads and points at studies that exist, so a real run
(which costs model calls) never fails on a typo in the set."""

from pathlib import Path

import pytest

from meta_project.benchmark import load_back_test_set
from meta_project.evidence import EvidenceStore

ROOT = Path(__file__).resolve().parents[1]
SETS = sorted((ROOT / "benchmark" / "back-tests").glob("*.json"))


@pytest.mark.parametrize("path", SETS, ids=[p.stem for p in SETS])
def test_committed_back_test_set_names_real_studies(path: Path) -> None:
    back_test = load_back_test_set(path)
    state = EvidenceStore(ROOT / "evidence").load(back_test.living_meta_analysis_id)

    study_ids = {study.id for study in state.studies}
    named = {s.evidence_study for s in back_test.studies if s.evidence_study is not None}
    assert named <= study_ids
    assert (back_test.queries is None) != (state.definition.search is None)
