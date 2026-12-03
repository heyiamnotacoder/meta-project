"""`extraction`: per-arm data for each Outcome a new study reports (ADR-0003).

Opus reads the best available source text and maps the study's arms to the Living
Meta-analysis's Treatments and Outcomes. Every Included Study it makes records the
Pipeline Version (model plus prompt set) that extracted it.
"""

from meta_project.extraction._extract import (
    PIPELINE_VERSION,
    Extraction,
    ExtractionVersion,
    extract,
)

__all__ = ["PIPELINE_VERSION", "Extraction", "ExtractionVersion", "extract"]
