"""`extraction`: per-arm data for each Outcome a new study reports (ADR-0003).

Opus reads the best available source text and maps the study's arms to the Living
Meta-analysis's Treatments and Outcomes. In the same call it judges each extracted
Outcome's risk of bias with RoB 2 (ADR-0012). The design rules (multi-arm, crossover,
cluster) live here too, in `apply_design_rules`; `extract` does not apply them yet
(#16 part 2 wires them in). Every Included Study it makes
records the Pipeline Version (model plus prompt set) that extracted it.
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
    describe,
)
from meta_project.extraction._extract import (
    PIPELINE_VERSION,
    Extraction,
    ExtractionVersion,
    extract,
)

__all__ = [
    "DEFAULT_ICC",
    "PIPELINE_VERSION",
    "Adjustment",
    "AppliedDesign",
    "ArmsOutsideNetwork",
    "ClusterDesign",
    "CombinedArms",
    "CrossoverDesign",
    "DesignEffect",
    "Extraction",
    "ExtractionVersion",
    "FirstPeriodData",
    "ParallelDesign",
    "ReportedArm",
    "ReportedOutcome",
    "StudyDesign",
    "WithinParticipantDesign",
    "apply_design_rules",
    "describe",
    "extract",
]
