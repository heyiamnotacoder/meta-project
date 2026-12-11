"""The Seed-study check (#96): a candidate screening Prompt Set screens the reports of every
study a back-test set's Seed included, fetched by PMID, so prompt tuning can show it loses
no back-test study the live set kept. It runs no search and writes nothing to the evidence
store; every model reply is kept (`RecordedReplies`), as in a Tuning Run.

The back-test set is built in the test; PubMed and the LLM are scripted fakes.
"""

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from meta_project import screening
from meta_project.benchmark import (
    BackTestSet,
    RecordedReplies,
    SeedStudy,
    run_seed_study_check,
    write_seed_study_check_report,
)
from meta_project.llm import LlmReply, LlmRequest
from meta_project.search import Record

RULE = "Randomised trials of any topical drug in people with the condition."
RAN_ON = date(2026, 12, 10)

BACK_TEST = BackTestSet(
    living_meta_analysis_id="test-lma",
    seed="Seed et al. 2024",
    as_of=date(2021, 6, 29),
    through=date(2023, 6, 29),
    studies=(
        SeedStudy("Alpha 2022", "include", None, pmids=("1", "2")),
        SeedStudy("Beta 2022", "include", None, pmids=("3",)),
        SeedStudy("Gamma 2022", "include", None, registry_ids=("NCT00000009",)),
        SeedStudy("Delta 2022", "exclude", "Children only.", pmids=("4",)),
    ),
)

# What the scripted model answers for each record: "triage-exclude" or an eligibility answer.
ANSWERS = {"pubmed:1": "exclude", "pubmed:2": "uncertain", "pubmed:3": "triage-exclude"}


class FakePubMed:
    def __init__(self) -> None:
        self.fetched: list[str] = []

    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        self.fetched.extend(native_ids)
        return [
            Record(
                source="pubmed",
                native_id=i,
                title=f"Title {i}",
                abstract=f"Abstract {i}.",
                entry_date=date(2022, 1, 1),
                pmid=i,
            )
            for i in native_ids
        ]


class ScriptedLlm:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def complete_json(self, request: LlmRequest) -> LlmReply:
        self.asked.append(request.subject)
        answer = ANSWERS[request.subject]
        if request.model == screening.SCREENING_VERSION.triage_model:
            decision = "exclude" if answer == "triage-exclude" else "pass"
            return LlmReply({"decision": decision, "reason": "Triage."}, request.model)
        category = "other" if answer == "exclude" else "none"
        return LlmReply(
            {"decision": answer, "exclusion_category": category, "reason": f"Judged {answer}."},
            request.model,
        )


def test_each_included_seed_study_with_a_pmid_is_screened_and_scored(tmp_path: Path) -> None:
    pubmed, llm = FakePubMed(), ScriptedLlm()
    check = run_seed_study_check(
        BACK_TEST,
        RULE,
        screening.LIVE_PROMPT_SET,
        pubmed=pubmed,
        llm=RecordedReplies(tmp_path / "replies.jsonl", llm),
        ran_on=RAN_ON,
    )

    # Only the included studies' reports are fetched: the Seed's exclusions aren't checked.
    assert sorted(pubmed.fetched) == ["1", "2", "3"]
    # Alpha is kept by its uncertain report; Beta is lost at triage; Gamma has no PMID.
    assert check.score.sensitivity.overall.agreed == 1
    assert check.score.sensitivity.overall.total == 2
    assert [d.study for d in check.lost] == ["Beta 2022"]
    assert check.lost[0].stage == "triage"
    assert check.not_checked == ("Gamma 2022",)

    # A second run asks nothing again.
    again = ScriptedLlm()
    run_seed_study_check(
        BACK_TEST,
        RULE,
        screening.LIVE_PROMPT_SET,
        pubmed=FakePubMed(),
        llm=RecordedReplies(tmp_path / "replies.jsonl", again),
        ran_on=RAN_ON,
    )
    assert again.asked == []


def test_the_report_names_the_prompt_set_and_stays_with_the_tuning_reports(
    tmp_path: Path,
) -> None:
    check = run_seed_study_check(
        BACK_TEST,
        RULE,
        screening.PROMPT_SETS.get("screening-2"),
        pubmed=FakePubMed(),
        llm=ScriptedLlm(),
        ran_on=RAN_ON,
    )

    path = write_seed_study_check_report(check, tmp_path, "abc1234")

    assert path == tmp_path / "tuning" / "seed-studies--test-lma--screening-2.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["promptSet"]["id"] == "screening-2"
    assert report["eligibilityRule"] == RULE
    assert report["sensitivity"]["overall"] == {"agreed": 1, "total": 2}
    assert report["notChecked"] == ["Gamma 2022"]
    assert [d["study"] for d in report["lost"]] == ["Beta 2022"]
