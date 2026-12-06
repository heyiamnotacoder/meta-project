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
    TRACES as DRUCKER_TRACES,
)
from meta_project.seed._drucker_2024 import (
    load_drucker_2024,
    published_drucker_2024,
)
from meta_project.seed._fetch import (
    Download,
    RemoteCopy,
    SeedSourcesError,
    fetch_seed_sources,
    require_seed_sources,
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
    remote: RemoteCopy | None = None
    """Set when the folder's files may not be redistributed: they are fetched from the
    publisher instead of committed (ADR-0018)."""

    def checked_folder(self, seed_sources: Path) -> Path:
        """The folder. Raises `SeedSourcesError` if fetched files are missing."""
        folder = seed_sources / self.folder
        if self.remote is not None:
            require_seed_sources(folder, self.remote)
        return folder


DATASETS: Mapping[str, SeedDataset] = {
    "https://doi.org/10.17605/OSF.IO/6UJGA": SeedDataset(
        COCHRANE_LAX_2024,
        load_cochrane_lax_2024,
        published_cochrane_lax_2024,
        TRACES,
        # OSF sets no licence, so the workbooks stay out of the repository.
        RemoteCopy(manifest="osf-file-manifest.jsonl", under="osf/"),
    ),
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC11255974/": SeedDataset(
        DRUCKER_2024, load_drucker_2024, published_drucker_2024, DRUCKER_TRACES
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
    return found.load(found.checked_folder(seed_sources), definition)


def missing_seed_sources(seed_sources: Path) -> tuple[str, ...]:
    """The folders of every Seed whose fetched files are not all present (ADR-0018)."""
    missing = []
    for found in DATASETS.values():
        try:
            found.checked_folder(seed_sources)
        except SeedSourcesError:
            missing.append(found.folder)
    return tuple(missing)


def fetch_seed(
    definition: LivingMetaAnalysisDefinition, seed_sources: Path, download: Download
) -> tuple[str, ...]:
    """Fetch the Seed's uncommitted source files (ADR-0018). Returns the paths fetched;
    none when the Seed's files are all committed or already present."""
    found = dataset(definition)
    if found.remote is None:
        return ()
    return fetch_seed_sources(seed_sources / found.folder, found.remote, download)
