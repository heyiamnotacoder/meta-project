"""The screening Prompt Set: everything that decides what the screening models are sent."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from meta_project import prompt_registry
from meta_project.llm import Effort, LlmRequest
from meta_project.screening._specimens import SPECIMEN_RECORDS, SPECIMEN_RULE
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
class ScreeningCall:
    """One of a screening Prompt Set's two model calls (triage or eligibility): the model,
    its effort level, its system text and the schema of its answer. The system text holds
    `{rule}`, the Living Meta-analysis's eligibility rule."""

    model: str
    effort: Effort
    system: str
    schema: Mapping[str, Any]


@dataclass(frozen=True)
class PromptSet:
    """One named screening Prompt Set (GLOSSARY): the triage and eligibility calls, and how
    a record is shown to the models.

    The answers must keep the shape `screen` reads: a `decision` and a `reason`, and at
    eligibility an `exclusion_category`."""

    id: str
    triage: ScreeningCall
    eligibility: ScreeningCall
    describe: Callable[[Record], str]
    """The record as the models see it: the prompt of both calls."""

    @property
    def version(self) -> ScreeningVersion:
        return ScreeningVersion(self.id, self.triage.model, self.eligibility.model)

    def triage_request(self, record: Record, rule: str) -> LlmRequest:
        return self._request(self.triage, record, rule)

    def eligibility_request(self, record: Record, rule: str) -> LlmRequest:
        return self._request(self.eligibility, record, rule)

    def _request(self, call: ScreeningCall, record: Record, rule: str) -> LlmRequest:
        return LlmRequest(
            model=call.model,
            system=call.system.format(rule=rule),
            prompt=self.describe(record),
            output_schema=call.schema,
            effort=call.effort,
            subject=record.id,
        )

    def fingerprint(self) -> str:
        """The hash the lock file keeps (ADR-0023): every request this set makes for the
        specimen records. Changing the specimens changes every fingerprint."""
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
