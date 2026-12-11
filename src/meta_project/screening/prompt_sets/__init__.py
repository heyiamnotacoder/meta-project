"""Every named screening Prompt Set, one module each, and the live one (ADR-0023).

A candidate is a new module named for its id (`screening_3.py` holds "screening-3")
defining `PROMPT_SET`. `lock.json` holds the fingerprint of every released set, which may
never change again. `LIVE` is the one place the live set is chosen: the daily run, the
Dummy Studies and the back-test screen with it, and only a locked set may be live.
"""

from meta_project.prompt_registry import load_registry
from meta_project.screening._prompt_set import PromptSet

LIVE = "screening-4"

PROMPT_SETS = load_registry(__name__, PromptSet, LIVE)
