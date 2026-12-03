"""Seam 1: one day's search and screening of one Living Meta-analysis.

Every external boundary is an in-memory fake: the search source, the LLM client
(scripted answers keyed by record) and the clock (`today` is passed in).
"""

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from meta_project import screening
from meta_project.evidence import EvidenceStore
from meta_project.llm import LlmReply, LlmRequest
from meta_project.pipeline import daily_search
from meta_project.search import PublicationNotice, Record, SearchWindow

LMA = "test-lma"
SEED_LAST_SEARCH = date(2025, 11, 30)
VERSION = screening.PIPELINE_VERSION

DEFINITION = f"""\
id: {LMA}
title: Test Living Meta-analysis
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - id: placebo
    name: Placebo
outcomes:
  - id: responder
    name: Treatment response
    kind: binary
    effect_measure: OR
    better: higher
eligibility_rule: Randomised trials of any systemic drug vs placebo in adults with the condition.
search:
  seed_last_search: {SEED_LAST_SEARCH.isoformat()}
  queries:
    pubmed: test condition AND randomized[tiab]
"""


def _store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / LMA
    folder.mkdir()
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    return EvidenceStore(tmp_path)


def _record(pmid: str, entry_date: date) -> Record:
    return Record(
        source="pubmed",
        native_id=pmid,
        title=f"Trial {pmid}",
        abstract=f"Abstract of trial {pmid}.",
        entry_date=entry_date,
        pmid=pmid,
        doi=f"10.1000/{pmid}",
        registry_ids=(f"NCT{pmid.zfill(8)}",),
    )


@dataclass
class FakePubMed:
    """Returns the records whose entry date falls in the window, as PubMed would."""

    records: list[Record]
    windows: list[SearchWindow] = field(default_factory=list)

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        self.windows.append(window)
        return [r for r in self.records if window.start <= r.entry_date <= window.end]

    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        return []


@dataclass
class FakeLlm:
    """Scripted answers keyed by (model, record id). Unscripted calls pass triage and include."""

    script: Mapping[tuple[str, str], Mapping[str, Any]] = field(default_factory=dict)
    calls: list[tuple[str, str]] = field(default_factory=list)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        key = (request.model, request.subject)
        self.calls.append(key)
        default: Mapping[str, Any] = (
            {"decision": "pass", "reason": "Could be an eligible RCT."}
            if request.model == VERSION.triage_model
            else {"decision": "include", "exclusion_category": "none", "reason": "Eligible."}
        )
        return LlmReply(data=self.script.get(key, default), model=request.model)


def _tree_digest(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_overlapping_windows_on_consecutive_days_never_screen_a_record_twice(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    pubmed = FakePubMed([_record("1", date(2026, 11, 20))])
    llm = FakeLlm()

    daily_search(store, LMA, today=date(2026, 12, 1), sources={"pubmed": pubmed}, llm=llm)
    first_day = list(pubmed.windows)
    pubmed.records.append(_record("2", date(2026, 12, 2)))
    daily_search(store, LMA, today=date(2026, 12, 2), sources={"pubmed": pubmed}, llm=llm)
    second_day = pubmed.windows[len(first_day) :]

    assert first_day[0].start == SEED_LAST_SEARCH, "the first search starts at the Seed's"
    assert second_day[0].start <= date(2026, 11, 20), "the second day's search overlaps the first"
    ledger = store.load(LMA).screening_ledger
    assert [entry.record.id for entry in ledger] == ["pubmed:1", "pubmed:2"]
    triaged = [subject for model, subject in llm.calls if model == VERSION.triage_model]
    assert sorted(triaged) == ["pubmed:1", "pubmed:2"]


def test_a_zero_hit_day_leaves_the_repository_unchanged(tmp_path: Path) -> None:
    store = _store(tmp_path)
    pubmed = FakePubMed([_record("1", date(2026, 11, 20))])
    llm = FakeLlm()
    daily_search(store, LMA, today=date(2026, 12, 1), sources={"pubmed": pubmed}, llm=llm)
    before = _tree_digest(tmp_path)
    calls_before = len(llm.calls)

    # The next day's window still finds record 1, but it is already in the ledger.
    screened = daily_search(
        store, LMA, today=date(2026, 12, 2), sources={"pubmed": pubmed}, llm=llm
    )

    assert screened == 0
    assert _tree_digest(tmp_path) == before
    assert len(llm.calls) == calls_before


def test_each_ledger_entry_carries_the_pipeline_version(tmp_path: Path) -> None:
    store = _store(tmp_path)
    triage, eligibility = VERSION.triage_model, VERSION.eligibility_model
    pubmed = FakePubMed([_record(pmid, date(2026, 11, 25)) for pmid in ("10", "11", "12", "13")])
    llm = FakeLlm(
        {
            (triage, "pubmed:10"): {"decision": "exclude", "reason": "A mouse study."},
            (eligibility, "pubmed:12"): {
                "decision": "exclude",
                "exclusion_category": "wrong_comparator",
                "reason": "Active comparator only.",
            },
            (eligibility, "pubmed:13"): {
                "decision": "uncertain",
                "exclusion_category": "none",
                "reason": "Mixed adult and adolescent population.",
            },
        }
    )

    daily_search(store, LMA, today=date(2026, 12, 3), sources={"pubmed": pubmed}, llm=llm)

    ledger = {entry.record.id: entry for entry in store.load(LMA).screening_ledger}
    assert {e.pipeline_version for e in ledger.values()} == {VERSION.label}
    assert {e.screened_on for e in ledger.values()} == {date(2026, 12, 3)}
    assert all(e.triage.model == triage for e in ledger.values())

    excluded_at_triage = ledger["pubmed:10"]
    assert excluded_at_triage.final_decision == "exclude"
    assert excluded_at_triage.eligibility is None
    assert excluded_at_triage.triage.reason == "A mouse study."

    assert ledger["pubmed:11"].final_decision == "include"
    excluded = ledger["pubmed:12"].eligibility
    assert excluded is not None
    assert (excluded.decision, excluded.exclusion_category, excluded.model) == (
        "exclude",
        "wrong_comparator",
        eligibility,
    )
    assert ledger["pubmed:13"].final_decision == "uncertain"


def test_a_long_first_window_is_searched_oldest_first_and_resumes_after_a_failure(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    december, january, february = (
        _record("21", date(2025, 12, 15)),
        _record("22", date(2026, 1, 15)),
        _record("23", date(2026, 2, 15)),
    )
    pubmed = FakePubMed([december, january, february])

    class ApiDown(RuntimeError):
        pass

    @dataclass
    class FailsOnFebruary(FakeLlm):
        def complete_json(self, request: LlmRequest) -> LlmReply:
            if request.subject == february.id:
                raise ApiDown("the API is down")
            return super().complete_json(request)

    with pytest.raises(ApiDown):
        daily_search(
            store, LMA, today=date(2026, 3, 1), sources={"pubmed": pubmed}, llm=FailsOnFebruary()
        )
    kept = [entry.record.id for entry in store.load(LMA).screening_ledger]
    assert kept == [december.id, january.id], "finished windows are kept"

    daily_search(store, LMA, today=date(2026, 3, 2), sources={"pubmed": pubmed}, llm=FakeLlm())

    ledger = store.load(LMA).screening_ledger
    assert [entry.record.id for entry in ledger] == [december.id, january.id, february.id]
    assert all(window.end - window.start <= timedelta(days=30) for window in pubmed.windows)
