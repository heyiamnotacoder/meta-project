"""`extraction`: per-arm data for each Outcome a study reports (ADR-0003).

Applies the design rules (multi-arm, crossover, cluster) before data reaches `evidence`.
"""

from meta_project.extraction._design_rules import (
    DEFAULT_ICC,
    Adjustment,
    AppliedDesign,
    ArmsOutsideNetwork,
    ClusterDesign,
    CombinedArms,
    CrossoverDesign,
    DesignEffect,
    FirstPeriodData,
    ParallelDesign,
    ReportedArm,
    ReportedOutcome,
    StudyDesign,
    WithinParticipantDesign,
    apply_design_rules,
)

__all__ = [
    "DEFAULT_ICC",
    "Adjustment",
    "AppliedDesign",
    "ArmsOutsideNetwork",
    "ClusterDesign",
    "CombinedArms",
    "CrossoverDesign",
    "DesignEffect",
    "FirstPeriodData",
    "ParallelDesign",
    "ReportedArm",
    "ReportedOutcome",
    "StudyDesign",
    "WithinParticipantDesign",
    "apply_design_rules",
]
