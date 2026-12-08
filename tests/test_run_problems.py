"""Seam 1: what a daily run does when it can't finish (#20).

The spending cap stopping the run, and a run failure opening one issue. The search
source, the LLM client and the issue tracker are in-memory fakes; the spend log is real.
"""

import threading
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from test_daily_search import LMA, VERSION, FakeLlm, FakeSource, _record, _store

from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.llm import (
    LlmReply,
    LlmRequest,
    SpendCappedClient,
    SpendEntry,
    SpendingCapReached,
    SpendLog,
    Usage,
    UsageLimitReached,
)
from meta_project.llm._pricing import most_it_could_cost
from meta_project.pipeline import run_daily_update
from meta_project.retrieval import Retriever
from meta_project.search import Record, SearchWindow, SourceError

SECOND_LMA = "test-lma-2"
"""Sorts after `LMA`, so it is run second."""
DECEMBER_3RD = datetime(2026, 12, 3, 5, tzinfo=UTC)
CAP_ISSUE = "LLM spending cap reached for 2026-12"
NO_SOURCES = Retriever([])
"""Eligible records wait for source text, so these runs only search and screen."""


@dataclass
class FakeIssues:
    opened: list[Issue] = field(default_factory=list)

    def open(self, issue: Issue) -> IssueRef:
        self.opened.append(issue)
        return IssueRef(number=len(self.opened), url=f"https://example.test/{len(self.opened)}")

    def comments(self, number: int) -> list[IssueComment]:
        return []

    def close(self, number: int, comment: str) -> None:
        raise AssertionError("these runs raise no Escalation, so nothing is closed")


@dataclass
class PricedLlm(FakeLlm):
    """Each eligibility call costs $0.30: 15,000 output tokens at Opus 5.5's $20/MTok."""

    def complete_json(self, request: LlmRequest) -> LlmReply:
        reply = super().complete_json(request)
        if request.model != VERSION.eligibility_model:
            return reply
        return LlmReply(reply.data, reply.model, Usage(output_tokens=15_000))


@dataclass
class FlakyPubMed(FakeSource):
    """Fails its first `failures` searches, as a source that is down would."""

    failures: int = 0

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        if self.failures:
            self.failures -= 1
            raise SourceError("PubMed answered 503")
        return super().search(query, window)


def _two_lma_store(root: Path) -> EvidenceStore:
    root.mkdir(exist_ok=True)
    store = _store(root)
    definition = (root / LMA / "living-meta-analysis.yaml").read_text(encoding="utf-8")
    (root / SECOND_LMA).mkdir()
    (root / SECOND_LMA / "living-meta-analysis.yaml").write_text(
        definition.replace(f"id: {LMA}", f"id: {SECOND_LMA}"), encoding="utf-8"
    )
    return store


def _capped(inner: FakeLlm, tmp_path: Path, already_spent: str) -> SpendCappedClient:
    log = SpendLog(tmp_path / "llm-spend")
    log.record(
        SpendEntry(DECEMBER_3RD, "claude-opus-5-5", "earlier", Usage(), Decimal(already_spent))
    )
    return SpendCappedClient(inner, log, cap_usd=Decimal(50), now=lambda: DECEMBER_3RD)


def test_reaching_the_cap_stops_the_whole_run_before_the_call_and_opens_one_issue(
    tmp_path: Path,
) -> None:
    store = _two_lma_store(tmp_path / "evidence")
    inner = PricedLlm()
    # $0.50 left: record 1's Opus call (at most ~$0.33) fits, then costs $0.30. With $0.20
    # left, record 2's Opus call could go over the cap.
    llm = _capped(inner, tmp_path, already_spent="49.50")
    pubmed = FakeSource([_record("1", date(2026, 11, 20)), _record("2", date(2026, 11, 21))])
    issues = FakeIssues()

    report = run_daily_update(
        store,
        DECEMBER_3RD.date(),
        sources={"pubmed": pubmed},
        retriever=NO_SOURCES,
        llm=llm,
        issues=issues,
        notices=pubmed,
    )

    triage, eligibility = VERSION.triage_model, VERSION.eligibility_model
    assert inner.calls == [(triage, "pubmed:1"), (eligibility, "pubmed:1"), (triage, "pubmed:2")]
    assert [issue.title for issue in issues.opened] == [CAP_ISSUE]
    assert len(report.issues) == 1
    ledger = store.load(LMA).screening_ledger
    assert [entry.record.id for entry in ledger] == ["pubmed:1"], "paid-for work is kept"
    assert store.load(SECOND_LMA).screening_ledger == (), "the run stopped for every one"


def test_a_failure_before_the_cap_stop_is_still_reported(tmp_path: Path) -> None:
    store = _two_lma_store(tmp_path / "evidence")
    pubmed = FlakyPubMed([_record("1", date(2026, 11, 20))], failures=1)
    issues = FakeIssues()

    run_daily_update(
        store,
        DECEMBER_3RD.date(),
        sources={"pubmed": pubmed},
        retriever=NO_SOURCES,
        llm=_capped(PricedLlm(), tmp_path, already_spent="49.90"),
        issues=issues,
        notices=pubmed,
    )

    assert [issue.title for issue in issues.opened] == ["Daily run failed", CAP_ISSUE]
    assert LMA in issues.opened[0].body


def test_a_failing_source_opens_one_issue_and_the_next_run_covers_the_missed_day(
    tmp_path: Path,
) -> None:
    store = _two_lma_store(tmp_path / "evidence")
    missed = _record("1", date(2026, 12, 2))
    pubmed = FlakyPubMed([missed], failures=2)
    issues = FakeIssues()

    failed_day = run_daily_update(
        store,
        date(2026, 12, 2),
        sources={"pubmed": pubmed},
        retriever=NO_SOURCES,
        llm=FakeLlm(),
        issues=issues,
        notices=pubmed,
    )

    assert len(issues.opened) == 1, "one issue for the run, not one per Living Meta-analysis"
    assert issues.opened[0].title == "Daily run failed"
    assert LMA in issues.opened[0].body and SECOND_LMA in issues.opened[0].body
    assert "PubMed answered 503" in issues.opened[0].body
    assert len(failed_day.issues) == 1

    next_day = run_daily_update(
        store,
        date(2026, 12, 3),
        sources={"pubmed": pubmed},
        retriever=NO_SOURCES,
        llm=FakeLlm(),
        issues=issues,
        notices=pubmed,
    )

    assert next_day.issues == ()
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
            return LlmReply({}, request.model, Usage(input_tokens=1000, output_tokens=500))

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
    log.record(SpendEntry(clock[0], "claude-opus-5-5", "earlier", Usage(), Decimal("0.99")))

    clock[0] = datetime(2026, 12, 1, 0, 1, tzinfo=UTC)
    llm.complete_json(request)

    assert inner.calls == 2, "November's $1.00 doesn't count against December"
    assert SpendLog(tmp_path).month_total("2026-12") == Decimal("0.014"), "read back from disk"


@dataclass
class LimitedLlm(FakeLlm):
    """A Claude subscription whose usage limit runs out after `calls_left` calls."""

    calls_left: int = 0

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if self.calls_left == 0:
            raise UsageLimitReached("Claude AI usage limit reached")
        self.calls_left -= 1
        return super().complete_json(request)


def test_reaching_the_subscription_limit_stops_the_whole_run_and_opens_one_issue(
    tmp_path: Path,
) -> None:
    store = _two_lma_store(tmp_path / "evidence")
    llm = LimitedLlm(calls_left=2)
    pubmed = FakeSource([_record("1", date(2026, 11, 20)), _record("2", date(2026, 11, 21))])
    issues = FakeIssues()

    report = run_daily_update(
        store,
        DECEMBER_3RD.date(),
        sources={"pubmed": pubmed},
        retriever=NO_SOURCES,
        llm=llm,
        issues=issues,
        notices=pubmed,
    )

    assert [issue.title for issue in issues.opened] == ["Claude usage limit reached"]
    assert "Claude AI usage limit reached" in issues.opened[0].body
    assert len(report.issues) == 1
    ledger = store.load(LMA).screening_ledger
    assert [entry.record.id for entry in ledger] == ["pubmed:1"], "answered work is kept"
    assert store.load(SECOND_LMA).screening_ledger == (), "the run stopped for every one"


def test_calls_made_at_once_cannot_take_the_month_over_the_cap_together(
    tmp_path: Path,
) -> None:
    """A Tuning Run screens a few records at once (#94). A call under way counts against
    the cap at the most it could cost, so a second call that would only fit if the first
    turned out cheap is refused."""
    entered, release = threading.Event(), threading.Event()

    class SlowLlm:
        def complete_json(self, request: LlmRequest) -> LlmReply:
            entered.set()
            release.wait(timeout=5)
            return LlmReply({}, request.model, Usage(output_tokens=100))

    request = LlmRequest(
        model=VERSION.eligibility_model, system="s", prompt="p", output_schema={},
        effort="high", subject="record",
    )  # fmt: skip
    one_call = most_it_could_cost(request)
    log = SpendLog(tmp_path / "llm-spend")
    llm = SpendCappedClient(SlowLlm(), log, one_call * 3 / 2, lambda: DECEMBER_3RD)
    first = threading.Thread(target=llm.complete_json, args=(request,))
    first.start()
    assert entered.wait(timeout=5)

    try:
        with pytest.raises(SpendingCapReached):
            llm.complete_json(request)
    finally:
        release.set()
        first.join()
    assert log.month_total("2026-12") < one_call  # the first call was billed as it cost
