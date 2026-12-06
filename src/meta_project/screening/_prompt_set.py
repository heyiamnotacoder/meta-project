"""The screening Prompt Set: everything that decides what the screening models are sent."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from meta_project import prompt_registry
from meta_project.llm import Effort, LlmRequest
from meta_project.search import Record


@dataclass(frozen=True)
class ScreeningVersion:
    """The model IDs plus the prompt-set version that make screening decisions: the screening
    part of the Pipeline Version (`pipeline.PIPELINE_VERSION` is the whole of it)."""

    prompt_set: str
    triage_model: str
    eligibility_model: str

    @property
    def label(self) -> str:
        return (
            f"{self.prompt_set} (triage {self.triage_model}, eligibility {self.eligibility_model})"
        )


@dataclass(frozen=True)
class PromptSet:
    """One named screening Prompt Set (GLOSSARY): models, effort levels, system texts and
    output schemas for triage and eligibility, and how a record is shown to the models.

    The system texts hold `{rule}`, the Living Meta-analysis's eligibility rule. The
    answers must keep the shape `screen` reads: a `decision` and a `reason`, and at
    eligibility an `exclusion_category`."""

    id: str
    triage_model: str
    triage_effort: Effort
    triage_system: str
    triage_schema: Mapping[str, Any]
    eligibility_model: str
    eligibility_effort: Effort
    eligibility_system: str
    eligibility_schema: Mapping[str, Any]
    describe: Callable[[Record], str]
    """The record as the models see it: the prompt of both calls."""

    @property
    def version(self) -> ScreeningVersion:
        return ScreeningVersion(self.id, self.triage_model, self.eligibility_model)

    def triage_request(self, record: Record, rule: str) -> LlmRequest:
        return LlmRequest(
            model=self.triage_model,
            system=self.triage_system.format(rule=rule),
            prompt=self.describe(record),
            output_schema=self.triage_schema,
            effort=self.triage_effort,
            subject=record.id,
        )

    def eligibility_request(self, record: Record, rule: str) -> LlmRequest:
        return LlmRequest(
            model=self.eligibility_model,
            system=self.eligibility_system.format(rule=rule),
            prompt=self.describe(record),
            output_schema=self.eligibility_schema,
            effort=self.eligibility_effort,
            subject=record.id,
        )

    def fingerprint(self) -> str:
        """The hash the lock file keeps (ADR-0023): every request this set makes for the
        specimen records below. Changing the specimens changes every fingerprint."""
        return prompt_registry.fingerprint(
            self.id,
            (
                request
                for record in SPECIMEN_RECORDS
                for request in (
                    self.triage_request(record, SPECIMEN_RULE),
                    self.eligibility_request(record, SPECIMEN_RULE),
                )
            ),
        )


SPECIMEN_RULE = "Randomised controlled trials of any drug for the specimen condition."
SPECIMEN_RECORDS = (
    Record(
        source="pubmed",
        native_id="1",
        title="A specimen trial",
        abstract="Participants were randomised to drug or placebo.",
        entry_date=date(2026, 1, 1),
        pmid="1",
        doi="10.0000/specimen",
        registry_ids=("NCT00000001",),
    ),
    Record(
        source="clinicaltrials",
        native_id="NCT00000002",
        title="A specimen registry entry",
        abstract="",
        entry_date=date(2026, 1, 1),
        registry_ids=("NCT00000002",),
        kind="registry_result",
    ),
)
"""Fixed records that between them show every part of a screening request."""
