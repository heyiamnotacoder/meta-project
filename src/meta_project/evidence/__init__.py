"""`evidence`: typed access to the evidence store (ADR-0001).

This is the only module that reads or writes the evidence files.
"""

from pathlib import Path

from meta_project.evidence._files import list_ids, read_state
from meta_project.evidence._types import (
    ArmCount,
    EvidenceError,
    EvidenceState,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    Outcome,
    Treatment,
)

__all__ = [
    "ArmCount",
    "EvidenceError",
    "EvidenceState",
    "EvidenceStore",
    "IncludedStudy",
    "LivingMetaAnalysisDefinition",
    "Outcome",
    "Treatment",
]


class EvidenceStore:
    """The evidence files under one root folder, one sub-folder per Living Meta-analysis."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def living_meta_analysis_ids(self) -> tuple[str, ...]:
        return list_ids(self._root)

    def load(self, living_meta_analysis_id: str) -> EvidenceState:
        return read_state(self._root, living_meta_analysis_id)
