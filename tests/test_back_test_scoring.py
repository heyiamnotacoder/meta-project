"""Back-test scoring (#22): the automation's screening against the Seed's own verdicts.

Sensitivity is counted per Seed-included study (a study has several reports), specificity
per other record, and every disagreement is listed with the automation's reason (ADR-0008).
"""

from datetime import date
from typing import Any

from meta_project.benchmark import BackTestSet, Rate, SeedStudy, score_screening
from meta_project.evidence import (
    DateRange,
    EligibilityDecision,
    EligibilityJudgement,
    ExclusionCategory,
    LedgerEntry,
    ScreenedRecord,
    TriageJudgement,
)

WINDOW = DateRange(date(2021, 6, 29), date(2023, 6, 29))


def _entry(
    pmid: str,
    triage: TriageJudgement,
    eligibility: EligibilityJudgement | None,
    doi: str | None = None,
    registry_ids: tuple[str, ...] = (),
) -> LedgerEntry:
    record = ScreenedRecord(
        id=f"pubmed:{pmid}",
        source="pubmed",
        title=f"Trial {pmid}",
        entry_date=date(2022, 1, 1),
        pmid=pmid,
        doi=doi,
        registry_ids=registry_ids,
    )
    return LedgerEntry(record, WINDOW, WINDOW.end, "test", triage, eligibility)


def _out_at_triage(pmid: str, reason: str) -> LedgerEntry:
    return _entry(pmid, TriageJudgement("exclude", reason, "haiku"), None)


def _assessed(pmid: str, decision: EligibilityDecision, reason: str, **ids: Any) -> LedgerEntry:
    category: ExclusionCategory | None = "wrong_population" if decision == "exclude" else None
    return _entry(
        pmid,
        TriageJudgement("pass", "Could be eligible.", "haiku"),
        EligibilityJudgement(decision, category, reason, "opus"),
        **ids,
    )


def _included(label: str, *pmids: str, registry_ids: tuple[str, ...] = ()) -> SeedStudy:
    return SeedStudy(label, "include", None, pmids=pmids, registry_ids=registry_ids)


BACK_TEST = BackTestSet(
    living_meta_analysis_id="topical-ad",
    seed="Test Seed 2024",
    as_of=WINDOW.start,
    through=WINDOW.end,
    studies=(
        _included("Kept 2022", "101"),
        _included("Two reports 2022", "102", "103"),
        _included("Lost at triage 2022", "104"),
        _included("Lost at eligibility 2022", registry_ids=("NCT00000004",)),
        _included("Never found 2023", "106"),
        SeedStudy("Seed excluded 2022", "exclude", "Systemic drug", dois=("10.1000/f",)),
    ),
)

LEDGER = (
    _assessed("101", "include", "Topical RCT in AD."),
    _out_at_triage("102", "Secondary analysis of an earlier report."),
    _assessed("103", "uncertain", "Unclear whether participants had AD."),
    _out_at_triage("104", "Not a randomised trial."),
    _assessed("105", "exclude", "Adults with psoriasis.", registry_ids=("nct00000004",)),
    _assessed("107", "include", "Looks topical.", doi="10.1000/F"),
    _out_at_triage("108", "Narrative review."),
    _assessed("109", "exclude", "Hand eczema, not AD."),
    _assessed("110", "include", "Topical RCT in AD."),
)


def test_sensitivity_counts_studies_and_specificity_counts_other_records() -> None:
    score = score_screening(LEDGER, BACK_TEST)

    # 5 Seed-included studies, 4 found by the search; "uncertain" goes to a human, so it's kept.
    assert score.sensitivity.triage == Rate(agreed=3, total=4)
    assert score.sensitivity.eligibility == Rate(agreed=2, total=3)
    assert score.sensitivity.overall == Rate(agreed=2, total=5)
    # 4 records that belong to no Seed-included study.
    assert score.specificity.triage == Rate(agreed=1, total=4)
    assert score.specificity.eligibility == Rate(agreed=1, total=3)
    assert score.specificity.overall == Rate(agreed=2, total=4)
    assert score.records_screened == 9
    assert score.records_held_for_human == 1


def test_every_disagreement_is_listed_with_the_automations_reason() -> None:
    disagreements = score_screening(LEDGER, BACK_TEST).disagreements

    summary = [
        (
            d.kind,
            d.study,
            d.seed_decision,
            d.stage,
            d.seed_reason,
            [(r.record_id, r.decision, r.reason) for r in d.records],
        )
        for d in disagreements
    ]
    assert summary == [
        (
            "missed_included_study",
            "Lost at triage 2022",
            "include",
            "triage",
            None,
            [("pubmed:104", "excluded_at_triage", "Not a randomised trial.")],
        ),
        (
            "missed_included_study",
            "Lost at eligibility 2022",
            "include",
            "eligibility",
            None,
            [("pubmed:105", "excluded_at_eligibility", "Adults with psoriasis.")],
        ),
        ("missed_included_study", "Never found 2023", "include", "search", None, []),
        (
            "kept_record_seed_did_not_include",
            "Seed excluded 2022",
            "exclude",
            "eligibility",
            "Systemic drug",
            [("pubmed:107", "included", "Looks topical.")],
        ),
        (
            "kept_record_seed_did_not_include",
            None,
            None,
            "eligibility",
            None,
            [("pubmed:110", "included", "Topical RCT in AD.")],
        ),
    ]


def test_a_joint_report_is_a_record_of_every_trial_it_reports() -> None:
    # One paper reporting two Seed-included trials (as ADvocate1 and ADvocate2 share theirs):
    # keeping it keeps both, and it is no record "the Seed did not include".
    joint = BackTestSet(
        living_meta_analysis_id="systemic-ad",
        seed="Test Seed 2024",
        as_of=WINDOW.start,
        through=WINDOW.end,
        studies=(
            _included("Trial one 2023", "201", registry_ids=("NCT00000201",)),
            _included("Trial two 2023", "201", registry_ids=("NCT00000202",)),
        ),
    )
    ledger = (
        _assessed("201", "include", "Two RCTs.", registry_ids=("NCT00000201", "NCT00000202")),
    )

    score = score_screening(ledger, joint)

    assert score.sensitivity.overall == Rate(agreed=2, total=2)
    assert score.specificity.overall == Rate(agreed=0, total=0)
    assert score.disagreements == ()
