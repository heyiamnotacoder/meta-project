"""`evidence`: typed access to the evidence store (ADR-0001).

This is the only module that reads or writes the evidence files.
"""

import shutil
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

from meta_project.evidence._escalations import (
    ESCALATIONS_DIR,
    add_escalations,
    update_escalation,
)
from meta_project.evidence._files import (
    list_ids,
    parse_study,
    read_added_treatments,
    read_definition,
    read_source_text,
    read_state,
    read_study,
    read_study_data,
    read_version,
    write_added_treatments,
    write_seed_reproduction,
    write_study,
    write_study_data,
    write_update,
)
from meta_project.evidence._ledger import LEDGER_FILE, append_to_ledger, read_ledger
from meta_project.evidence._types import (
    AGE_GROUPS,
    DUMMY_SOURCE,
    EFFECT_MEASURES,
    ELIGIBILITY_DECISIONS,
    ESCALATION_TRIGGERS,
    EXCLUSION_CATEGORIES,
    EXCLUSION_RULES,
    HUMAN_DECISIONS,
    LEFT_OUT_REASONS,
    OUTCOME_KINDS,
    RECORD_KINDS,
    ROB1_DOMAINS,
    ROB1_LEVELS,
    ROB2_DOMAINS,
    ROB2_LEVELS,
    ROB2_PARALLEL_DOMAINS,
    SOURCE_KINDS,
    STUDY_DESIGNS,
    STUDY_REPORTS,
    TRIAGE_DECISIONS,
    AgeGroup,
    Analysis,
    ArmContrast,
    ArmCount,
    ArmData,
    ArmMean,
    BaselineArm,
    BayesianAnalysis,
    BayesianPriors,
    ContrastData,
    DataSource,
    DateRange,
    EffectMeasure,
    EligibilityDecision,
    EligibilityJudgement,
    Escalation,
    EscalationTrigger,
    EvidenceError,
    EvidenceState,
    EvidenceUpdate,
    ExclusionCategory,
    ExclusionRule,
    ExtractionProvenance,
    FrequentistAnalysis,
    HumanDecision,
    IncludedStudy,
    LedgerEntry,
    LeftOutReason,
    LivingMetaAnalysisDefinition,
    LogNormalVariance,
    NoDataReason,
    Outcome,
    OutcomeData,
    OutcomeKind,
    OutcomeMismatch,
    OutcomeReproduction,
    PublishedEstimate,
    Purpose,
    RecordKind,
    ReportedWithoutData,
    ReproducedEstimate,
    ReproducedRank,
    Republish,
    Resolution,
    RoB1Domain,
    RoB1Judgement,
    RoB1Level,
    RoB2Domain,
    RoB2Judgement,
    RoB2Level,
    RoBJudgement,
    RuleExclusion,
    ScreenedRecord,
    SearchStrategy,
    SeedMetaAnalysis,
    SeedReproduction,
    SignOff,
    SourceKind,
    StudyDesign,
    StudyReport,
    Trace,
    Treatment,
    TreatmentAddition,
    TriageDecision,
    TriageJudgement,
    UpdateNote,
    study_report,
    treatment_name_key,
    treatments_of,
)

__all__ = [
    "AGE_GROUPS",
    "DUMMY_SOURCE",
    "EFFECT_MEASURES",
    "ELIGIBILITY_DECISIONS",
    "ESCALATION_TRIGGERS",
    "EXCLUSION_CATEGORIES",
    "EXCLUSION_RULES",
    "HUMAN_DECISIONS",
    "LEFT_OUT_REASONS",
    "OUTCOME_KINDS",
    "RECORD_KINDS",
    "ROB1_DOMAINS",
    "ROB1_LEVELS",
    "ROB2_DOMAINS",
    "ROB2_LEVELS",
    "ROB2_PARALLEL_DOMAINS",
    "SOURCE_KINDS",
    "STUDY_DESIGNS",
    "STUDY_REPORTS",
    "TRIAGE_DECISIONS",
    "AgeGroup",
    "Analysis",
    "ArmContrast",
    "ArmCount",
    "ArmData",
    "ArmMean",
    "BaselineArm",
    "BayesianAnalysis",
    "BayesianPriors",
    "ContrastData",
    "DataSource",
    "DateRange",
    "EffectMeasure",
    "EligibilityDecision",
    "EligibilityJudgement",
    "Escalation",
    "EscalationTrigger",
    "EvidenceError",
    "EvidenceState",
    "EvidenceStore",
    "EvidenceUpdate",
    "ExclusionCategory",
    "ExclusionRule",
    "ExtractionProvenance",
    "FrequentistAnalysis",
    "HumanDecision",
    "IncludedStudy",
    "LedgerEntry",
    "LeftOutReason",
    "LivingMetaAnalysisDefinition",
    "LogNormalVariance",
    "NoDataReason",
    "Outcome",
    "OutcomeData",
    "OutcomeKind",
    "OutcomeMismatch",
    "OutcomeReproduction",
    "PublishedEstimate",
    "Purpose",
    "RecordKind",
    "ReportedWithoutData",
    "ReproducedEstimate",
    "ReproducedRank",
    "Republish",
    "Resolution",
    "RoB1Domain",
    "RoB1Judgement",
    "RoB1Level",
    "RoB2Domain",
    "RoB2Judgement",
    "RoB2Level",
    "RoBJudgement",
    "RuleExclusion",
    "ScreenedRecord",
    "SearchStrategy",
    "SeedMetaAnalysis",
    "SeedReproduction",
    "SignOff",
    "SourceKind",
    "StudyDesign",
    "StudyReport",
    "Trace",
    "Treatment",
    "TreatmentAddition",
    "TriageDecision",
    "TriageJudgement",
    "UpdateNote",
    "append_to_ledger",
    "parse_study",
    "read_added_treatments",
    "read_ledger",
    "read_study",
    "read_study_data",
    "study_report",
    "treatment_name_key",
    "treatments_of",
    "write_added_treatments",
    "write_study_data",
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

    def write_seed_reproduction(
        self, living_meta_analysis_id: str, reproduction: SeedReproduction
    ) -> Path:
        """Replace the Seed Reproduction record (#9)."""
        return write_seed_reproduction(self._root, living_meta_analysis_id, reproduction)

    def write_study(self, living_meta_analysis_id: str, study: IncludedStudy) -> Path:
        """Add or replace one Included Study's file."""
        self._refuse_dummy_studies(living_meta_analysis_id, _records_of([study]))
        return write_study(self._root, living_meta_analysis_id, study)

    def append_to_screening_ledger(
        self, living_meta_analysis_id: str, entries: Sequence[LedgerEntry]
    ) -> None:
        """Add newly screened records. Nothing is written when `entries` is empty, and a
        record already in the ledger raises `EvidenceError` instead of being screened twice.
        So does a Dummy Study's record, unless this is a benchmark Living Meta-analysis."""
        self._refuse_dummy_studies(living_meta_analysis_id, (e.record.id for e in entries))
        append_to_ledger(self._root / living_meta_analysis_id / LEDGER_FILE, entries)

    def record_update(self, living_meta_analysis_id: str, update: EvidenceUpdate) -> None:
        """Write one update in a single call: its new Included Studies, its Update Note and
        its frozen version (ADR-0011). Everything is checked before anything is written."""
        self._refuse_dummy_studies(living_meta_analysis_id, _records_of(update.studies))
        write_update(self._root, living_meta_analysis_id, update)

    def read_version(self, living_meta_analysis_id: str, version: str) -> Mapping[str, Any]:
        """The frozen site snapshot of a published version, exactly as it was written."""
        return read_version(self._root, living_meta_analysis_id, version)

    def read_source_text(self, living_meta_analysis_id: str, study_id: str) -> str:
        """The text the pipeline extracted an Included Study's data from (#14)."""
        return read_source_text(self._root, living_meta_analysis_id, study_id)

    def add_escalations(
        self, living_meta_analysis_id: str, escalations: Sequence[Escalation]
    ) -> None:
        """Record newly raised Escalations; their subjects are held from now on. Raising
        the same trigger on the same subject twice is an `EvidenceError`."""
        self._refuse_dummy_studies(living_meta_analysis_id, (e.subject for e in escalations))
        add_escalations(self._root / living_meta_analysis_id / ESCALATIONS_DIR, tuple(escalations))

    def update_escalation(self, living_meta_analysis_id: str, escalation: Escalation) -> None:
        """Save a change to a raised Escalation: its issue number, or the Maintainer's decision."""
        update_escalation(self._root / living_meta_analysis_id / ESCALATIONS_DIR, escalation)

    def _refuse_dummy_studies(self, living_meta_analysis_id: str, ids: Iterable[str]) -> None:
        """Every write of a record, study or Escalation passes its ids through here: a Dummy
        Study never enters a real Living Meta-analysis (spec #1)."""
        if not any(i.startswith(f"{DUMMY_SOURCE}:") for i in ids):
            return
        if read_definition(self._root, living_meta_analysis_id).purpose != "benchmark":
            raise EvidenceError(
                f"{living_meta_analysis_id}: a Dummy Study can only be written into a "
                "benchmark Living Meta-analysis"
            )


def _records_of(studies: Iterable[IncludedStudy]) -> Iterator[str]:
    """The screened records the daily pipeline included `studies` from."""
    return (s.extraction.record for s in studies if s.extraction is not None)
