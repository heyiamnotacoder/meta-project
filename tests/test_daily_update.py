"""Seam 1: one daily update of one Living Meta-analysis that includes a new study.

An eligible record is retrieved, extracted, written as an Included Study, every affected
Outcome is re-fitted, and the update gets an Update Note and a frozen, dated version.
Every external boundary is an in-memory fake: the search source, the source-text
providers, the LLM client (scripted answers keyed by model and subject) and the clock.
"""

import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema

from meta_project import extraction, reporting, screening
from meta_project.evidence import EvidenceStore, ScreenedRecord
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.llm import LlmReply, LlmRequest
from meta_project.pipeline import build_site_data, daily_run
from meta_project.retrieval import RetrievalError, Retriever, SourceText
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
  - id: sae
    name: Serious adverse events
    kind: binary
    effect_measure: OR
    better: lower
eligibility_rule: Randomised trials of any systemic drug vs placebo in adults with the condition.
search:
  seed_last_search: 2026-10-01
  queries:
    pubmed: test condition AND randomized[tiab]
"""

SEED_STUDIES = {
    "seed-1": [("placebo", 10, 100, 4, 100), ("alfadrug", 20, 100, 5, 100)],
    "seed-2": [("placebo", 12, 120, 6, 120), ("betadrug", 30, 120, 7, 120)],
    "seed-3": [("alfadrug", 25, 110, 5, 110), ("betadrug", 28, 110, 6, 110)],
}


def _store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / "evidence" / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    for study_id, arms in SEED_STUDIES.items():
        lines = [f"id: {study_id}", f"label: Seed trial {study_id[-1]}", "outcomes:"]
        for outcome, (events, total) in (("responder", (1, 2)), ("sae", (3, 4))):
            lines.append(f"  {outcome}:")
            lines += [
                f"    - {{treatment: {arm[0]}, events: {arm[events]}, total: {arm[total]}}}"
                for arm in arms
            ]
        (folder / "studies" / f"{study_id}.yaml").write_text("\n".join(lines) + "\n")
    return EvidenceStore(tmp_path / "evidence")


def _record(pmid: str, entry_date: date, nct: str | None = None) -> Record:
    return Record(
        source="pubmed",
        native_id=pmid,
        title=f"Alfadrug in the test condition: trial {pmid}",
        abstract=f"Abstract of trial {pmid}.",
        entry_date=entry_date,
        pmid=pmid,
        doi=f"10.1000/{pmid}",
        registry_ids=() if nct is None else (nct,),
    )


@dataclass
class FakePubMed:
    records: list[Record]

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        return [r for r in self.records if window.start <= r.entry_date <= window.end]

    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        return []


class NoIssues:
    """No Escalation is expected here; one would fail the test."""

    def open(self, issue: Issue) -> IssueRef:
        raise AssertionError(f"unexpected issue: {issue.title}")

    def comments(self, number: int) -> list[IssueComment]:
        return []

    def close(self, number: int, comment: str) -> None:
        raise AssertionError("no issue to close")


@dataclass
class FakeRegistryResults:
    """Posted results keyed by registry id; trials without posted results are absent."""

    posted: Mapping[str, str]

    def find(self, record: ScreenedRecord) -> SourceText | None:
        for nct in record.registry_ids:
            if nct in self.posted:
                return SourceText("registry_results", nct, self.posted[nct])
        return None


@dataclass
class FakeAbstracts:
    def find(self, record: ScreenedRecord) -> SourceText | None:
        if record.pmid is None:
            return None
        return SourceText("abstract", f"pubmed:{record.pmid}", f"Abstract of trial {record.pmid}")


def _retriever(posted: Mapping[str, str] | None = None) -> Retriever:
    return Retriever([FakeRegistryResults(posted or {}), FakeAbstracts()])


OPEN_LABEL = "Open label, and the analysis excluded participants who switched arms."
ROB2_ANSWER = {
    "overall": "some-concerns",
    "overall_support": "Some concerns from deviations only.",
    "domains": {
        "randomisation": {"level": "low", "support": "Central computer randomisation."},
        "deviations_from_intended_interventions": {"level": "some-concerns", "support": OPEN_LABEL},
        "missing_outcome_data": {"level": "low", "support": "98% of participants analysed."},
        "measurement_of_the_outcome": {"level": "low", "support": "Blinded outcome assessors."},
        "selection_of_the_reported_result": {"level": "low", "support": "As registered."},
    },
}


def _extracted(label: str, responder: list[tuple[str, int, int]]) -> dict[str, Any]:
    return {
        "study_label": label,
        "outcomes": [
            {
                "outcome": "responder",
                "arms": [
                    {"arm": t, "treatment": t, "events": e, "total": n} for t, e, n in responder
                ],
                "rob2": ROB2_ANSWER,
            }
        ],
        "unmapped_arms": [],
    }


@dataclass
class FakeLlm:
    """Scripted answers keyed by (model, subject). Extraction and eligibility use the same
    model on the same record, so a scripted answer is given only to the request whose
    output schema it fits. Screening passes and includes by default."""

    script: dict[tuple[str, str], Mapping[str, Any]] = field(default_factory=dict)
    calls: list[tuple[str, str]] = field(default_factory=list)
    prompts: dict[tuple[str, str], str] = field(default_factory=dict)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        key = (request.model, request.subject)
        self.calls.append(key)
        self.prompts[key] = request.prompt
        scripted = self.script.get(key)
        if scripted is not None and set(scripted) == set(request.output_schema["required"]):
            return LlmReply(data=scripted, model=request.model)
        if request.model == screening.PIPELINE_VERSION.triage_model:
            return LlmReply({"decision": "pass", "reason": "Could be an RCT."}, request.model)
        return LlmReply(
            {"decision": "include", "exclusion_category": "none", "reason": "Eligible."},
            request.model,
        )


EXTRACTOR = extraction.PIPELINE_VERSION.model
NOTE_WRITER = reporting.UPDATE_NOTE_VERSION.model


def _update(
    store: EvidenceStore, today: date, records: list[Record], llm: FakeLlm, retriever: Retriever
) -> str | None:
    pubmed = FakePubMed(records)
    return daily_run(
        store,
        LMA,
        today,
        sources={"pubmed": pubmed},
        llm=llm,
        tracker=NoIssues(),
        notices=pubmed,
        retriever=retriever,
    ).version


def test_an_eligible_record_is_included_refitted_and_published_as_a_dated_version(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    record = _record("501", date(2026, 11, 20), nct="NCT00000501")
    llm = FakeLlm()
    llm.script[(EXTRACTOR, record.id)] = _extracted(
        "ALFA-3", [("placebo", 20, 150), ("alfadrug", 45, 150)]
    )
    llm.script[(NOTE_WRITER, f"{LMA}:2026-12-03")] = {
        "prose": "ALFA-3 entered Treatment response, moving Alfadrug 10 mg further from Placebo."
    }

    version = _update(
        store,
        date(2026, 12, 3),
        [record],
        llm,
        _retriever(posted={"NCT00000501": "Posted results of NCT00000501"}),
    )

    assert version == "2026-12-03"
    state = store.load(LMA)

    # The evidence store: a new Included Study, entering only the Outcome it reports.
    [study] = [s for s in state.studies if s.id not in SEED_STUDIES]
    assert study.label == "ALFA-3"
    assert set(study.outcomes) == {"responder"}
    assert [(a.treatment, a.events, a.total) for a in study.outcomes["responder"]] == [
        ("placebo", 20, 150),
        ("alfadrug", 45, 150),
    ]
    assert (study.pmid, study.doi, study.registry_ids) == ("501", "10.1000/501", ("NCT00000501",))
    provenance = study.extraction
    assert provenance is not None
    assert provenance.record == record.id
    assert (provenance.source_kind, provenance.source_ref) == ("registry_results", "NCT00000501")
    assert provenance.pipeline_version == extraction.PIPELINE_VERSION.label
    assert provenance.extracted_on == date(2026, 12, 3)
    assert "Posted results of NCT00000501" in llm.prompts[(EXTRACTOR, record.id)]
    assert state.awaiting_inclusion == ()

    # Its RoB 2 judgement, from the same extraction call, for the Outcome it entered.
    judgement = study.rob2["responder"]
    assert (judgement.overall, judgement.overall_derived) == ("some-concerns", False)
    assert judgement.domains["deviations_from_intended_interventions"] == "some-concerns"
    assert judgement.support["deviations_from_intended_interventions"] == OPEN_LABEL
    assert set(study.rob2) == {"responder"}

    # The Update Note: facts from code, prose from the model, both naming this version.
    [note] = state.update_notes
    assert (note.version, note.date) == ("2026-12-03", date(2026, 12, 3))
    assert note.prose_by == NOTE_WRITER
    assert note.pipeline_version == reporting.UPDATE_NOTE_VERSION.label
    facts = "\n".join(note.facts)
    assert "ALFA-3" in facts and "Treatment response" in facts
    assert "Serious adverse events" not in facts, "the study did not enter that Outcome"
    assert "Alfadrug 10 mg" in facts, "the estimate change of a Treatment in the new study"

    # The frozen version: a schema-valid snapshot of the re-fitted analysis.
    out = tmp_path / "site"
    build_site_data(tmp_path / "evidence", out)
    frozen = json.loads((out / "versions" / LMA / "2026-12-03.json").read_text())
    jsonschema.validate(frozen, SCHEMA)
    [analysis] = frozen["livingMetaAnalyses"]
    assert analysis["version"] == {"id": "2026-12-03", "date": "2026-12-03"}
    outcomes = {o["id"]: o for o in analysis["outcomes"]}
    assert outcomes["responder"]["studyCount"] == 4
    assert outcomes["sae"]["studyCount"] == 3
    # The site names the Pipeline Version that judged the new study's risk of bias.
    rob = {r["study"]["id"]: r for r in outcomes["responder"]["riskOfBias"]}
    assert rob[study.id]["assessedBy"] == "pipeline"
    assert rob[study.id]["pipelineVersion"] == extraction.PIPELINE_VERSION.label
    domains = {d["domain"]: d for d in rob[study.id]["domains"]}
    assert domains["deviations_from_intended_interventions"]["support"] == OPEN_LABEL
    assert [u["version"] for u in analysis["updates"]] == ["2026-12-03"]


def test_old_versions_stay_reachable_by_date_after_a_new_update(tmp_path: Path) -> None:
    store = _store(tmp_path)
    first = _record("601", date(2026, 11, 20))
    second = _record("602", date(2026, 12, 20))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, first.id)] = _extracted(
        "ALFA-4", [("placebo", 9, 90), ("alfadrug", 21, 90)]
    )
    llm.script[(EXTRACTOR, second.id)] = _extracted(
        "BETA-4", [("placebo", 11, 100), ("betadrug", 29, 100)]
    )
    out = tmp_path / "site"

    _update(store, date(2026, 12, 3), [first], llm, _retriever())
    build_site_data(tmp_path / "evidence", out)
    first_version = (out / "versions" / LMA / "2026-12-03.json").read_bytes()
    calls = len(llm.calls)
    assert _update(store, date(2026, 12, 4), [first], llm, _retriever()) is None
    assert len(llm.calls) == calls, "nothing new: no search hit is re-screened or re-extracted"
    _update(store, date(2026, 12, 21), [first, second], llm, _retriever())
    build_site_data(tmp_path / "evidence", out)

    assert (out / "versions" / LMA / "2026-12-03.json").read_bytes() == first_version
    latest = json.loads((out / "versions" / LMA / "2026-12-21.json").read_text())
    jsonschema.validate(latest, SCHEMA)
    [current] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    assert "version" not in current, "the current page is not a frozen version"
    assert [u["version"] for u in current["updates"]] == ["2026-12-21", "2026-12-03"]
    abstract_study = next(s for s in store.load(LMA).studies if s.label == "ALFA-4")
    assert abstract_study.extraction is not None
    assert abstract_study.extraction.source_kind == "abstract", "no posted results: abstract"


class FailingSource:
    """A source that is down for one record."""

    def __init__(self, record_id: str) -> None:
        self.record_id = record_id

    def find(self, record: ScreenedRecord) -> SourceText | None:
        if record.id == self.record_id:
            raise RetrievalError("ClinicalTrials.gov returned HTTP 503")
        return None


def test_a_record_whose_source_fails_waits_while_the_others_are_included(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    down = _record("701", date(2026, 11, 20), nct="NCT00000701")
    fine = _record("702", date(2026, 11, 21))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, fine.id)] = _extracted(
        "ALFA-7", [("placebo", 10, 100), ("alfadrug", 25, 100)]
    )
    retriever = Retriever([FailingSource(down.id), FakeAbstracts()])

    version = _update(store, date(2026, 12, 3), [down, fine], llm, retriever)

    assert version == "2026-12-03"
    state = store.load(LMA)
    assert [s.label for s in state.studies if s.id not in SEED_STUDIES] == ["ALFA-7"]
    assert [e.record.id for e in state.awaiting_inclusion] == [down.id]


def test_update_note_prose_with_a_number_not_in_the_difference_is_never_published(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    record = _record("701", date(2026, 11, 20))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, record.id)] = _extracted(
        "ALFA-5", [("placebo", 10, 100), ("alfadrug", 30, 100)]
    )
    llm.script[(NOTE_WRITER, f"{LMA}:2026-12-03")] = {
        "prose": "ALFA-5 cut the odds of non-response by 37%, a clear win for Alfadrug 10 mg."
    }

    _update(store, date(2026, 12, 3), [record], llm, _retriever())

    [note] = store.load(LMA).update_notes
    assert "37" not in note.prose
    assert note.prose_by == "code"
    assert reporting.numbers_in(note.prose) <= reporting.numbers_in("\n".join(note.facts))


def test_an_update_is_one_commit(tmp_path: Path) -> None:
    store = _store(tmp_path)
    record = _record("801", date(2026, 11, 20))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, record.id)] = _extracted(
        "ALFA-6", [("placebo", 10, 100), ("alfadrug", 30, 100)]
    )

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    git("init", "--quiet")
    git("add", ".")
    git("commit", "--quiet", "-m", "seed")

    _update(store, date(2026, 12, 3), [record], llm, _retriever())
    subprocess.run(
        ["bash", str(REPO / "scripts" / "commit-evidence.sh"), "2026-12-03"],
        cwd=tmp_path,
        check=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "PATH": "/usr/bin:/bin",
        },
    )

    assert git("status", "--porcelain") == ""
    assert git("rev-list", "--count", "HEAD").strip() == "2"
    changed = git("show", "--name-only", "--format=", "HEAD").split()
    assert sorted(changed) == [
        f"evidence/{LMA}/screening-ledger.jsonl",
        f"evidence/{LMA}/studies/pubmed-801.yaml",
        f"evidence/{LMA}/update-notes/2026-12-03.yaml",
        f"evidence/{LMA}/versions/2026-12-03.json",
    ]
