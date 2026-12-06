"""`extraction`: per-arm data for each Outcome a new study reports (ADR-0003).

Opus reads the best available source text and maps the study's arms to the Living
Meta-analysis's Treatments and Outcomes, then `apply_design_rules` (multi-arm,
crossover, cluster; ADR-0006) turns the reported arms into analysable ones, preferring
a crossover trial's paired estimate and a cluster trial's cluster-adjusted one
(ADR-0022). In the same call it judges each extracted Outcome's risk of bias with RoB 2
(ADR-0012). Every Included Study it makes records the Pipeline Version (model plus
Prompt Set) that extracted it. Prompt Sets are named values in `prompt_sets`, one module
each, and `extract` takes any of them, the live one by default (ADR-0023).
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
    EstimateKind,
    EstimateNotUsed,
    EstimateUsed,
    FirstPeriodData,
    ParallelDesign,
    ReportedArm,
    ReportedMeanArm,
    ReportedOutcome,
    StudyDesign,
    WithinParticipantDesign,
    apply_design_rules,
    describe,
)
from meta_project.extraction._estimate import (
    ESTIMATE_MEASURES,
    EstimateMeasure,
    ReportedContrast,
    ReportedEstimate,
    UnusableEstimate,
    on_analysis_scale,
)
from meta_project.extraction._extract import (
    EXTRACTION_VERSION,
    LIVE_PROMPT_SET,
    Extraction,
    extract,
)
from meta_project.extraction._prompt_set import (
    NEW_TREATMENT,
    NOT_IN_NETWORK,
    ExtractionVersion,
    PromptSet,
)
from meta_project.extraction._spread import ReportedSpread, SdSource, describe_derived, sd_from
from meta_project.extraction.prompt_sets import PROMPT_SETS

__all__ = [
    "DEFAULT_ICC",
    "ESTIMATE_MEASURES",
    "EXTRACTION_VERSION",
    "LIVE_PROMPT_SET",
    "NEW_TREATMENT",
    "NOT_IN_NETWORK",
    "PROMPT_SETS",
    "Adjustment",
    "AppliedDesign",
    "ArmsOutsideNetwork",
    "ClusterDesign",
    "CombinedArms",
    "CrossoverDesign",
    "DesignEffect",
    "EstimateKind",
    "EstimateMeasure",
    "EstimateNotUsed",
    "EstimateUsed",
    "Extraction",
    "ExtractionVersion",
    "FirstPeriodData",
    "ParallelDesign",
    "PromptSet",
    "ReportedArm",
    "ReportedContrast",
    "ReportedEstimate",
    "ReportedMeanArm",
    "ReportedOutcome",
    "ReportedSpread",
    "SdSource",
    "StudyDesign",
    "UnusableEstimate",
    "WithinParticipantDesign",
    "apply_design_rules",
    "describe",
    "describe_derived",
    "extract",
    "on_analysis_scale",
    "sd_from",
]
