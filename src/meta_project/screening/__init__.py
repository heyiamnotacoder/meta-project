"""`screening`: Haiku triage, then Opus eligibility, for each new record (ADR-0003).

Returns one Screening Ledger entry per record. Every entry names the pipeline version
(model IDs plus prompt set) that made it, so each decision can be scored against that
version's Benchmark.
"""

from meta_project.screening._screen import SCREENING_VERSION, ScreeningVersion, screen

__all__ = ["SCREENING_VERSION", "ScreeningVersion", "screen"]
