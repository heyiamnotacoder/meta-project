"""Two-stage screening of search records into Screening Ledger entries."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from meta_project.evidence import (
    EXCLUSION_CATEGORIES,
    EligibilityDecision,
    EligibilityJudgement,
    ExclusionCategory,
    LedgerEntry,
    ScreenedRecord,
    TriageJudgement,
)
from meta_project.llm import LlmClient, LlmError, LlmRefusalError, LlmRequest
from meta_project.screening import _prompts
from meta_project.search import Record


@dataclass(frozen=True)
class PipelineVersion:
    """The model IDs plus the prompt-set version that make screening decisions."""

    prompt_set: str
    triage_model: str
    eligibility_model: str

    @property
    def label(self) -> str:
        return (
            f"{self.prompt_set} (triage {self.triage_model}, eligibility {self.eligibility_model})"
        )


PIPELINE_VERSION = PipelineVersion(
    prompt_set=_prompts.PROMPT_SET,
    triage_model="claude-haiku-5-5",
    eligibility_model="claude-opus-5-5",
)


def screen(
    records: Sequence[Record],
    eligibility_rule: str,
    llm: LlmClient,
    today: date,
    version: PipelineVersion = PIPELINE_VERSION,
) -> tuple[LedgerEntry, ...]:
    """Screen each record: triage first, then eligibility for every record triage passes."""
    return tuple(_screen_one(r, eligibility_rule, llm, today, version) for r in records)


def _screen_one(
    record: Record, rule: str, llm: LlmClient, today: date, version: PipelineVersion
) -> LedgerEntry:
    triage = _triage(record, rule, llm, version.triage_model)
    eligibility = (
        _eligibility(record, rule, llm, version.eligibility_model)
        if triage.decision == "pass"
        else None
    )
    return LedgerEntry(
        record=ScreenedRecord(
            id=record.id,
            source=record.source,
            title=record.title,
            entry_date=record.entry_date,
            pmid=record.pmid,
            doi=record.doi,
            registry_ids=record.registry_ids,
        ),
        screened_on=today,
        pipeline_version=version.label,
        triage=triage,
        eligibility=eligibility,
    )


def _triage(record: Record, rule: str, llm: LlmClient, model: str) -> TriageJudgement:
    request = LlmRequest(
        model=model,
        system=_prompts.TRIAGE_SYSTEM.format(rule=rule),
        prompt=_prompts.describe(record),
        output_schema=_prompts.TRIAGE_SCHEMA,
        effort=_prompts.TRIAGE_EFFORT,
        subject=record.id,
    )
    try:
        reply = llm.complete_json(request)
    except LlmRefusalError:
        # High recall: a record the triage model won't judge goes on to the eligibility model.
        return TriageJudgement("pass", "The triage model declined to answer.", model)
    decision = _field(reply.data, "decision", ("pass", "exclude"), record)
    return TriageJudgement(
        decision="pass" if decision == "pass" else "exclude",
        reason=_reason(reply.data, record),
        model=reply.model,
    )


def _eligibility(record: Record, rule: str, llm: LlmClient, model: str) -> EligibilityJudgement:
    request = LlmRequest(
        model=model,
        system=_prompts.ELIGIBILITY_SYSTEM.format(rule=rule),
        prompt=_prompts.describe(record),
        output_schema=_prompts.ELIGIBILITY_SCHEMA,
        effort=_prompts.ELIGIBILITY_EFFORT,
        subject=record.id,
    )
    try:
        reply = llm.complete_json(request)
    except LlmRefusalError:
        # Not an automatic exclusion: a human decides (an Escalation, #17).
        return EligibilityJudgement(
            "uncertain", None, "The eligibility model declined to answer.", model
        )
    decision = cast(
        EligibilityDecision,
        _field(reply.data, "decision", ("include", "exclude", "uncertain"), record),
    )
    category: ExclusionCategory | None = None
    if decision == "exclude":
        raw = reply.data.get("exclusion_category")
        category = cast(ExclusionCategory, raw) if raw in EXCLUSION_CATEGORIES else "other"
    return EligibilityJudgement(decision, category, _reason(reply.data, record), reply.model)


def _field(data: Mapping[str, Any], key: str, allowed: tuple[str, ...], record: Record) -> str:
    value = data.get(key)
    if value not in allowed:
        raise LlmError(f"{record.id}: {key} must be one of {allowed}, got {value!r}")
    return str(value)


def _reason(data: Mapping[str, Any], record: Record) -> str:
    reason = data.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise LlmError(f"{record.id}: the model gave no reason")
    return reason.strip()
