"""Score a back-test's Screening Ledger against the Seed's verdicts (ADR-0008).

Sensitivity is counted per Seed-included study, because one study often has several
reports and needs only one of them kept. Specificity is counted per record that belongs
to no Seed-included study. "Uncertain" goes to a human, so it counts as kept.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from meta_project.benchmark._back_test_set import (
    BackTestSet,
    SeedDecision,
    SeedStudy,
    study_identifiers,
)
from meta_project.benchmark._identifiers import identifier_keys
from meta_project.evidence import EligibilityDecision, LedgerEntry, ScreenedRecord

Stage = Literal["search", "triage", "eligibility"]
RecordDecision = Literal["excluded_at_triage", "excluded_at_eligibility", "uncertain", "included"]
DisagreementKind = Literal["missed_included_study", "kept_record_seed_did_not_include"]

_AFTER_ELIGIBILITY: dict[EligibilityDecision, RecordDecision] = {
    "include": "included",
    "uncertain": "uncertain",
    "exclude": "excluded_at_eligibility",
}


@dataclass(frozen=True)
class Rate:
    agreed: int
    total: int


@dataclass(frozen=True)
class StageRates:
    triage: Rate
    """Of the cases the search found."""
    eligibility: Rate
    """Of the cases that passed triage."""
    overall: Rate
    """Of every case; for sensitivity this counts studies the search never found."""


@dataclass(frozen=True)
class RecordVerdict:
    record_id: str
    title: str
    decision: RecordDecision
    reason: str
    """The automation's reason for `decision`, from the stage that made it."""


@dataclass(frozen=True)
class Disagreement:
    kind: DisagreementKind
    study: str | None
    """The Seed study's label, or None for a record the Seed never judged by name."""
    stage: Stage
    """Where the automation parted from the Seed."""
    seed_decision: SeedDecision | None
    """None for a record the Seed never named (it counts as one the Seed did not include)."""
    seed_reason: str | None
    records: tuple[RecordVerdict, ...]
    """The automation's verdict on each record involved; empty when the search missed it."""


@dataclass(frozen=True)
class ScreeningScore:
    records_screened: int
    records_held_for_human: int
    """Records with an uncertain eligibility decision, which count as kept."""
    sensitivity: StageRates
    specificity: StageRates
    disagreements: tuple[Disagreement, ...]


def score_screening(ledger: Sequence[LedgerEntry], back_test: BackTestSet) -> ScreeningScore:
    by_study, others = match_records(ledger, back_test)
    included_studies = [s for s in back_test.studies if s.seed_decision == "include"]
    return ScreeningScore(
        records_screened=len(ledger),
        records_held_for_human=sum(e.final_decision == "uncertain" for e in ledger),
        sensitivity=_sensitivity(included_studies, by_study),
        specificity=_specificity([entry for entry, _ in others]),
        disagreements=(
            *_missed_studies(included_studies, by_study),
            *_kept_others(others),
        ),
    )


def match_records(
    ledger: Sequence[LedgerEntry], back_test: BackTestSet
) -> tuple[dict[str, list[LedgerEntry]], list[tuple[LedgerEntry, SeedStudy | None]]]:
    """Each Seed-included study's records, by its label, in ledger order; and every other
    record, with the Seed-excluded study it belongs to, if any. A record matches a study when
    any identifier matches. A joint report of several Seed-included trials is a record of
    each of them."""
    owners: dict[str, list[SeedStudy]] = {}
    for study in back_test.studies:
        for identifier in study_identifiers(study):
            owners.setdefault(identifier, []).append(study)
    by_study: dict[str, list[LedgerEntry]] = {}
    others: list[tuple[LedgerEntry, SeedStudy | None]] = []
    for entry in ledger:
        matches = list(
            dict.fromkeys(s for i in _record_identifiers(entry.record) for s in owners.get(i, ()))
        )
        included = [s for s in matches if s.seed_decision == "include"]
        for study in included:
            by_study.setdefault(study.label, []).append(entry)
        if not included:
            others.append((entry, matches[0] if matches else None))
    return by_study, others


def _sensitivity(
    studies: Sequence[SeedStudy], by_study: dict[str, list[LedgerEntry]]
) -> StageRates:
    found = [by_study[s.label] for s in studies if s.label in by_study]
    passed_triage = [records for records in found if any(_passed_triage(e) for e in records)]
    kept = [records for records in passed_triage if any(_kept(e) for e in records)]
    return StageRates(
        triage=Rate(len(passed_triage), len(found)),
        eligibility=Rate(len(kept), len(passed_triage)),
        overall=Rate(len(kept), len(studies)),
    )


def _specificity(entries: Sequence[LedgerEntry]) -> StageRates:
    passed_triage = [e for e in entries if _passed_triage(e)]
    return StageRates(
        triage=Rate(len(entries) - len(passed_triage), len(entries)),
        eligibility=Rate(sum(not _kept(e) for e in passed_triage), len(passed_triage)),
        overall=Rate(sum(not _kept(e) for e in entries), len(entries)),
    )


def _missed_studies(
    studies: Sequence[SeedStudy], by_study: dict[str, list[LedgerEntry]]
) -> list[Disagreement]:
    missed = []
    for study in studies:
        entries = by_study.get(study.label, [])
        if any(_kept(e) for e in entries):
            continue
        stage: Stage = (
            "search"
            if not entries
            else "eligibility"
            if any(_passed_triage(e) for e in entries)
            else "triage"
        )
        missed.append(
            Disagreement(
                kind="missed_included_study",
                study=study.label,
                stage=stage,
                seed_decision="include",
                seed_reason=None,
                records=tuple(_verdict(e) for e in entries),
            )
        )
    return missed


def _kept_others(others: Sequence[tuple[LedgerEntry, SeedStudy | None]]) -> list[Disagreement]:
    return [
        Disagreement(
            kind="kept_record_seed_did_not_include",
            study=None if study is None else study.label,
            stage="eligibility",
            seed_decision=None if study is None else study.seed_decision,
            seed_reason=None if study is None else study.seed_reason,
            records=(_verdict(entry),),
        )
        for entry, study in others
        if _kept(entry)
    ]


def _verdict(entry: LedgerEntry) -> RecordVerdict:
    record, eligibility = entry.record, entry.eligibility
    if eligibility is None:
        # A rule exclusion (a preprint, ADR-0007) stands in for triage: both are the first stage.
        first = entry.triage or entry.rule_exclusion
        reason = "" if first is None else first.reason
        return RecordVerdict(record.id, record.title, "excluded_at_triage", reason)
    decision = _AFTER_ELIGIBILITY[eligibility.decision]
    return RecordVerdict(record.id, record.title, decision, eligibility.reason)


def _passed_triage(entry: LedgerEntry) -> bool:
    return entry.eligibility is not None


def _kept(entry: LedgerEntry) -> bool:
    return entry.final_decision != "exclude"


def _record_identifiers(record: ScreenedRecord) -> list[str]:
    return identifier_keys(
        [record.pmid] if record.pmid else [],
        [record.doi] if record.doi else [],
        record.registry_ids,
    )
