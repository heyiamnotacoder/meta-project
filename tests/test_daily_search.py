"""Seam 1: one day's search and screening of one Living Meta-analysis.

Every external boundary is an in-memory fake: the search sources, the LLM client
(scripted answers keyed by record) and the clock (`today` is passed in).
"""

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from meta_project import evidence, screening, search
from meta_project.evidence import EvidenceStore
from meta_project.llm import LlmReply, LlmRequest
from meta_project.pipeline import daily_search
from meta_project.search import PublicationNotice, Record, SearchWindow

LMA = "test-lma"
SEED_LAST_SEARCH = date(2025, 11, 30)
VERSION = screening.SCREENING_VERSION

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
prospero: CRD420260000001
search:
  seed_last_search: {SEED_LAST_SEARCH.isoformat()}
  queries:
"""


def _store(tmp_path: Path, sources: tuple[str, ...] = ("pubmed",)) -> EvidenceStore:
    folder = tmp_path / LMA
    folder.mkdir()
    queries = "".join(f"    {source}: test condition AND randomized\n" for source in sources)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION + queries, encoding="utf-8")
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
class FakeSource:
    """Returns the records whose entry date falls in the window, as each real source does
    with its own date (entry, first index or last update)."""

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
    pubmed = FakeSource([_record("1", date(2026, 11, 20))])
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
    pubmed = FakeSource([_record("1", date(2026, 11, 20))])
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
    pubmed = FakeSource([_record(pmid, date(2026, 11, 25)) for pmid in ("10", "11", "12", "13")])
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
    assert all(e.triage is not None and e.triage.model == triage for e in ledger.values())

    excluded_at_triage = ledger["pubmed:10"]
    assert excluded_at_triage.final_decision == "exclude"
    assert excluded_at_triage.eligibility is None
    assert excluded_at_triage.triage is not None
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
    pubmed = FakeSource([december, january, february])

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


# --- Three sources (#13, ADR-0007) -------------------------------------------------------

ALL_SOURCES = ("pubmed", "europepmc", "clinicaltrials.gov")


def _europepmc(
    native_id: str, entry_date: date, pmid: str | None = None, doi: str | None = None
) -> Record:
    return Record(
        source="europepmc",
        native_id=native_id,
        title="The same article, indexed by Europe PMC",
        abstract="Abstract.",
        entry_date=entry_date,
        pmid=pmid,
        doi=doi,
    )


def _registry_result(nct: str, last_update: date) -> Record:
    return Record(
        source="clinicaltrials.gov",
        native_id=nct,
        title=f"A randomised trial registered as {nct}",
        abstract="Brief summary. Results posted on ClinicalTrials.gov.",
        entry_date=last_update,
        registry_ids=(nct,),
        kind="registry_result",
    )


def test_one_trial_found_in_all_three_sources_is_screened_once(tmp_path: Path) -> None:
    store = _store(tmp_path, ALL_SOURCES)
    article = _record("31", date(2026, 11, 20))
    pubmed = FakeSource([article])
    # Europe PMC indexes the same article (same PMID) and ClinicalTrials.gov holds its
    # registry entry with posted results (same NCT ID).
    europepmc = FakeSource([_europepmc("MED/31", date(2026, 11, 21), pmid="31")])
    registry = FakeSource([_registry_result(article.registry_ids[0], date(2026, 11, 22))])
    sources = {"pubmed": pubmed, "europepmc": europepmc, "clinicaltrials.gov": registry}
    llm = FakeLlm()

    daily_search(store, LMA, today=date(2026, 12, 1), sources=sources, llm=llm)
    # Later, each source dates the trial again: Europe PMC indexes another copy of the
    # article that carries only its DOI, and the registry entry is updated. Neither is new.
    europepmc.records.append(
        _europepmc("AGR/31", date(2026, 12, 2), doi="https://doi.org/10.1000/31")
    )
    registry.records.append(_registry_result(article.registry_ids[0], date(2026, 12, 2)))
    daily_search(store, LMA, today=date(2026, 12, 2), sources=sources, llm=llm)

    assert [entry.record.id for entry in store.load(LMA).screening_ledger] == ["pubmed:31"]
    assert [subject for model, subject in llm.calls if model == VERSION.triage_model] == [
        "pubmed:31"
    ]


def test_a_preprint_is_rejected_with_that_reason_in_the_ledger(tmp_path: Path) -> None:
    store = _store(tmp_path, ("europepmc",))
    preprint = Record(
        source="europepmc",
        native_id="PPR/PPR900001",
        title="Alfadrug vs placebo: a randomised trial (preprint)",
        abstract="Not yet peer reviewed.",
        entry_date=date(2026, 11, 25),
        doi="10.21203/rs.3.rs-900001/v1",
        kind="preprint",
    )
    llm = FakeLlm()

    daily_search(
        store, LMA, today=date(2026, 12, 1), sources={"europepmc": FakeSource([preprint])}, llm=llm
    )

    [entry] = store.load(LMA).screening_ledger
    assert entry.record.kind == "preprint"
    assert entry.final_decision == "exclude"
    assert entry.rule_exclusion is not None
    assert entry.rule_exclusion.rule == "preprint"
    assert "preprint" in entry.rule_exclusion.reason.lower()
    assert (entry.triage, entry.eligibility) == (None, None)
    assert llm.calls == [], "no model is asked about a preprint"


def test_the_journal_article_of_a_screened_registry_result_is_screened_too(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path, ("pubmed", "clinicaltrials.gov"))
    registry_result = _registry_result("NCT00000041", date(2026, 11, 20))
    pubmed = FakeSource([])
    sources = {"pubmed": pubmed, "clinicaltrials.gov": FakeSource([registry_result])}
    daily_search(store, LMA, today=date(2026, 12, 1), sources=sources, llm=FakeLlm())

    # Its journal article appears later. It must be screened so it can replace the
    # Registry Result in the evidence; a shared registry ID doesn't make it a duplicate.
    pubmed.records.append(_record("41", date(2026, 12, 5)))
    daily_search(store, LMA, today=date(2026, 12, 6), sources=sources, llm=FakeLlm())

    ledger = store.load(LMA).screening_ledger
    assert [(e.record.id, e.record.kind) for e in ledger] == [
        ("clinicaltrials.gov:NCT00000041", "registry_result"),
        ("pubmed:41", "journal_article"),
    ]


def test_an_excluded_article_that_names_a_trial_does_not_hide_its_registry_result(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path, ("pubmed", "clinicaltrials.gov"))
    # A commentary that cites the trial's NCT ID is excluded at triage.
    commentary = _record("51", date(2026, 11, 20))
    llm = FakeLlm(
        {(VERSION.triage_model, commentary.id): {"decision": "exclude", "reason": "A commentary."}}
    )
    registry = FakeSource([])
    sources = {"pubmed": FakeSource([commentary]), "clinicaltrials.gov": registry}
    daily_search(store, LMA, today=date(2026, 12, 1), sources=sources, llm=llm)

    registry.records.append(_registry_result(commentary.registry_ids[0], date(2026, 12, 3)))
    daily_search(store, LMA, today=date(2026, 12, 4), sources=sources, llm=llm)

    ledger = store.load(LMA).screening_ledger
    assert [e.record.id for e in ledger] == ["pubmed:51", "clinicaltrials.gov:NCT00000051"]


def test_search_and_evidence_agree_on_the_kinds_of_record() -> None:
    assert search.RECORD_KINDS == evidence.RECORD_KINDS
