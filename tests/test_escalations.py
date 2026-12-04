"""Seam 1: Escalations, from the trigger to the Maintainer's decision being applied (#17).

Every external boundary is an in-memory fake: the search source (which also answers
PubMed's retraction and expression-of-concern notices), the LLM client, the issue
tracker and the clock (`today` is passed in).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from meta_project import screening
from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.llm import LlmReply, LlmRequest
from meta_project.pipeline import analyse, daily_run
from meta_project.reporting import build_snapshot
from meta_project.retrieval import Retriever
from meta_project.search import NoticeKind, PublicationNotice, Record, SearchWindow

LMA = "test-lma"
VERSION = screening.PIPELINE_VERSION

DEFINITION = f"""\
id: {LMA}
title: Test Living Meta-analysis
condition: Test condition
framework: frequentist
model:
  effects: common
reference_treatment: placebo
treatments:
  - id: placebo
    name: Placebo
  - id: alfadrug
    name: Alfadrug 10 mg
outcomes:
  - id: responder
    name: Treatment response
    kind: binary
    effect_measure: OR
    better: higher
eligibility_rule: Randomised trials of any systemic drug vs placebo in adults with the condition.
search:
  seed_last_search: 2026-11-01
  queries:
    pubmed: test condition AND randomized[tiab]
"""


def _study(study_id: str, pmid: str, registry_id: str, events: int) -> str:
    return f"""\
id: {study_id}
label: {study_id} trial
pmid: "{pmid}"
registry_ids: [{registry_id}]
outcomes:
  responder:
    - {{treatment: placebo, events: 10, total: 100}}
    - {{treatment: alfadrug, events: {events}, total: 100}}
"""


def _store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    for study_id, pmid, events in (("ALPHA-1", "80000001", 20), ("ALPHA-2", "80000002", 25)):
        text = _study(study_id, pmid, f"NCT{pmid}", events)
        (folder / "studies" / f"{study_id}.yaml").write_text(text, encoding="utf-8")
    return EvidenceStore(tmp_path)


def _record(pmid: str, registry_ids: tuple[str, ...] = ()) -> Record:
    return Record(
        source="pubmed",
        native_id=pmid,
        title=f"Trial {pmid}",
        abstract=f"Abstract of trial {pmid}.",
        entry_date=date(2026, 11, 20),
        pmid=pmid,
        registry_ids=registry_ids,
    )


@dataclass
class FakePubMed:
    """Search hits by entry date, plus retraction and expression-of-concern notices."""

    records: list[Record] = field(default_factory=list)
    notices: list[PublicationNotice] = field(default_factory=list)
    asked_about: list[str] = field(default_factory=list)

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        return [r for r in self.records if window.start <= r.entry_date <= window.end]

    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        self.asked_about.extend(pmids)
        return [n for n in self.notices if n.pmid in pmids]


@dataclass
class FakeLlm:
    """Scripted eligibility answers keyed by record id. Unscripted records pass and include."""

    eligibility: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if request.model == VERSION.triage_model:
            return LlmReply({"decision": "pass", "reason": "Could be an RCT."}, request.model)
        default = {"decision": "include", "exclusion_category": "none", "reason": "Eligible."}
        return LlmReply(self.eligibility.get(request.subject, default), request.model)


@dataclass
class FakeIssue:
    title: str
    body: str
    comments: list[IssueComment] = field(default_factory=list)
    closed_with: str | None = None


@dataclass
class FakeIssueTracker:
    issues: dict[int, FakeIssue] = field(default_factory=dict)

    def open(self, issue: Issue) -> IssueRef:
        number = len(self.issues) + 1
        self.issues[number] = FakeIssue(issue.title, issue.body)
        return IssueRef(number, f"https://example.test/issues/{number}")

    def comments(self, number: int) -> list[IssueComment]:
        return list(self.issues[number].comments)

    def close(self, number: int, comment: str) -> None:
        self.issues[number].closed_with = comment

    def reply(
        self, number: int, body: str, author: str = "maintainer", role: str = "OWNER"
    ) -> None:
        """The test's stand-in for someone commenting on the issue."""
        self.issues[number].comments.append(
            IssueComment(
                author=author,
                author_association=role,
                body=body,
                created_on=date(2026, 12, 4),
                url=f"https://example.test/issues/{number}#comment-{len(self.issues)}",
            )
        )


@dataclass
class World:
    store: EvidenceStore
    pubmed: FakePubMed = field(default_factory=FakePubMed)
    llm: FakeLlm = field(default_factory=FakeLlm)
    tracker: FakeIssueTracker = field(default_factory=FakeIssueTracker)

    def run(self, today: date) -> None:
        daily_run(
            self.store,
            LMA,
            today=today,
            sources={"pubmed": self.pubmed},
            llm=self.llm,
            tracker=self.tracker,
            notices=self.pubmed,
            retriever=Retriever([]),
        )

    def pooled(self) -> int:
        [outcome] = analyse(self.store.load(LMA)).outcomes
        return len(outcome.network.studies)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(_store(tmp_path))


UNCERTAIN = {
    "decision": "uncertain",
    "exclusion_category": "none",
    "reason": "Mixed adult and adolescent population.",
}


def test_uncertain_eligibility_opens_one_issue_and_holds_the_record(world: World) -> None:
    world.pubmed.records.append(_record("90000001"))
    world.llm.eligibility = {"pubmed:90000001": UNCERTAIN}

    world.run(date(2026, 12, 1))
    world.run(date(2026, 12, 2))

    [issue] = world.tracker.issues.values()
    assert "Trial 90000001" in issue.title
    for stated in ("Uncertain eligibility", "Mixed adult and adolescent population.", "/include"):
        assert stated in issue.body
    state = world.store.load(LMA)
    assert state.decision_for("pubmed:90000001") == "uncertain"
    assert state.is_held("pubmed:90000001")


def test_a_record_sharing_a_registry_id_with_an_included_study_is_escalated(
    world: World,
) -> None:
    world.pubmed.records.append(_record("90000002", registry_ids=("NCT80000001",)))

    world.run(date(2026, 12, 1))
    world.run(date(2026, 12, 2))

    [issue] = world.tracker.issues.values()
    assert "NCT80000001" in issue.body and "ALPHA-1" in issue.body
    state = world.store.load(LMA)
    assert state.decision_for("pubmed:90000002") == "uncertain", "held, though the model included"


@pytest.mark.parametrize(
    ("kind", "stated"), [("retraction", "Retraction"), ("expression_of_concern", "Expression")]
)
def test_a_notice_on_an_included_study_removes_it_from_the_pooled_estimates(
    world: World, kind: NoticeKind, stated: str
) -> None:
    assert world.pooled() == 2
    world.pubmed.notices.append(
        PublicationNotice(pmid="80000002", kind=kind, notice="Lancet. 2026 (PMID 90000099)")
    )

    world.run(date(2026, 12, 1))
    world.run(date(2026, 12, 2))

    [issue] = world.tracker.issues.values()
    assert stated in issue.body and "ALPHA-2" in issue.body and "PMID 90000099" in issue.body
    assert world.pooled() == 1, "held out pending the Maintainer's decision"
    [outcome] = analyse(world.store.load(LMA)).outcomes
    assert [(u.study_id, u.reason) for u in outcome.unpooled] == [
        ("ALPHA-2", "held-for-maintainer")
    ]


@pytest.mark.parametrize(("decision", "pooled"), [("/exclude", 1), ("/include", 2)])
def test_the_maintainers_decision_on_a_retraction_is_applied_on_the_next_run(
    world: World, decision: str, pooled: int
) -> None:
    world.pubmed.notices.append(
        PublicationNotice(pmid="80000002", kind="retraction", notice="Retraction (PMID 9)")
    )
    world.run(date(2026, 12, 1))

    world.tracker.reply(1, f"{decision}\nChecked the notice.")
    world.run(date(2026, 12, 5))

    assert world.pooled() == pooled
    [outcome] = analyse(world.store.load(LMA)).outcomes
    unpooled = [(u.study_id, u.reason) for u in outcome.unpooled]
    assert unpooled == ([("ALPHA-2", "excluded-by-maintainer")] if pooled == 1 else [])
    assert world.tracker.issues[1].closed_with is not None
    world.run(date(2026, 12, 6))
    assert len(world.tracker.issues) == 1, "a resolved notice is never escalated again"


def test_a_recorded_resolution_is_applied_and_only_the_maintainer_can_resolve(
    world: World,
) -> None:
    world.pubmed.records.append(_record("90000001"))
    world.llm.eligibility = {"pubmed:90000001": UNCERTAIN}
    world.run(date(2026, 12, 1))

    world.tracker.reply(1, "/exclude", author="drive-by", role="NONE")
    world.run(date(2026, 12, 3))
    assert world.store.load(LMA).decision_for("pubmed:90000001") == "uncertain"
    assert world.tracker.issues[1].closed_with is None

    world.tracker.reply(1, "Adults are 90% of the sample.\n/include")
    world.run(date(2026, 12, 5))

    state = world.store.load(LMA)
    assert state.decision_for("pubmed:90000001") == "include"
    [escalation] = state.escalations
    assert escalation.resolution is not None
    assert (escalation.resolution.decision, escalation.resolution.decided_by) == (
        "include",
        "maintainer",
    )
    closing = world.tracker.issues[1].closed_with
    assert closing is not None and "include" in closing


def test_the_prisma_flow_counts_held_records_then_the_maintainers_decision(
    world: World,
) -> None:
    world.pubmed.records.append(_record("90000001"))
    world.llm.eligibility = {"pubmed:90000001": UNCERTAIN}
    world.run(date(2026, 12, 1))

    def prisma() -> dict[str, Any]:
        [shown] = build_snapshot((analyse(world.store.load(LMA)),))["livingMetaAnalyses"]
        return dict(shown["screening"]["prisma"])

    held = prisma()
    assert (held["awaitingHumanDecision"], held["excludedAtEligibility"]) == (1, 0)

    world.tracker.reply(1, "/exclude")
    world.run(date(2026, 12, 5))

    decided = prisma()
    assert (decided["awaitingHumanDecision"], decided["excludedAtEligibility"]) == (0, 1)
    assert [r["category"] for r in decided["exclusionReasons"]] == ["excluded_by_maintainer"]


def test_escalations_raised_before_a_search_failure_still_get_their_issue(world: World) -> None:
    world.pubmed.records.append(_record("90000001"))
    world.pubmed.records.append(_record("90000003"))
    world.llm.eligibility = {"pubmed:90000001": UNCERTAIN}

    @dataclass
    class FailsOnSecondRecord(FakeLlm):
        def complete_json(self, request: LlmRequest) -> LlmReply:
            if request.subject == "pubmed:90000003":
                raise RuntimeError("the API is down")
            return super().complete_json(request)

    world.llm = FailsOnSecondRecord(world.llm.eligibility)
    with pytest.raises(RuntimeError):
        world.run(date(2026, 12, 1))

    assert len(world.tracker.issues) == 1
    assert world.store.load(LMA).is_held("pubmed:90000001")


def test_an_issue_that_failed_to_close_is_closed_by_the_next_run(world: World) -> None:
    world.pubmed.notices.append(
        PublicationNotice(pmid="80000002", kind="retraction", notice="Retraction (PMID 9)")
    )
    world.run(date(2026, 12, 1))
    world.tracker.reply(1, "/exclude")

    @dataclass
    class CloseFailsOnce(FakeIssueTracker):
        failed: bool = False

        def close(self, number: int, comment: str) -> None:
            if not self.failed:
                self.failed = True
                raise RuntimeError("GitHub is down")
            super().close(number, comment)

    world.tracker = CloseFailsOnce(world.tracker.issues)
    with pytest.raises(RuntimeError):
        world.run(date(2026, 12, 5))
    world.run(date(2026, 12, 6))

    assert world.tracker.issues[1].closed_with is not None
    assert world.pooled() == 1


def test_the_journal_article_of_an_included_registry_result_is_not_escalated(
    world: World, tmp_path: Path
) -> None:
    registry_result = _study("ALPHA-3", "", "NCT80000009", 30).replace('pmid: ""\n', "")
    (tmp_path / LMA / "studies" / "ALPHA-3.yaml").write_text(
        registry_result + "report: registry_result\n", encoding="utf-8"
    )
    world.pubmed.records.append(_record("90000004", registry_ids=("NCT80000009",)))

    world.run(date(2026, 12, 1))

    assert world.tracker.issues == {}, "it replaces the Registry Result (ADR-0007)"
