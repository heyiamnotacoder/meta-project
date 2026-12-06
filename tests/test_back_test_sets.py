"""Every committed back-test set loads and points at studies that exist, so a real run
(which costs model calls) never fails on a typo in the set."""

from pathlib import Path

import pytest

from meta_project.benchmark import SeedStudy, load_back_test_set
from meta_project.evidence import EvidenceStore, IncludedStudy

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


@pytest.mark.parametrize("path", SETS, ids=[p.stem for p in SETS])
def test_committed_back_test_set_ties_each_study_to_its_own_seed_data(path: Path) -> None:
    """A study's `evidenceStudy` is the Seed's data for that trial, and a trial whose Seed data
    is loaded names it, so its extraction is scored. Checked where the study files carry
    identifiers (the topical Seed's don't)."""
    back_test = load_back_test_set(path)
    studies = {
        s.id: s
        for s in EvidenceStore(ROOT / "evidence").load(back_test.living_meta_analysis_id).studies
    }

    for seed_study in back_test.studies:
        if seed_study.evidence_study is not None:
            loaded = studies[seed_study.evidence_study]
            if _identifiers_on_file(loaded):
                assert _identifiers_on_file(loaded) & _identifiers_in_set(seed_study), (
                    seed_study.label
                )
        elif seed_study.seed_decision == "include":
            unnamed = [
                s.id for s in studies.values() if _registrations(s) & set(seed_study.registry_ids)
            ]
            assert not unnamed, f"{seed_study.label} has Seed data: {unnamed}"


def test_each_living_meta_analysis_with_a_seed_has_a_back_test_set() -> None:
    store = EvidenceStore(ROOT / "evidence")
    with_seed = {
        path.parent.name
        for path in (ROOT / "evidence").glob("*/living-meta-analysis.yaml")
        if store.load(path.parent.name).definition.seed is not None
    }

    assert with_seed == {load_back_test_set(p).living_meta_analysis_id for p in SETS}


def _identifiers_on_file(study: IncludedStudy) -> set[str]:
    return {*([study.pmid] if study.pmid else []), *_registrations(study)}


def _registrations(study: IncludedStudy) -> set[str]:
    return set(study.registry_ids)


def _identifiers_in_set(study: SeedStudy) -> set[str]:
    return {*study.pmids, *study.registry_ids}
