"""`seed`: load a Seed Meta-analysis's published data for the evidence store (launch step 3),
and reproduce its published pooled estimates from that data (Seed Reproduction).

This is the only module that reads the Seed source files in `seed-sources/` (ADR-0004).
It never writes them; what it loads reaches the evidence store through `evidence`.
"""

from meta_project.seed._load import load_seed
from meta_project.seed._reproduce import bayesian_matches, matches, reproduce, sucra_matches
from meta_project.seed._types import SeedLoad, SetAside

__all__ = [
    "SeedLoad",
    "SetAside",
    "bayesian_matches",
    "load_seed",
    "matches",
    "reproduce",
    "sucra_matches",
]
