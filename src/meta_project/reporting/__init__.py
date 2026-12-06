"""`reporting`: turns evidence and fits into what the site shows (ADR-0003): the site
snapshots, the difference between two versions, and the Update Note."""

from meta_project.reporting._certainty import StudyRob
from meta_project.reporting._difference import (
    AddedStudy,
    EstimateChange,
    Interval,
    RankChange,
    VersionDifference,
    difference,
)
from meta_project.reporting._numbers import numbers_in
from meta_project.reporting._outcome import OutcomeAnalysis, UnpooledReason, UnpooledStudy
from meta_project.reporting._review import (
    ConclusionFlip,
    EffectFlip,
    NewGlobalInconsistency,
    NewInconsistency,
    NewNodeSplitInconsistency,
    TopRankFlip,
    UpdateReview,
    review_update,
)
from meta_project.reporting._scale import shown
from meta_project.reporting._snapshot import (
    AnalysedLivingMetaAnalysis,
    Snapshot,
    SnapshotSchemaError,
    build_snapshot,
    build_version_snapshot,
    write_snapshot,
    write_version_snapshot,
)
from meta_project.reporting._update_note import (
    UPDATE_NOTE_VERSION,
    UpdateNoteVersion,
    conclusion_flip_facts,
    describe_new_inconsistency,
    update_note_facts,
    write_update_note,
)

__all__ = [
    "UPDATE_NOTE_VERSION",
    "AddedStudy",
    "AnalysedLivingMetaAnalysis",
    "ConclusionFlip",
    "EffectFlip",
    "EstimateChange",
    "Interval",
    "NewGlobalInconsistency",
    "NewInconsistency",
    "NewNodeSplitInconsistency",
    "OutcomeAnalysis",
    "RankChange",
    "Snapshot",
    "SnapshotSchemaError",
    "StudyRob",
    "TopRankFlip",
    "UnpooledReason",
    "UnpooledStudy",
    "UpdateNoteVersion",
    "UpdateReview",
    "VersionDifference",
    "build_snapshot",
    "build_version_snapshot",
    "conclusion_flip_facts",
    "describe_new_inconsistency",
    "difference",
    "numbers_in",
    "review_update",
    "shown",
    "update_note_facts",
    "write_snapshot",
    "write_update_note",
    "write_version_snapshot",
]
