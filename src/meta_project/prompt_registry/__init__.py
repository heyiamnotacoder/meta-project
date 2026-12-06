"""`prompt_registry`: named, locked Prompt Sets for the stages the Benchmark scores (ADR-0023).

Screening and extraction each keep their Prompt Sets in a package of their own, one module
per set, with a lock file holding the fingerprint of every released set. This module
holds what the two have in common: loading a stage's sets, the fingerprint, and the rule
that a locked set never changes and the live set is locked.
"""

from meta_project.prompt_registry._registry import (
    LOCK_FILE,
    PromptRegistry,
    PromptSetLike,
    UnknownPromptSet,
    fingerprint,
    load_registry,
)

__all__ = [
    "LOCK_FILE",
    "PromptRegistry",
    "PromptSetLike",
    "UnknownPromptSet",
    "fingerprint",
    "load_registry",
]
