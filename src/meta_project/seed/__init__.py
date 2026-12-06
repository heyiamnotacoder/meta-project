"""`seed`: load a Seed Meta-analysis's published data for the evidence store (launch step 3),
and reproduce its published pooled estimates from that data (Seed Reproduction).

This is the only module that reads the Seed source files in `seed-sources/` (ADR-0004).
It never edits them. The only files it writes there are the ones we may not redistribute,
fetched byte for byte from their publisher into a git-ignored path (ADR-0018). What it
loads reaches the evidence store through `evidence`.
"""

from meta_project.seed._fetch import (
    RemoteCopy,
    SeedSourcesError,
    fetch_seed_sources,
    http_download,
    require_seed_sources,
)
from meta_project.seed._load import fetch_seed, load_seed, missing_seed_sources
from meta_project.seed._reproduce import matches, reproduce
from meta_project.seed._types import SeedLoad, SetAside

__all__ = [
    "RemoteCopy",
    "SeedLoad",
    "SeedSourcesError",
    "SetAside",
    "fetch_seed",
    "fetch_seed_sources",
    "http_download",
    "load_seed",
    "matches",
    "missing_seed_sources",
    "reproduce",
    "require_seed_sources",
]
