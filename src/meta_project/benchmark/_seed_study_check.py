"""The Seed-study check (#96): the regression check of prompt tuning. A candidate screening
Prompt Set screens the reports of every study a back-test set's Seed included, fetched by
PMID, and is scored against the back-test set, so a candidate can be shown to lose no
back-test study the live set kept.

A back-test (ADR-0008) answers this only for the live Prompt Set and only after screening
a whole search window. This screens just the studies that matter for the question, with any
Prompt Set, like a Tuning Run (ADR-0027): no search, nothing written to the evidence store,
every reply kept by the caller's `RecordedReplies`. Its specificity means nothing (every
record screened belongs to an included study), so only sensitivity is reported.
"""

from dataclasses import dataclass, replace
from datetime import date

from meta_project import screening
from meta_project.benchmark._back_test_set import BackTestSet
from meta_project.benchmark._scoring import Disagreement, ScreeningScore, score_screening
from meta_project.benchmark._screen_at_a_time import screen_at_a_time
from meta_project.evidence import DateRange, LedgerEntry
from meta_project.llm import LlmClient
from meta_project.search import RecordFetcher


@dataclass(frozen=True)
class SeedStudyCheck:
    back_test: BackTestSet
    prompt_set: screening.PromptSet
    prompt_set_locked: bool
    eligibility_rule: str
    """The rule the models were given: checks under different rules don't compare."""
    ran_on: date
    ledger: tuple[LedgerEntry, ...]
    score: ScreeningScore
    """Scored against the Seed's included studies that were checked."""
    not_checked: tuple[str, ...]
    """Included studies with no report PubMed returned (none named, or none found): a
    back-test finds those through other sources, so this check can't say."""

    @property
    def lost(self) -> tuple[Disagreement, ...]:
        """The included studies none of whose reports the Prompt Set kept."""
        return tuple(d for d in self.score.disagreements if d.kind == "missed_included_study")


def run_seed_study_check(
    back_test: BackTestSet,
    eligibility_rule: str,
    prompt_set: screening.PromptSet,
    *,
    pubmed: RecordFetcher,
    llm: LlmClient,
    ran_on: date,
    at_a_time: int = 4,
) -> SeedStudyCheck:
    """Screen every PubMed report of each study the Seed included with `prompt_set`, up to
    `at_a_time` records at once, and score them against the Seed."""
    included = [s for s in back_test.studies if s.seed_decision == "include"]
    pmids = list(dict.fromkeys(p for s in included for p in s.pmids))
    records = pubmed.fetch(pmids) if pmids else []
    found = {r.pmid for r in records}
    checked = tuple(s for s in included if found.intersection(s.pmids))
    window = DateRange(back_test.as_of, back_test.through)
    ledger = tuple(
        screen_at_a_time(
            records,
            rule=eligibility_rule,
            prompt_set=prompt_set,
            llm=llm,
            today=ran_on,
            window=window,
            at_a_time=at_a_time,
        )
    )
    return SeedStudyCheck(
        back_test=back_test,
        prompt_set=prompt_set,
        prompt_set_locked=screening.PROMPT_SETS.is_locked(prompt_set),
        eligibility_rule=eligibility_rule,
        ran_on=ran_on,
        ledger=ledger,
        score=score_screening(ledger, replace(back_test, studies=checked)),
        not_checked=tuple(s.label for s in included if s not in checked),
    )
