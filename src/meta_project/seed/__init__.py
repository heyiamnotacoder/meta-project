"""`seed`: load a Seed Meta-analysis's published data for the evidence store (launch step 3),
and reproduce its published pooled estimates from that data (Seed Reproduction).

This is the only module that reads the Seed source files in `seed-sources/` (ADR-0004).
It never writes them; what it loads reaches the evidence store through `evidence`.
"""

from meta_project.seed._load import load_seed
from meta_project.seed._reproduce import TOLERANCE, matches, reproduce
from meta_project.seed._types import Published, SeedLoad, SetAside

__all__ = ["TOLERANCE", "Published", "SeedLoad", "SetAside", "load_seed", "matches", "reproduce"]
