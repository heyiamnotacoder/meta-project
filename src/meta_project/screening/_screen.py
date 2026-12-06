"""Two-stage screening of search records into Screening Ledger entries."""

from collections.abc import Mapping, Sequence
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
from meta_project.screening._prompt_set import PromptSet
from meta_project.screening.prompt_sets import PROMPT_SETS
from meta_project.search import Record

PREPRINT_REASON = "A preprint. Preprints are never evidence, so no model judged it."

LIVE_PROMPT_SET = PROMPT_SETS.live
SCREENING_VERSION = LIVE_PROMPT_SET.version
"""The live set's version: what the daily run's ledger entries name."""


def screen(
    records: Sequence[Record],
    eligibility_rule: str,
    llm: LlmClient,
    today: date,
    search_window: DateRange,
    *,
    prompt_set: PromptSet = LIVE_PROMPT_SET,
) -> tuple[LedgerEntry, ...]:
    """Screen each record found by the search over `search_window` with `prompt_set` (the
    live one unless the caller names another, as tuning does): triage first, then
    eligibility for every record triage passes. Preprints are rejected by rule before
    either, since they are never evidence (ADR-0007). Each entry names the set's version.

    A model that declines or gives no usable answer never excludes a record: at triage the
    record goes on to eligibility, and at eligibility it is held for a human ("uncertain").
    Failures to reach the API at all are not caught; the run stops and nothing is recorded
    for these records.
    """
    return tuple(
        _screen_one(r, eligibility_rule, llm, today, search_window, prompt_set) for r in records
    )


def _screen_one(
    record: Record,
    rule: str,
    llm: LlmClient,
    today: date,
    search_window: DateRange,
    prompt_set: PromptSet,
) -> LedgerEntry:
    version = prompt_set.version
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
    triage = _triage(prompt_set.triage_request(record, rule), record, llm)
    eligibility = (
        _eligibility(prompt_set.eligibility_request(record, rule), record, llm)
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


def _triage(request: LlmRequest, record: Record, llm: LlmClient) -> TriageJudgement:
    model = request.model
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


def _eligibility(request: LlmRequest, record: Record, llm: LlmClient) -> EligibilityJudgement:
    model = request.model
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
