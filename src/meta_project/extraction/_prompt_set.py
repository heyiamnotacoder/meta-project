"""The extraction Prompt Set: everything that decides what the extraction model is sent."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from meta_project import prompt_registry
from meta_project.evidence import LivingMetaAnalysisDefinition, ScreenedRecord
from meta_project.extraction._specimens import (
    SPECIMEN_DEFINITIONS,
    SPECIMEN_RECORD,
    SPECIMEN_SOURCE,
)
from meta_project.llm import Effort, LlmRequest
from meta_project.retrieval import SourceText

NOT_IN_NETWORK = "not_in_network"
"""The treatment an arm maps to when its drug doesn't meet the eligibility rule."""
NEW_TREATMENT = "new_treatment"
"""The treatment an arm maps to when its drug is eligible but not in the network."""


@dataclass(frozen=True)
class ExtractionVersion:
    """The model ID plus the prompt-set version that extract arm-level data."""

    prompt_set: str
    model: str

    @property
    def label(self) -> str:
        return f"{self.prompt_set} ({self.model})"


@dataclass(frozen=True)
class PromptSet:
    """One named extraction Prompt Set (GLOSSARY): the model, its effort level, and the
    system text, output schema and source text it is sent, each built for a Living
    Meta-analysis's definition.

    The answer must keep the shape `extract` reads: study_label, design, outcomes,
    outcome_mismatches, reported_without_numbers and unmapped_arms, with arms mapped to
    the network's Treatments, `NEW_TREATMENT` or `NOT_IN_NETWORK`."""

    id: str
    model: str
    effort: Effort
    system: Callable[[LivingMetaAnalysisDefinition], str]
    schema: Callable[[LivingMetaAnalysisDefinition], Mapping[str, Any]]
    describe: Callable[[ScreenedRecord, SourceText], str]
    """The study as the model sees it: the prompt."""

    @property
    def version(self) -> ExtractionVersion:
        return ExtractionVersion(self.id, self.model)

    def request(
        self, record: ScreenedRecord, source: SourceText, definition: LivingMetaAnalysisDefinition
    ) -> LlmRequest:
        return LlmRequest(
            model=self.model,
            system=self.system(definition),
            prompt=self.describe(record, source),
            output_schema=self.schema(definition),
            effort=self.effort,
            subject=record.id,
        )

    def fingerprint(self) -> str:
        """The hash the lock file keeps (ADR-0023): every request this set makes for the
        specimen study under each specimen definition. Changing the specimens changes
        every fingerprint."""
        return prompt_registry.fingerprint(
            self.id,
            (
                self.request(SPECIMEN_RECORD, SPECIMEN_SOURCE, definition)
                for definition in SPECIMEN_DEFINITIONS
            ),
        )
