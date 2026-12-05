"""Which Seed's data is read by which code."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition, Trace
from meta_project.seed._cochrane_lax_2024 import (
    DATASET,
    TRACES,
    load_cochrane_lax_2024,
    published_cochrane_lax_2024,
)
from meta_project.seed._fetch import (
    Download,
    RemoteCopy,
    fetch_seed_sources,
    require_seed_sources,
)
from meta_project.seed._types import Published, SeedLoad


@dataclass(frozen=True)
class SeedDataset:
    folder: str
    """The Seed's folder in `seed-sources/`."""
    load: Callable[[Path, LivingMetaAnalysisDefinition], SeedLoad]
    """Reads the folder's data tables as Included Studies."""
    published: Callable[[Path, LivingMetaAnalysisDefinition], Mapping[str, Published]]
    """Reads the folder's published pooled estimates, by Outcome."""
    traces: Mapping[str, Trace]
    """Outcome id -> why its mismatched estimates differ, with the evidence."""
    remote: RemoteCopy | None = None
    """Set when the folder's files may not be redistributed: they are fetched from the
    publisher instead of committed (ADR-0017)."""

    def path(self, seed_sources: Path) -> Path:
        """The folder, with every file the loaders read present."""
        folder = seed_sources / self.folder
        if self.remote is not None:
            require_seed_sources(folder, self.remote)
        return folder


DATASETS: Mapping[str, SeedDataset] = {
    "https://doi.org/10.17605/OSF.IO/6UJGA": SeedDataset(
        DATASET,
        load_cochrane_lax_2024,
        published_cochrane_lax_2024,
        TRACES,
        # OSF sets no licence, so the workbooks stay out of the repository.
        RemoteCopy(manifest="osf-file-manifest.jsonl", under="osf/"),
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
    return found.load(found.path(seed_sources), definition)


def fetch_seed(
    definition: LivingMetaAnalysisDefinition, seed_sources: Path, download: Download
) -> tuple[str, ...]:
    """Fetch the Seed's uncommitted source files (ADR-0017). Returns the paths fetched;
    none when the Seed's files are all committed or already present."""
    found = dataset(definition)
    if found.remote is None:
        return ()
    return fetch_seed_sources(seed_sources / found.folder, found.remote, download)
