"""Seam 1: the checks on a whole update (#18). A Conclusion Flip still publishes, marked
pending a human check, with an issue; new significant inconsistency holds the whole update
and raises one Escalation until the Maintainer decides.

The network is a small triangle (placebo, alfadrug, betadrug) fitted with common effects.
Before any update, alfadrug vs placebo is unclear (its interval spans no effect) and the
network is consistent (node-split and global p about 0.58). Every external boundary is an
in-memory fake: the search source, the source-text provider, the LLM client, the issue
tracker and the clock.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from meta_project import extraction, screening
from meta_project.evidence import EvidenceStore, ScreenedRecord
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.llm import LlmReply, LlmRequest
from meta_project.pipeline import build_site_data, daily_run
from meta_project.retrieval import Retriever, SourceText
from meta_project.search import PublicationNotice, Record, SearchWindow

REPO = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((REPO / "schema" / "snapshot.schema.json").read_text())
LMA = "test-lma"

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
  - id: betadrug
    name: Betadrug 20 mg
outcomes:
  - id: responder
    name: Treatment response
    kind: binary
    effect_measure: OR
    better: higher
eligibility_rule: Randomised trials of any systemic drug vs placebo with the condition.
analysed_age_group: adults
search:
  seed_last_search: 2026-10-01
  queries:
    pubmed: test condition AND randomized[tiab]
"""

SEED_STUDIES = {
    "seed-1": [("placebo", 20, 100), ("alfadrug", 24, 100)],
    "seed-2": [("placebo", 20, 100), ("betadrug", 40, 100)],
    "seed-3": [("alfadrug", 30, 100), ("betadrug", 40, 100)],
}

Arms = list[tuple[str, int, int]]

CLEARER_ALFADRUG: Arms = [("placebo", 20, 200), ("alfadrug", 45, 200)]
"""A placebo-controlled trial that makes alfadrug vs placebo clearly better than placebo."""
SIMILAR_BETADRUG: Arms = [("placebo", 20, 100), ("betadrug", 42, 100)]
"""A trial in line with the network that changes no conclusion."""
CONTRADICTING: Arms = [("alfadrug", 10, 300), ("betadrug", 200, 300)]
"""A head-to-head trial far from what the rest of the network says (p about 0.02)."""


@dataclass
class FakePubMed:
    records: list[Record] = field(default_factory=list)

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        return [r for r in self.records if window.start <= r.entry_date <= window.end]

    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        return []


class FakeAbstracts:
    def find(self, record: ScreenedRecord) -> SourceText | None:
        return SourceText("abstract", f"pubmed:{record.pmid}", f"Abstract of {record.title}")


@dataclass
class FakeLlm:
    """Screening passes and includes everything; extraction answers are scripted by record
    id and counted; the Update Note prose is left to the code (no scripted prose)."""

    extractions: dict[str, Mapping[str, Any]] = field(default_factory=dict)
    extracted: list[str] = field(default_factory=list)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if request.model == screening.SCREENING_VERSION.triage_model:
            return LlmReply({"decision": "pass", "reason": "Could be an RCT."}, request.model)
        scripted = self.extractions.get(request.subject)
        if scripted is not None and set(scripted) == set(request.output_schema["required"]):
            self.extracted.append(request.subject)
            return LlmReply(scripted, request.model)
        if request.model == extraction.EXTRACTION_VERSION.model and "decision" in set(
            request.output_schema["required"]
        ):
            return LlmReply(
                {"decision": "include", "exclusion_category": "none", "reason": "Eligible."},
                request.model,
            )
        return LlmReply({}, request.model)  # No usable prose: the code writes it.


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
        assert self.issues[number].closed_with is None, "closed twice"
        self.issues[number].closed_with = comment

    def reply(self, number: int, body: str) -> None:
        self.issues[number].comments.append(
            IssueComment(
                author="maintainer",
                author_association="OWNER",
                body=body,
                created_on=date(2026, 12, 4),
                url=f"https://example.test/issues/{number}#comment",
            )
        )

    def titled(self, words: str) -> list[FakeIssue]:
        return [i for i in self.issues.values() if words in i.title]


@dataclass
class World:
    root: Path
    pubmed: FakePubMed = field(default_factory=FakePubMed)
    llm: FakeLlm = field(default_factory=FakeLlm)
    tracker: FakeIssueTracker = field(default_factory=FakeIssueTracker)

    @property
    def store(self) -> EvidenceStore:
        return EvidenceStore(self.root / "evidence")

    def trial(self, pmid: str, label: str, arms: Arms, age_group: str = "adults") -> str:
        """A new search hit whose extraction gives these responder arms."""
        record = Record(
            source="pubmed",
            native_id=pmid,
            title=f"{label}: a randomised trial in the test condition",
            abstract=f"Abstract of {label}.",
            entry_date=date(2026, 11, 20),
            pmid=pmid,
        )
        self.pubmed.records.append(record)
        self.llm.extractions[record.id] = {
            "study_label": label,
            "age_group": age_group,
            "ages": None,
            "design": {"kind": "parallel", "mean_cluster_size": None, "icc": None},
            "outcomes": [
                {
                    "outcome": "responder",
                    "arms": [
                        {
                            "arm": t,
                            "treatment": t,
                            "new_treatment_name": "",
                            "events": e,
                            "total": n,
                        }
                        for t, e, n in arms
                    ],
                    "first_period_arms": None,
                    "estimate": None,
                }
            ],
            "outcome_mismatches": [],
            "reported_without_numbers": [],
            "unmapped_arms": [],
        }
        return record.id

    def run(self, today: date) -> str | None:
        return daily_run(
            self.store,
            LMA,
            today,
            sources={"pubmed": self.pubmed},
            llm=self.llm,
            tracker=self.tracker,
            notices=self.pubmed,
            retriever=Retriever([FakeAbstracts()]),
        ).version

    def included(self) -> list[str]:
        return sorted(s.label for s in self.store.load(LMA).studies if s.id not in SEED_STUDIES)

    def published_files(self) -> dict[str, bytes]:
        """What an update publishes: Included Studies, Update Notes and frozen versions."""
        folder = self.root / "evidence" / LMA
        return {
            str(p.relative_to(folder)): p.read_bytes()
            for sub in ("studies", "update-notes", "versions")
            for p in sorted((folder / sub).glob("*"))
        }


@pytest.fixture
def world(tmp_path: Path) -> World:
    folder = tmp_path / "evidence" / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    for study_id, arms in SEED_STUDIES.items():
        lines = [
            f"id: {study_id}",
            f"label: Seed trial {study_id[-1]}",
            "outcomes:",
            "  responder:",
        ]
        lines += [f"    - {{treatment: {t}, events: {e}, total: {n}}}" for t, e, n in arms]
        (folder / "studies" / f"{study_id}.yaml").write_text("\n".join(lines) + "\n")
    return World(tmp_path)


# --- Conclusion Flip -------------------------------------------------------------------


def test_a_conclusion_flip_publishes_marked_pending_a_human_check_with_an_issue(
    world: World,
) -> None:
    world.trial("1001", "ALFA-CLEAR", CLEARER_ALFADRUG)

    version = world.run(date(2026, 12, 3))

    assert version == "2026-12-03", "a Conclusion Flip still publishes"
    assert world.included() == ["ALFA-CLEAR"]
    [note] = world.store.load(LMA).update_notes
    assert note.pending_human_check
    flip_facts = [f for f in note.facts if "Conclusion Flip" in f]
    assert any("Alfadrug 10 mg vs Placebo" in f for f in flip_facts)

    [issue] = world.tracker.issues.values()
    assert "Conclusion Flip" in issue.title and "2026-12-03" in issue.title
    assert "Alfadrug 10 mg vs Placebo" in issue.body

    out = world.root / "site"
    build_site_data(world.root / "evidence", out)
    for path in (out / "snapshot.json", out / "versions" / LMA / "2026-12-03.json"):
        snapshot = json.loads(path.read_text())
        jsonschema.validate(snapshot, SCHEMA)
        [update] = snapshot["livingMetaAnalyses"][0]["updates"]
        assert update["pendingHumanCheck"] is True


def test_an_update_that_changes_no_conclusion_is_not_marked(world: World) -> None:
    world.trial("1002", "BETA-AGAIN", SIMILAR_BETADRUG)

    assert world.run(date(2026, 12, 3)) == "2026-12-03"

    [note] = world.store.load(LMA).update_notes
    assert not note.pending_human_check
    assert not any("Conclusion Flip" in f for f in note.facts)
    assert world.tracker.issues == {}


# --- Inconsistency gate ----------------------------------------------------------------


def test_new_inconsistency_holds_the_whole_update_with_one_escalation(world: World) -> None:
    flipping = world.trial("2001", "ALFA-CLEAR", CLEARER_ALFADRUG)
    contradicting = world.trial("2002", "HEAD-TO-HEAD", CONTRADICTING)
    before = world.published_files()

    assert world.run(date(2026, 12, 3)) is None, "nothing publishes"

    assert world.published_files() == before, "the evidence store is unchanged"
    state = world.store.load(LMA)
    assert state.is_held(flipping) and state.is_held(contradicting), "the whole update"
    [issue] = world.tracker.issues.values()
    assert "inconsistency" in issue.title.lower()
    for stated in ("ALFA-CLEAR", "HEAD-TO-HEAD", "Treatment response", "/include", "/exclude"):
        assert stated in issue.body

    extracted = len(world.llm.extracted)
    assert world.run(date(2026, 12, 4)) is None
    assert len(world.tracker.issues) == 1, "raised once"
    assert len(world.llm.extracted) == extracted, "a held record is not extracted again"
    assert world.published_files() == before


def test_a_trial_in_children_is_not_held_for_inconsistency_it_cannot_bring(
    world: World,
) -> None:
    contradicting = world.trial("6001", "HEAD-TO-HEAD", CONTRADICTING)
    peds = world.trial("6002", "PEDS-1", CLEARER_ALFADRUG, age_group="children")

    assert world.run(date(2026, 12, 3)) is None, "the update is held"

    state = world.store.load(LMA)
    assert state.is_held(contradicting)
    assert not state.is_held(peds), "no Outcome pools it, so it waits without an Escalation"
    [number] = world.tracker.issues
    assert "PEDS-1" not in world.tracker.issues[number].body
    world.tracker.reply(number, "/exclude")
    assert world.run(date(2026, 12, 5)) == "2026-12-05"
    assert world.included() == ["PEDS-1"]


def test_the_maintainers_include_publishes_the_held_update_without_holding_it_again(
    world: World,
) -> None:
    world.trial("3001", "HEAD-TO-HEAD", CONTRADICTING)
    world.run(date(2026, 12, 3))
    [number] = world.tracker.issues

    world.tracker.reply(number, "/include\nChecked: the trial is sound.")
    version = world.run(date(2026, 12, 5))

    assert version == "2026-12-05"
    assert world.included() == ["HEAD-TO-HEAD"]
    assert world.tracker.issues[number].closed_with is not None
    assert world.tracker.titled("inconsistency") == [world.tracker.issues[number]]


def test_the_maintainers_exclude_leaves_every_held_study_out(world: World) -> None:
    world.trial("5001", "ALFA-CLEAR", CLEARER_ALFADRUG)
    world.trial("5002", "HEAD-TO-HEAD", CONTRADICTING)
    world.run(date(2026, 12, 3))
    [number] = world.tracker.issues

    world.tracker.reply(number, "/exclude")
    assert world.run(date(2026, 12, 5)) is None

    assert world.included() == []
    assert world.tracker.issues[number].closed_with is not None
