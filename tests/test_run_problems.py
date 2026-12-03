"""Seam 1: what a daily run does when it can't finish (#20).

The spending cap stopping the run, and a run failure opening one issue. The search
source, the LLM client and the issue tracker are in-memory fakes; the spend log is real.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from test_daily_search import LMA, FakeLlm, FakePubMed, _record, _store

from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueRef
from meta_project.llm import (
    LlmReply,
    LlmRequest,
    SpendCappedClient,
    SpendEntry,
    SpendLog,
    Usage,
)
from meta_project.pipeline import run_daily_search
from meta_project.search import Record, SearchWindow, SourceError

SECOND_LMA = "second-lma"


@dataclass
class FakeIssues:
    opened: list[Issue] = field(default_factory=list)

    def open(self, issue: Issue) -> IssueRef:
        self.opened.append(issue)
        return IssueRef(number=len(self.opened), url=f"https://example.test/{len(self.opened)}")


def _two_lma_store(tmp_path: Path) -> EvidenceStore:
    store = _store(tmp_path)
    first = tmp_path / LMA / "living-meta-analysis.yaml"
    second = tmp_path / SECOND_LMA
    second.mkdir()
    (second / "living-meta-analysis.yaml").write_text(
        first.read_text(encoding="utf-8").replace(f"id: {LMA}", f"id: {SECOND_LMA}"),
        encoding="utf-8",
    )
    return store


def test_reaching_the_cap_stops_the_whole_run_before_the_call_and_opens_one_issue(
    tmp_path: Path,
) -> None:
    (tmp_path / "evidence").mkdir()
    store = _two_lma_store(tmp_path / "evidence")
    log = SpendLog(tmp_path / "llm-spend")
    log.record(
        SpendEntry(
            at=datetime(2026, 12, 1, 6, tzinfo=UTC),
            model="claude-opus-5-5",
            subject="pubmed:0",
            input_tokens=0,
            output_tokens=0,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=0,
            usd=Decimal("49.90"),
        )
    )
    inner = FakeLlm()
    llm = SpendCappedClient(
        inner, log, cap_usd=Decimal(50), now=lambda: datetime(2026, 12, 3, 5, tzinfo=UTC)
    )
    pubmed = FakePubMed([_record("1", date(2026, 11, 20))])
    issues = FakeIssues()

    report = run_daily_search(
        store, date(2026, 12, 3), sources={"pubmed": pubmed}, llm=llm, issues=issues
    )

    # $0.10 is left: the Haiku triage call fits, the Opus eligibility call could go over.
    assert inner.calls == [("claude-haiku-5-5", "pubmed:1")], "the Opus call is never made"
    assert [issue.title for issue in issues.opened] == ["LLM spending cap reached for 2026-12"]
    assert report.issue is not None
    searched_twice = len(pubmed.windows) != len(set(pubmed.windows))
    assert not searched_twice, "the second Living Meta-analysis is not searched"
    assert store.load(LMA).screening_ledger == ()


def test_a_failing_source_opens_one_issue_and_the_next_run_covers_the_missed_day(
    tmp_path: Path,
) -> None:
    store = _two_lma_store(tmp_path)

    @dataclass
    class PubMedDown(FakePubMed):
        down: bool = True

        def search(self, query: str, window: SearchWindow) -> list[Record]:
            if self.down:
                raise SourceError("PubMed answered 503")
            return super().search(query, window)

    missed = _record("1", date(2026, 12, 2))
    pubmed = PubMedDown([missed])
    issues = FakeIssues()

    failed_day = run_daily_search(
        store, date(2026, 12, 2), sources={"pubmed": pubmed}, llm=FakeLlm(), issues=issues
    )

    assert len(issues.opened) == 1, "one issue for the run, not one per Living Meta-analysis"
    assert issues.opened[0].title == "Daily run failed"
    assert LMA in issues.opened[0].body and SECOND_LMA in issues.opened[0].body
    assert "PubMed answered 503" in issues.opened[0].body
    assert failed_day.issue is not None

    pubmed.down = False
    next_day = run_daily_search(
        store, date(2026, 12, 3), sources={"pubmed": pubmed}, llm=FakeLlm(), issues=issues
    )

    assert next_day.issue is None
    assert len(issues.opened) == 1
    for living_meta_analysis_id in (LMA, SECOND_LMA):
        ledger = store.load(living_meta_analysis_id).screening_ledger
        assert [entry.record.id for entry in ledger] == [missed.id]


def test_spend_from_last_month_does_not_count_and_each_call_is_logged(tmp_path: Path) -> None:
    log = SpendLog(tmp_path)
    clock = [datetime(2026, 11, 30, 23, 59, tzinfo=UTC)]

    @dataclass
    class Priced:
        calls: int = 0

        def complete_json(self, request: LlmRequest) -> LlmReply:
            self.calls += 1
            return LlmReply(
                data={}, model=request.model, usage=Usage(input_tokens=1000, output_tokens=500)
            )

    inner = Priced()
    llm = SpendCappedClient(inner, log, cap_usd=Decimal("1.00"), now=lambda: clock[0])
    request = LlmRequest(
        model="claude-opus-5-5",
        system="s",
        prompt="p",
        output_schema={"type": "object"},
        effort="high",
        subject="pubmed:9",
        max_tokens=16000,
    )

    llm.complete_json(request)
    # $4/MTok in, $20/MTok out: 1000 * 4e-6 + 500 * 20e-6.
    assert log.month_total("2026-11") == Decimal("0.014")
    log.record(
        SpendEntry(
            at=clock[0],
            model="claude-opus-5-5",
            subject="earlier",
            input_tokens=0,
            output_tokens=0,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=0,
            usd=Decimal("0.99"),
        )
    )

    clock[0] = datetime(2026, 12, 1, 0, 1, tzinfo=UTC)
    llm.complete_json(request)

    assert inner.calls == 2, "November's $1.00 doesn't count against December"
    assert log.month_total("2026-12") == Decimal("0.014")
