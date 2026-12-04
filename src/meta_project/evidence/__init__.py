"""`evidence`: typed access to the evidence store (ADR-0001).

This is the only module that reads or writes the evidence files.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from meta_project.evidence._files import list_ids, read_state, read_version, write_update
from meta_project.evidence._ledger import LEDGER_FILE, append_to_ledger
from meta_project.evidence._types import (
    ELIGIBILITY_DECISIONS,
    EXCLUSION_CATEGORIES,
    EXCLUSION_RULES,
    RECORD_KINDS,
    SOURCE_KINDS,
    STUDY_REPORTS,
    TRIAGE_DECISIONS,
    ArmCount,
    DateRange,
    EligibilityDecision,
    EligibilityJudgement,
    EvidenceError,
    EvidenceState,
    EvidenceUpdate,
    ExclusionCategory,
    ExclusionRule,
    ExtractionProvenance,
    IncludedStudy,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    Outcome,
    RecordKind,
    ReportedWithoutData,
    RuleExclusion,
    ScreenedRecord,
    SearchStrategy,
    SourceKind,
    StudyReport,
    Treatment,
    TriageDecision,
    TriageJudgement,
    UpdateNote,
)

__all__ = [
    "ELIGIBILITY_DECISIONS",
    "EXCLUSION_CATEGORIES",
    "EXCLUSION_RULES",
    "RECORD_KINDS",
    "SOURCE_KINDS",
    "STUDY_REPORTS",
    "TRIAGE_DECISIONS",
    "ArmCount",
    "DateRange",
    "EligibilityDecision",
    "EligibilityJudgement",
    "EvidenceError",
    "EvidenceState",
    "EvidenceStore",
    "EvidenceUpdate",
    "ExclusionCategory",
    "ExclusionRule",
    "ExtractionProvenance",
    "IncludedStudy",
    "LedgerEntry",
    "LivingMetaAnalysisDefinition",
    "NoDataReason",
    "Outcome",
    "RecordKind",
    "ReportedWithoutData",
    "RuleExclusion",
    "ScreenedRecord",
    "SearchStrategy",
    "SourceKind",
    "StudyReport",
    "Treatment",
    "TriageDecision",
    "TriageJudgement",
    "UpdateNote",
]


class EvidenceStore:
    """The evidence files under one root folder, one sub-folder per Living Meta-analysis."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def living_meta_analysis_ids(self) -> tuple[str, ...]:
        return list_ids(self._root)

    def load(self, living_meta_analysis_id: str) -> EvidenceState:
        return read_state(self._root, living_meta_analysis_id)

    def append_to_screening_ledger(
        self, living_meta_analysis_id: str, entries: Sequence[LedgerEntry]
    ) -> None:
        """Add newly screened records. Nothing is written when `entries` is empty, and a
        record already in the ledger raises `EvidenceError` instead of being screened twice."""
        append_to_ledger(self._root / living_meta_analysis_id / LEDGER_FILE, entries)

    def record_update(self, living_meta_analysis_id: str, update: EvidenceUpdate) -> None:
        """Write one update in a single call: its new Included Studies, its Update Note and
        its frozen version (ADR-0009). Everything is checked before anything is written."""
        write_update(self._root, living_meta_analysis_id, update)

    def read_version(self, living_meta_analysis_id: str, version: str) -> Mapping[str, Any]:
        """The frozen site snapshot of a published version, exactly as it was written."""
        return read_version(self._root, living_meta_analysis_id, version)
