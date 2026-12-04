"""Which loader reads which Seed's data."""

from collections.abc import Callable, Mapping
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition
from meta_project.seed._cochrane_lax_2024 import load_cochrane_lax_2024
from meta_project.seed._types import SeedLoad

Loader = Callable[[Path, LivingMetaAnalysisDefinition], SeedLoad]
"""Reads its Seed's folder under the `seed-sources/` folder it is given."""

LOADERS: Mapping[str, Loader] = {
    "https://doi.org/10.17605/OSF.IO/6UJGA": load_cochrane_lax_2024,
}
"""A Seed's published data (`seed.data` in the definition) -> the loader that reads it."""


def load_seed(definition: LivingMetaAnalysisDefinition, seed_sources: Path) -> SeedLoad:
    """Load the Seed's data for `definition`. `seed_sources` is the `seed-sources/` folder."""
    if definition.seed is None:
        raise EvidenceError(f"{definition.id} has no Seed Meta-analysis")
    loader = LOADERS.get(definition.seed.data)
    if loader is None:
        raise EvidenceError(f"{definition.id}: no loader for Seed data {definition.seed.data}")
    return loader(seed_sources, definition)
