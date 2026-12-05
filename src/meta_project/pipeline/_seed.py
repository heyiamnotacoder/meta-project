"""Loading a Seed's data into the evidence store, for the Maintainer to check and sign off,
and reproducing the Seed's published estimates from it (Seed Reproduction)."""

from datetime import date
from pathlib import Path

from meta_project.evidence import EvidenceError, EvidenceStore, IncludedStudy, SeedReproduction
from meta_project.pipeline._site import analyse
from meta_project.seed import SeedLoad, load_seed, reproduce


def load_seed_into(
    store: EvidenceStore, living_meta_analysis_id: str, seed_sources: Path
) -> SeedLoad:
    """Write every study the Seed's data yields. Nothing is deleted, and nothing signed off
    is changed: the load stops instead and says why, for the Maintainer to look at."""
    state = store.load(living_meta_analysis_id)
    loaded = load_seed(state.definition, seed_sources)
    stale = {s.id for s in state.studies} - {s.id for s in loaded.studies}
    if stale:
        raise EvidenceError(
            f"{living_meta_analysis_id}: study files not in the Seed's data: {sorted(stale)}"
        )
    seed = state.definition.seed
    if seed is not None and seed.data_signed_off is not None:
        if _changed(state.studies, loaded):
            raise EvidenceError(
                f"{living_meta_analysis_id}: the loaded data were signed off on "
                f"{seed.data_signed_off.on}, and this load would change them. Remove "
                "seed.data_signed_off to reload, then sign off again."
            )
        return loaded
    for study in loaded.studies:
        store.write_study(living_meta_analysis_id, study)
    return loaded


def _changed(stored: tuple[IncludedStudy, ...], loaded: SeedLoad) -> bool:
    by_id = {s.id: s for s in stored}
    return any(by_id.get(s.id) != s for s in loaded.studies)


def reproduce_seed(
    store: EvidenceStore, living_meta_analysis_id: str, seed_sources: Path, today: date
) -> SeedReproduction:
    """Fit every Outcome from the loaded data, compare with the Seed's published pooled
    estimates, and record the result in the evidence store."""
    state = store.load(living_meta_analysis_id)
    if state.update_notes:
        raise EvidenceError(
            f"{living_meta_analysis_id}: the Seed Reproduction compares the Seed's own data "
            "with its results, and this Living Meta-analysis has been updated since."
        )
    fits = {o.outcome.id: o.fit for o in analyse(state).outcomes}
    reproduction = reproduce(state.definition, fits, seed_sources, today)
    store.write_seed_reproduction(living_meta_analysis_id, reproduction)
    return reproduction
