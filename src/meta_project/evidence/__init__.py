"""`evidence`: typed access to the evidence store (ADR-0001).

This is the only module that reads or writes the evidence files.
"""

from collections.abc import Sequence
from pathlib import Path

from meta_project.evidence._files import list_ids, read_state, write_study
from meta_project.evidence._ledger import LEDGER_FILE, append_to_ledger
from meta_project.evidence._types import (
    ELIGIBILITY_DECISIONS,
    EXCLUSION_CATEGORIES,
    TRIAGE_DECISIONS,
    ArmCount,
    DataSource,
    DateRange,
    EligibilityDecision,
    EligibilityJudgement,
    EvidenceError,
    EvidenceState,
    ExclusionCategory,
    IncludedStudy,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    Outcome,
    ReportedWithoutData,
    Republish,
    RoB2Judgement,
    RoB2Level,
    ScreenedRecord,
    SearchStrategy,
    SeedMetaAnalysis,
    SignOff,
    StudyDesign,
    Treatment,
    TriageDecision,
    TriageJudgement,
)

__all__ = [
    "ELIGIBILITY_DECISIONS",
    "EXCLUSION_CATEGORIES",
    "TRIAGE_DECISIONS",
    "ArmCount",
    "DataSource",
    "DateRange",
    "EligibilityDecision",
    "EligibilityJudgement",
    "EvidenceError",
    "EvidenceState",
    "EvidenceStore",
    "ExclusionCategory",
    "IncludedStudy",
    "LedgerEntry",
    "LivingMetaAnalysisDefinition",
    "NoDataReason",
    "Outcome",
    "ReportedWithoutData",
    "Republish",
    "RoB2Judgement",
    "RoB2Level",
    "ScreenedRecord",
    "SearchStrategy",
    "SeedMetaAnalysis",
    "SignOff",
    "StudyDesign",
    "Treatment",
    "TriageDecision",
    "TriageJudgement",
]


class EvidenceStore:
    """The evidence files under one root folder, one sub-folder per Living Meta-analysis."""

    def __init__(self, root: Path) -> None:
        self._root = root

    @property
    def root(self) -> Path:
        return self._root

    def living_meta_analysis_ids(self) -> tuple[str, ...]:
        return list_ids(self._root)

    def load(self, living_meta_analysis_id: str) -> EvidenceState:
        return read_state(self._root, living_meta_analysis_id)

    def write_study(self, living_meta_analysis_id: str, study: IncludedStudy) -> Path:
        """Add or replace one Included Study's file."""
        return write_study(self._root, living_meta_analysis_id, study)

    def append_to_screening_ledger(
        self, living_meta_analysis_id: str, entries: Sequence[LedgerEntry]
    ) -> None:
        """Add newly screened records. Nothing is written when `entries` is empty, and a
        record already in the ledger raises `EvidenceError` instead of being screened twice."""
        append_to_ledger(self._root / living_meta_analysis_id / LEDGER_FILE, entries)
