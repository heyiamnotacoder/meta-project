"""The Pipeline Version: every model ID and prompt set behind a decision the Benchmark scores.
The Update Note records its own version and isn't scored, so it isn't part of it."""

from dataclasses import dataclass

from meta_project import extraction, screening


@dataclass(frozen=True)
class PipelineVersion:
    """Screening (triage and eligibility) plus extraction (arm-level data and RoB 2). Each
    decision records its own part; the Benchmark scores the whole (GLOSSARY: Pipeline
    Version)."""

    screening: screening.ScreeningVersion
    extraction: extraction.ExtractionVersion

    @property
    def label(self) -> str:
        return f"{self.screening.label}; extraction {self.extraction.label}"


PIPELINE_VERSION = PipelineVersion(
    screening.LIVE_PROMPT_SET.version, extraction.LIVE_PROMPT_SET.version
)
"""The live Prompt Sets' version, chosen in each stage's `prompt_sets.LIVE` (ADR-0023)."""
