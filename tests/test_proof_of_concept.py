"""Seam 1: a pilot as a Proof of Concept before its PROSPERO registration (#23).

The Maintainer registers on PROSPERO only once the pilot has found and added trials
newer than its Seed and they have checked the results. Until then nothing from it is on
the site; instead each new trial the pipeline includes is reported on one issue, with
the version's Update Note, and the issue says when the search has caught up to today.
Every version written meanwhile says it was a Proof of Concept. Fakes as in
test_daily_update.
"""

import json
import shutil
from datetime import date
from pathlib import Path

from test_daily_update import (
    DEFINITION,
    EXTRACTOR,
    LMA,
    FakeLlm,
    FakePubMed,
    _extracted,
    _record,
    _retriever,
    _store,
)

from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.pipeline import build_site_data, daily_run
from meta_project.search import Record

REPO = Path(__file__).resolve().parent.parent
PROOF_OF_CONCEPT = "proof_of_concept: {by: Maintainer, date: 2026-12-01}\n"
NEW_TRIALS = f"Proof of Concept: {LMA} included new trials"
CAUGHT_UP = f"Proof of Concept: {LMA} has searched up to today"


class RecordedIssues:
    def __init__(self) -> None:
        self.opened: list[Issue] = []

    def open(self, issue: Issue) -> IssueRef:
        self.opened.append(issue)
        return IssueRef(len(self.opened), f"https://example.test/issues/{len(self.opened)}")

    def comments(self, number: int) -> list[IssueComment]:
        return []

    def close(self, number: int, comment: str) -> None:
        raise AssertionError("no issue to close")

    def titled(self, title: str) -> list[Issue]:
        return [issue for issue in self.opened if issue.title == title]


def _pilot(tmp_path: Path, registration: str) -> EvidenceStore:
    store = _store(tmp_path)
    definition = tmp_path / "evidence" / LMA / "living-meta-analysis.yaml"
    definition.write_text(DEFINITION + registration, encoding="utf-8")
    return store


def _include(
    store: EvidenceStore, today: date, record: Record, label: str, issues: RecordedIssues
) -> str | None:
    llm = FakeLlm()
    llm.script[(EXTRACTOR, record.id)] = _extracted(
        label, [("placebo", 20, 150), ("alfadrug", 45, 150)]
    )
    pubmed = FakePubMed([record])
    return daily_run(
        store,
        LMA,
        today,
        sources={"pubmed": pubmed},
        llm=llm,
        tracker=issues,
        notices=pubmed,
        retriever=_retriever(),
    ).version


def test_each_new_trial_of_a_proof_of_concept_is_reported_with_its_update_note(
    tmp_path: Path,
) -> None:
    """One title, so the issue tracker keeps them on one issue (comments after the first)."""
    store = _pilot(tmp_path, PROOF_OF_CONCEPT)
    issues = RecordedIssues()

    first = _include(store, date(2026, 12, 3), _record("501", date(2026, 11, 20)), "ALFA-3", issues)
    second = _include(store, date(2026, 12, 4), _record("502", date(2026, 12, 2)), "ALFA-4", issues)

    assert (first, second) == ("2026-12-03", "2026-12-04")
    reports = issues.titled(NEW_TRIALS)
    assert len(reports) == 2
    assert "ALFA-3" in reports[0].body and "ALFA-4" not in reports[0].body
    assert "ALFA-4" in reports[1].body
    note = store.load(LMA).update_notes[0]
    assert note.version == "2026-12-03"
    assert all(fact in reports[0].body for fact in note.facts), "what changed, for checking"
    assert f"evidence/{LMA}/studies/" in reports[0].body, "where the extracted numbers are"
    assert "prospero:" in reports[0].body, "it says how to approve: register, then record it"


def test_a_proof_of_concept_says_when_its_search_has_caught_up_to_today(
    tmp_path: Path,
) -> None:
    """The catch-up from the Seed's last search takes several runs (ADR-0005); reaching
    today is when the Maintainer rechecks everything before registering."""
    store = _pilot(tmp_path, PROOF_OF_CONCEPT)
    issues = RecordedIssues()

    _include(store, date(2026, 12, 3), _record("501", date(2026, 12, 2)), "ALFA-3", issues)

    _include(store, date(2026, 12, 4), _record("502", date(2026, 12, 4)), "ALFA-4", issues)

    [caught_up] = issues.titled(CAUGHT_UP)
    assert "2026-10-01" in caught_up.body and "2026-12-03" in caught_up.body
    assert "1 record" in caught_up.body, "the next day's run, already current, says nothing"


def test_a_registered_pilot_raises_no_proof_of_concept_issue(tmp_path: Path) -> None:
    store = _pilot(tmp_path, "prospero: CRD420261321518\n")
    issues = RecordedIssues()

    _include(store, date(2026, 12, 3), _record("501", date(2026, 11, 20)), "ALFA-3", issues)

    assert issues.titled(NEW_TRIALS) == issues.titled(CAUGHT_UP) == []


def test_a_proof_of_concept_stays_off_the_site_until_registered_then_its_versions_say_so(
    tmp_path: Path,
) -> None:
    """The Maintainer's choice (2026-12-06): nothing from the proof of concept is on the
    site before PROSPERO registration. Afterwards its versions are published, marked."""
    store = _pilot(tmp_path, PROOF_OF_CONCEPT)
    _include(
        store, date(2026, 12, 3), _record("501", date(2026, 11, 20)), "ALFA-3", RecordedIssues()
    )
    evidence, out = tmp_path / "evidence", tmp_path / "site"
    shutil.copytree(REPO / "evidence" / "skeleton-demo", evidence / "skeleton-demo")

    build_site_data(evidence, out)

    published = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    assert published == [], "neither the proof of concept nor the made-up Skeleton"
    assert not (out / "versions" / LMA).exists()

    definition = evidence / LMA / "living-meta-analysis.yaml"
    definition.write_text(definition.read_text() + "prospero: CRD420261321518\n")
    build_site_data(evidence, out)

    [current] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    assert current["prospero"] == "CRD420261321518"
    assert "proofOfConcept" not in current
    frozen = json.loads((out / "versions" / LMA / "2026-12-03.json").read_text())
    [frozen_page] = frozen["livingMetaAnalyses"]
    assert frozen_page["proofOfConcept"] == {"since": "2026-12-01"}
