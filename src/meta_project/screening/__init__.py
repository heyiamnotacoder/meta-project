"""`screening`: Haiku triage, then Opus eligibility, for each new record (ADR-0003).

Returns one Screening Ledger entry per record. Every entry names the pipeline version
(model IDs plus Prompt Set) that made it, so each decision can be scored against that
version's Benchmark. Prompt Sets are named values in `prompt_sets`, one module each, and
`screen` takes any of them, the live one by default (ADR-0023).
"""

from meta_project.screening._prompt_set import PromptSet, ScreeningCall, ScreeningVersion
from meta_project.screening._screen import LIVE_PROMPT_SET, SCREENING_VERSION, screen
from meta_project.screening.prompt_sets import PROMPT_SETS

__all__ = [
    "LIVE_PROMPT_SET",
    "PROMPT_SETS",
    "SCREENING_VERSION",
    "PromptSet",
    "ScreeningCall",
    "ScreeningVersion",
    "screen",
]
