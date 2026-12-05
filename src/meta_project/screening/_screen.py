"""Two-stage screening of search records into Screening Ledger entries."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from meta_project.evidence import (
    ELIGIBILITY_DECISIONS,
    EXCLUSION_CATEGORIES,
    TRIAGE_DECISIONS,
    DateRange,
    EligibilityDecision,
    EligibilityJudgement,
    ExclusionCategory,
    LedgerEntry,
    RuleExclusion,
    ScreenedRecord,
    TriageJudgement,
)
from meta_project.llm import LlmClient, LlmError, LlmRequest
from meta_project.screening import _prompts
from meta_project.search import Record


@dataclass(frozen=True)
class ScreeningVersion:
    """The model IDs plus the prompt-set version that make screening decisions: the screening
    part of the Pipeline Version (`pipeline.SCREENING_VERSION` is the whole of it)."""

    prompt_set: str
    triage_model: str
    eligibility_model: str

    @property
    def label(self) -> str:
        return (
            f"{self.prompt_set} (triage {self.triage_model}, eligibility {self.eligibility_model})"
        )


PREPRINT_REASON = "A preprint. Preprints are never evidence, so no model judged it."

SCREENING_VERSION = ScreeningVersion(
    prompt_set=_prompts.PROMPT_SET,
    triage_model="claude-haiku-5-5",
    eligibility_model="claude-opus-5-5",
)


def screen(
    records: Sequence[Record],
    eligibility_rule: str,
    llm: LlmClient,
    today: date,
    search_window: DateRange,
) -> tuple[LedgerEntry, ...]:
    """Screen each record found by the search over `search_window`: triage first, then
    eligibility for every record triage passes. Preprints are rejected by rule before
    either, since they are never evidence (ADR-0007).

    A model that declines or gives no usable answer never excludes a record: at triage the
    record goes on to eligibility, and at eligibility it is held for a human ("uncertain").
    Failures to reach the API at all are not caught; the run stops and nothing is recorded
    for these records.
    """
    return tuple(_screen_one(r, eligibility_rule, llm, today, search_window) for r in records)


def _screen_one(
    record: Record, rule: str, llm: LlmClient, today: date, search_window: DateRange
) -> LedgerEntry:
    version = SCREENING_VERSION
    screened = ScreenedRecord(
        id=record.id,
        source=record.source,
        kind=record.kind,
        title=record.title,
        entry_date=record.entry_date,
        pmid=record.pmid,
        doi=record.doi,
        registry_ids=record.registry_ids,
    )
    if record.kind == "preprint":
        return LedgerEntry(
            record=screened,
            search_window=search_window,
            screened_on=today,
            pipeline_version=version.label,
            triage=None,
            eligibility=None,
            rule_exclusion=RuleExclusion("preprint", PREPRINT_REASON),
        )
    triage = _triage(record, rule, llm, version.triage_model)
    eligibility = (
        _eligibility(record, rule, llm, version.eligibility_model)
        if triage.decision == "pass"
        else None
    )
    return LedgerEntry(
        record=screened,
        search_window=search_window,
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
        decision = _field(reply.data, "decision", TRIAGE_DECISIONS, record)
        reason = _reason(reply.data, record)
    except LlmError as error:
        # High recall: a record the triage model won't judge goes on to the eligibility model.
        return TriageJudgement("pass", f"No usable triage answer ({error}).", model)
    return TriageJudgement(
        decision="pass" if decision == "pass" else "exclude", reason=reason, model=reply.model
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
        decision = cast(
            EligibilityDecision, _field(reply.data, "decision", ELIGIBILITY_DECISIONS, record)
        )
        reason = _reason(reply.data, record)
    except LlmError as error:
        # Never an automatic exclusion: a human decides (an Escalation, #17).
        return EligibilityJudgement(
            "uncertain", None, f"No usable eligibility answer ({error}).", model
        )
    category: ExclusionCategory | None = None
    if decision == "exclude":
        raw = reply.data.get("exclusion_category")
        category = cast(ExclusionCategory, raw) if raw in EXCLUSION_CATEGORIES else "other"
    return EligibilityJudgement(decision, category, reason, reply.model)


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
