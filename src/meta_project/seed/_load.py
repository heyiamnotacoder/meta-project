"""Which Seed's data is read by which code."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition, Trace
from meta_project.seed._cochrane_lax_2024 import (
    DATASET as COCHRANE_LAX_2024,
)
from meta_project.seed._cochrane_lax_2024 import (
    TRACES,
    load_cochrane_lax_2024,
    published_cochrane_lax_2024,
)
from meta_project.seed._drucker_2024 import (
    DATASET as DRUCKER_2024,
)
from meta_project.seed._drucker_2024 import (
    load_drucker_2024,
    published_drucker_2024,
)
from meta_project.seed._types import NotPublished, Published, SeedLoad


@dataclass(frozen=True)
class SeedDataset:
    folder: str
    """The Seed's folder in `seed-sources/`."""
    load: Callable[[Path, LivingMetaAnalysisDefinition], SeedLoad]
    """Reads the folder's data tables as Included Studies."""
    published: Callable[
        [Path, LivingMetaAnalysisDefinition], Mapping[str, Published | NotPublished]
    ]
    """Reads the folder's published pooled estimates, by Outcome."""
    traces: Mapping[str, Trace]
    """Outcome id -> why its mismatched estimates differ, with the evidence."""


DATASETS: Mapping[str, SeedDataset] = {
    "https://doi.org/10.17605/OSF.IO/6UJGA": SeedDataset(
        COCHRANE_LAX_2024, load_cochrane_lax_2024, published_cochrane_lax_2024, TRACES
    ),
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC11255974/": SeedDataset(
        DRUCKER_2024, load_drucker_2024, published_drucker_2024, {}
    ),
}
"""A Seed's published data (`seed.data` in the definition) -> the code that reads it."""


def dataset(definition: LivingMetaAnalysisDefinition) -> SeedDataset:
    if definition.seed is None:
        raise EvidenceError(f"{definition.id} has no Seed Meta-analysis")
    found = DATASETS.get(definition.seed.data)
    if found is None:
        raise EvidenceError(f"{definition.id}: no loader for Seed data {definition.seed.data}")
    return found


def load_seed(definition: LivingMetaAnalysisDefinition, seed_sources: Path) -> SeedLoad:
    """Load the Seed's data for `definition`. `seed_sources` is the `seed-sources/` folder."""
    found = dataset(definition)
    return found.load(seed_sources / found.folder, definition)
