"""`evidence`: typed access to the evidence store (ADR-0001).

This is the only module that reads or writes the evidence files.
"""

import shutil
from collections.abc import Iterable, Sequence
from pathlib import Path

from meta_project.evidence._files import list_ids, read_definition, read_state
from meta_project.evidence._ledger import LEDGER_FILE, append_to_ledger
from meta_project.evidence._types import (
    DUMMY_SOURCE,
    ELIGIBILITY_DECISIONS,
    EXCLUSION_CATEGORIES,
    EXCLUSION_RULES,
    RECORD_KINDS,
    STUDY_REPORTS,
    TRIAGE_DECISIONS,
    ArmCount,
    DateRange,
    EligibilityDecision,
    EligibilityJudgement,
    EvidenceError,
    EvidenceState,
    ExclusionCategory,
    ExclusionRule,
    IncludedStudy,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    Outcome,
    Purpose,
    RecordKind,
    ReportedWithoutData,
    RuleExclusion,
    ScreenedRecord,
    SearchStrategy,
    StudyReport,
    Treatment,
    TriageDecision,
    TriageJudgement,
)

__all__ = [
    "DUMMY_SOURCE",
    "ELIGIBILITY_DECISIONS",
    "EXCLUSION_CATEGORIES",
    "EXCLUSION_RULES",
    "RECORD_KINDS",
    "STUDY_REPORTS",
    "TRIAGE_DECISIONS",
    "ArmCount",
    "DateRange",
    "EligibilityDecision",
    "EligibilityJudgement",
    "EvidenceError",
    "EvidenceState",
    "EvidenceStore",
    "ExclusionCategory",
    "ExclusionRule",
    "IncludedStudy",
    "LedgerEntry",
    "LivingMetaAnalysisDefinition",
    "NoDataReason",
    "Outcome",
    "Purpose",
    "RecordKind",
    "ReportedWithoutData",
    "RuleExclusion",
    "ScreenedRecord",
    "SearchStrategy",
    "StudyReport",
    "Treatment",
    "TriageDecision",
    "TriageJudgement",
]


class EvidenceStore:
    """The evidence files under one root folder, one sub-folder per Living Meta-analysis."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def living_meta_analysis_ids(self) -> tuple[str, ...]:
        return list_ids(self._root)

    def copy(self, living_meta_analysis_id: str, to_root: Path) -> "EvidenceStore":
        """Copy one Living Meta-analysis's files into a store at `to_root`, such as a scratch
        folder to run the pipeline in without touching this one. Refuses to overwrite."""
        target = to_root / living_meta_analysis_id
        if target.exists():
            raise EvidenceError(f"{target} already exists")
        read_definition(self._root, living_meta_analysis_id)  # a real one, not any folder
        shutil.copytree(self._root / living_meta_analysis_id, target)
        return EvidenceStore(to_root)

    def load(self, living_meta_analysis_id: str) -> EvidenceState:
        return read_state(self._root, living_meta_analysis_id)

    def append_to_screening_ledger(
        self, living_meta_analysis_id: str, entries: Sequence[LedgerEntry]
    ) -> None:
        """Add newly screened records. Nothing is written when `entries` is empty, and a
        record already in the ledger raises `EvidenceError` instead of being screened twice.
        So does a Dummy Study's record, unless this is a benchmark Living Meta-analysis."""
        self._refuse_dummy_studies(living_meta_analysis_id, (e.record.source for e in entries))
        append_to_ledger(self._root / living_meta_analysis_id / LEDGER_FILE, entries)

    def _refuse_dummy_studies(self, living_meta_analysis_id: str, sources: Iterable[str]) -> None:
        """Every write of a study or record goes through here: a Dummy Study never enters a
        real Living Meta-analysis (spec #1)."""
        if DUMMY_SOURCE not in set(sources):
            return
        if read_definition(self._root, living_meta_analysis_id).purpose != "benchmark":
            raise EvidenceError(
                f"{living_meta_analysis_id}: a Dummy Study can only be written into a "
                "benchmark Living Meta-analysis"
            )
