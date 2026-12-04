"""The PRISMA flow of a Living Meta-analysis's daily search, counted from its Screening Ledger."""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Literal, TypedDict

from meta_project.evidence import (
    EligibilityDecision,
    ExclusionCategory,
    LedgerEntry,
)

ReportedExclusion = ExclusionCategory | Literal["excluded_by_maintainer"]
"""Why a record was excluded: the model's category, or the Maintainer's decision on an
Escalation."""

EXCLUSION_LABELS: dict[ReportedExclusion, str] = {
    "not_randomised": "Not a randomised trial",
    "wrong_population": "Ineligible population",
    "wrong_intervention": "Ineligible intervention",
    "wrong_comparator": "Ineligible comparator",
    "no_eligible_outcome": "No eligible Outcome",
    "not_a_trial_report": "Not a trial report",
    "other": "Other reason",
    "excluded_by_maintainer": "Excluded by the Maintainer after an Escalation",
}


class ExclusionReasonJson(TypedDict):
    category: ReportedExclusion
    label: str
    count: int


class PrismaJson(TypedDict):
    recordsScreened: int
    excludedAsPreprints: int
    excludedAtTriage: int
    assessedForEligibility: int
    excludedAtEligibility: int
    exclusionReasons: list[ExclusionReasonJson]
    awaitingHumanDecision: int
    eligible: int


class ScreeningJson(TypedDict):
    lastUpdated: str | None
    prisma: PrismaJson


def screening_summary(
    ledger: Sequence[LedgerEntry], decisions: Mapping[str, EligibilityDecision]
) -> ScreeningJson:
    """Count the flow from the ledger, with each record's eligibility as it now stands
    (`decisions`, by record id): held for the Maintainer counts as awaiting a decision, and
    the Maintainer's decision replaces the model's. A record missing from `decisions` keeps
    its ledger decision."""
    assessed = [e for e in ledger if e.eligibility is not None]
    preprints = sum(1 for e in ledger if e.rule_exclusion and e.rule_exclusion.rule == "preprint")
    triaged = sum(1 for e in ledger if e.triage is not None)
    now: Counter[EligibilityDecision] = Counter()
    reasons: Counter[ReportedExclusion] = Counter()
    for entry in assessed:
        decision = decisions.get(entry.record.id, entry.final_decision)
        now[decision] += 1
        if decision == "exclude":
            category = entry.eligibility.exclusion_category if entry.eligibility else None
            reasons[category or "excluded_by_maintainer"] += 1
    last = max((e.screened_on for e in ledger), default=None)
    return {
        "lastUpdated": None if last is None else last.isoformat(),
        "prisma": {
            "recordsScreened": len(ledger),
            "excludedAsPreprints": preprints,
            "excludedAtTriage": triaged - len(assessed),
            "assessedForEligibility": len(assessed),
            "excludedAtEligibility": now["exclude"],
            "exclusionReasons": [
                {"category": c, "label": label, "count": reasons[c]}
                for c, label in EXCLUSION_LABELS.items()
                if reasons[c]
            ],
            "awaitingHumanDecision": now["uncertain"],
            "eligible": now["include"],
        },
    }
