"""Which loader reads which Seed's data."""

from collections.abc import Callable, Mapping
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition
from meta_project.seed._cochrane_lax_2024 import DATASET as COCHRANE_LAX_2024
from meta_project.seed._cochrane_lax_2024 import load_cochrane_lax_2024
from meta_project.seed._types import SeedLoad

_Loader = Callable[[Path, LivingMetaAnalysisDefinition], SeedLoad]

LOADERS: Mapping[str, tuple[str, _Loader]] = {
    "https://doi.org/10.17605/OSF.IO/6UJGA": (COCHRANE_LAX_2024, load_cochrane_lax_2024),
}
"""A Seed's published data (`seed.data` in the definition) -> (its folder in
`seed-sources/`, relative to the repository root, and the loader that reads it)."""


def load_seed(definition: LivingMetaAnalysisDefinition, seed_sources: Path) -> SeedLoad:
    """Load the Seed's data for `definition`. `seed_sources` is the `seed-sources/` folder."""
    if definition.seed is None:
        raise EvidenceError(f"{definition.id} has no Seed Meta-analysis")
    if definition.seed.data not in LOADERS:
        raise EvidenceError(f"{definition.id}: no loader for Seed data {definition.seed.data}")
    dataset, loader = LOADERS[definition.seed.data]
    return loader(seed_sources / dataset.removeprefix("seed-sources/"), definition)
