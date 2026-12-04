"""`seed`: load a Seed Meta-analysis's published data for the evidence store (launch step 3).

This is the only module that reads the Seed source files in `seed-sources/` (ADR-0004).
It never writes them; what it loads reaches the evidence store through `evidence`.
"""

from meta_project.seed._cochrane_lax_2024 import load_cochrane_lax_2024
from meta_project.seed._types import SeedLoad, SetAside

__all__ = ["SeedLoad", "SetAside", "load_cochrane_lax_2024"]
