"""The PRISMA flow of a Living Meta-analysis's daily search, counted from its Screening Ledger."""

from collections import Counter
from collections.abc import Sequence
from typing import TypedDict

from meta_project.evidence import EXCLUSION_CATEGORIES, ExclusionCategory, LedgerEntry

EXCLUSION_LABELS: dict[ExclusionCategory, str] = {
    "not_randomised": "Not a randomised trial",
    "wrong_population": "Ineligible population",
    "wrong_intervention": "Ineligible intervention",
    "wrong_comparator": "Ineligible comparator",
    "no_eligible_outcome": "No eligible Outcome",
    "not_a_trial_report": "Not a trial report",
    "other": "Other reason",
}


class ExclusionReasonJson(TypedDict):
    category: ExclusionCategory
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


def screening_summary(ledger: Sequence[LedgerEntry]) -> ScreeningJson:
    assessed = [e.eligibility for e in ledger if e.eligibility is not None]
    preprints = sum(1 for e in ledger if e.rule_exclusion and e.rule_exclusion.rule == "preprint")
    triaged = sum(1 for e in ledger if e.triage is not None)
    decisions = Counter(judgement.decision for judgement in assessed)
    reasons = Counter(j.exclusion_category for j in assessed if j.exclusion_category is not None)
    last = max((e.screened_on for e in ledger), default=None)
    return {
        "lastUpdated": None if last is None else last.isoformat(),
        "prisma": {
            "recordsScreened": len(ledger),
            "excludedAsPreprints": preprints,
            "excludedAtTriage": triaged - len(assessed),
            "assessedForEligibility": len(assessed),
            "excludedAtEligibility": decisions["exclude"],
            "exclusionReasons": [
                {"category": c, "label": EXCLUSION_LABELS[c], "count": reasons[c]}
                for c in EXCLUSION_CATEGORIES
                if reasons[c]
            ],
            "awaitingHumanDecision": decisions["uncertain"],
            "eligible": decisions["include"],
        },
    }
