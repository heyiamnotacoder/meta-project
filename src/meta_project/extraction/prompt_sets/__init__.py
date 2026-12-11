"""Every named extraction Prompt Set, one module each, and the live one (ADR-0023).

A candidate is a new module named for its id (`extraction_10.py` holds "extraction-10")
defining `PROMPT_SET`. `lock.json` holds the fingerprint of every released set, which may
never change again. `LIVE` is the one place the live set is chosen: the daily run, the
Dummy Studies and the back-test extract with it, and only a locked set may be live.
"""

from meta_project.extraction._prompt_set import PromptSet
from meta_project.prompt_registry import load_registry

LIVE = "extraction-10"

PROMPT_SETS = load_registry(__name__, PromptSet, LIVE)
