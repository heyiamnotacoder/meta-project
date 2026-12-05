"""The Pipeline Version: every model ID and prompt set that makes an automated decision."""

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


PIPELINE_VERSION = PipelineVersion(screening.PIPELINE_VERSION, extraction.PIPELINE_VERSION)
