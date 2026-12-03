"""The Screening Ledger file: append-only JSON Lines, one screened record per line (ADR-0005)."""

import json
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path
from typing import Any, cast

from meta_project.evidence._types import (
    ELIGIBILITY_DECISIONS,
    EXCLUSION_CATEGORIES,
    EXCLUSION_RULES,
    RECORD_KINDS,
    TRIAGE_DECISIONS,
    DateRange,
    EligibilityDecision,
    EligibilityJudgement,
    EvidenceError,
    ExclusionCategory,
    ExclusionRule,
    LedgerEntry,
    RecordKind,
    RuleExclusion,
    ScreenedRecord,
    TriageDecision,
    TriageJudgement,
)

LEDGER_FILE = "screening-ledger.jsonl"


def read_ledger(path: Path) -> tuple[LedgerEntry, ...]:
    if not path.is_file():
        return ()
    entries = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            entries.append(_parse(json.loads(line)))
        except (KeyError, TypeError, ValueError) as error:
            raise EvidenceError(f"{path}:{number}: malformed ledger entry ({error!r})") from error
    _check_unique(entries, path)
    return tuple(entries)


def append_to_ledger(path: Path, entries: Sequence[LedgerEntry]) -> None:
    """Append `entries`. A record already in the ledger is never written twice."""
    if not entries:
        return
    _check_unique([*read_ledger(path), *entries], path)
    # A hand-edited file may lack its final newline; never glue two entries onto one line.
    needs_newline = path.is_file() and path.read_bytes()[-1:] not in (b"", b"\n")
    with path.open("a", encoding="utf-8") as ledger:
        if needs_newline:
            ledger.write("\n")
        for entry in entries:
            ledger.write(json.dumps(_serialise(entry), ensure_ascii=False) + "\n")


def _check_unique(entries: Iterable[LedgerEntry], path: Path) -> None:
    seen: set[str] = set()
    for entry in entries:
        if entry.record.id in seen:
            raise EvidenceError(f"{path}: record {entry.record.id} would be screened twice")
        seen.add(entry.record.id)


def _serialise(entry: LedgerEntry) -> dict[str, Any]:
    record, triage, eligibility = entry.record, entry.triage, entry.eligibility
    rule = entry.rule_exclusion
    return {
        "record": record.id,
        "source": record.source,
        "kind": record.kind,
        "title": record.title,
        "entry_date": record.entry_date.isoformat(),
        "pmid": record.pmid,
        "doi": record.doi,
        "registry_ids": list(record.registry_ids),
        "search_window": {
            "start": entry.search_window.start.isoformat(),
            "end": entry.search_window.end.isoformat(),
        },
        "screened_on": entry.screened_on.isoformat(),
        "pipeline_version": entry.pipeline_version,
        "rule_exclusion": None if rule is None else {"rule": rule.rule, "reason": rule.reason},
        "triage": None
        if triage is None
        else {"decision": triage.decision, "reason": triage.reason, "model": triage.model},
        "eligibility": None
        if eligibility is None
        else {
            "decision": eligibility.decision,
            "exclusion_category": eligibility.exclusion_category,
            "reason": eligibility.reason,
            "model": eligibility.model,
        },
    }


def _parse(data: dict[str, Any]) -> LedgerEntry:
    """One ledger line. Lines written before ADR-0006 have no `kind` or `rule_exclusion`:
    they are journal articles that the models screened."""
    triage, eligibility = data["triage"], data["eligibility"]
    rule = data.get("rule_exclusion")
    return LedgerEntry(
        record=ScreenedRecord(
            id=str(data["record"]),
            source=str(data["source"]),
            kind=cast(RecordKind, _one_of(data.get("kind", "journal_article"), RECORD_KINDS)),
            title=str(data["title"]),
            entry_date=date.fromisoformat(data["entry_date"]),
            pmid=_optional(data["pmid"]),
            doi=_optional(data["doi"]),
            registry_ids=tuple(str(i) for i in data["registry_ids"]),
        ),
        search_window=DateRange(
            start=date.fromisoformat(data["search_window"]["start"]),
            end=date.fromisoformat(data["search_window"]["end"]),
        ),
        screened_on=date.fromisoformat(data["screened_on"]),
        pipeline_version=str(data["pipeline_version"]),
        triage=None
        if triage is None
        else TriageJudgement(
            decision=cast(TriageDecision, _one_of(triage["decision"], TRIAGE_DECISIONS)),
            reason=str(triage["reason"]),
            model=str(triage["model"]),
        ),
        eligibility=None if eligibility is None else _parse_eligibility(eligibility),
        rule_exclusion=None
        if rule is None
        else RuleExclusion(
            rule=cast(ExclusionRule, _one_of(rule["rule"], EXCLUSION_RULES)),
            reason=str(rule["reason"]),
        ),
    )


def _parse_eligibility(data: dict[str, Any]) -> EligibilityJudgement:
    decision = _one_of(data["decision"], ELIGIBILITY_DECISIONS)
    category = data["exclusion_category"]
    if (decision == "exclude") != (category is not None):
        raise ValueError("exclusion_category is set exactly when the decision is exclude")
    return EligibilityJudgement(
        decision=cast(EligibilityDecision, decision),
        exclusion_category=None
        if category is None
        else cast(ExclusionCategory, _one_of(category, EXCLUSION_CATEGORIES)),
        reason=str(data["reason"]),
        model=str(data["model"]),
    )


def _optional(value: object) -> str | None:
    return None if value is None else str(value)


def _one_of(value: object, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ValueError(f"expected one of {allowed}, got {value!r}")
    return str(value)
