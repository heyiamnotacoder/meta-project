"""Seam 1: one daily update of one Living Meta-analysis that includes a new study.

An eligible record is retrieved, extracted, written as an Included Study, every affected
Outcome is re-fitted, and the update gets an Update Note and a frozen, dated version.
Every external boundary is an in-memory fake: the search source, the source-text
providers, the LLM client (scripted answers keyed by model and subject) and the clock.
"""

import json
import math
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema

from meta_project import extraction, reporting, screening
from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    ArmMean,
    BaselineArm,
    ContrastData,
    EvidenceStore,
    ScreenedRecord,
    treatments_of,
)
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.llm import LlmReply, LlmRequest
from meta_project.pipeline import analyse, build_site_data, daily_run
from meta_project.retrieval import (
    ClinicalTrialsGovResults,
    EuropePmcArticles,
    OpenAccessPdf,
    PmcFullText,
    RetrievalError,
    Retriever,
    SourceText,
)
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


ITCH = """\
  - id: itch
    name: Itch score, change from baseline
    kind: continuous
    effect_measure: MD
    better: lower
"""
"""A continuous Outcome that `_store(..., itch=True)` adds, with Seed data for it."""
SEED_ITCH = {"placebo": (-1.0, 2.5), "alfadrug": (-2.5, 2.6), "betadrug": (-3.0, 2.4)}


def _store(
    tmp_path: Path, itch: bool = False, analysed_age_group: str | None = None
) -> EvidenceStore:
    folder = tmp_path / "evidence" / LMA
    (folder / "studies").mkdir(parents=True)
    definition = (
        DEFINITION.replace("eligibility_rule:", f"{ITCH}eligibility_rule:") if itch else DEFINITION
    )
    if analysed_age_group is not None:
        definition += f"analysed_age_group: {analysed_age_group}\n"
    (folder / "living-meta-analysis.yaml").write_text(definition, encoding="utf-8")
    for study_id, arms in SEED_STUDIES.items():
        lines = [f"id: {study_id}", f"label: Seed trial {study_id[-1]}", "outcomes:"]
        for outcome, (events, total) in (("responder", (1, 2)), ("sae", (3, 4))):
            lines.append(f"  {outcome}:")
            lines += [
                f"    - {{treatment: {arm[0]}, events: {arm[events]}, total: {arm[total]}}}"
                for arm in arms
            ]
        if itch:
            lines.append("  itch:")
            lines += [
                f"    - {{treatment: {arm[0]}, mean: {SEED_ITCH[arm[0]][0]}, "
                f"sd: {SEED_ITCH[arm[0]][1]}, total: {arm[2]}}}"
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
    """No Escalation is expected here; one would fail the test. A Conclusion Flip's issue
    (a soft check, #18) is allowed: a new drug can take the top rank, for example."""

    def open(self, issue: Issue) -> IssueRef:
        if issue.title.startswith("Conclusion Flip"):
            return IssueRef(0, "https://example.test/issues/0")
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


PARALLEL = {"kind": "parallel", "mean_cluster_size": None, "icc": None}


def _extracted(
    label: str,
    responder: list[tuple[str, int, int]],
    reported_without_numbers: Mapping[str, str] | None = None,
    sae: list[tuple[str, int, int]] | None = None,
    design: Mapping[str, Any] = PARALLEL,
    outcomes: list[dict[str, Any]] | None = None,
    age_group: str = "adults",
    ages: str | None = "18 years and older",
) -> dict[str, Any]:
    """A scripted extraction. An arm whose treatment starts with `new:` is a drug not yet in
    the network, named after the colon at the network's level of detail. `outcomes`, built
    with `_outcome`, replaces the responder and sae arms."""
    return {
        "study_label": label,
        "design": dict(design),
        "age_group": age_group,
        "ages": ages,
        "outcomes": outcomes
        if outcomes is not None
        else [
            _outcome(outcome, [_arm(*arm) for arm in arms])
            for outcome, arms in (("responder", responder), ("sae", sae))
            if arms is not None
        ],
        "reported_without_numbers": [
            {"outcome": o, "why": why} for o, why in (reported_without_numbers or {}).items()
        ],
        "outcome_mismatches": [],
        "unmapped_arms": [],
    }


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
"""Every scripted Outcome's RoB 2 judgement, as the extraction call gives it."""


def _outcome(
    outcome: str,
    arms: list[dict[str, Any]],
    first_period: list[dict[str, Any]] | None = None,
    estimate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "outcome": outcome,
        "arms": arms,
        "first_period_arms": first_period,
        "estimate": estimate,
        "rob2": ROB2_ANSWER,
    }


def _arms(arms: list[tuple[str, int, int]]) -> list[dict[str, Any]]:
    return [_arm(*arm) for arm in arms]


def _arm(treatment: str, events: int, total: int) -> dict[str, Any]:
    if treatment.startswith("new:"):
        name = treatment.removeprefix("new:")
        return {
            "arm": name,
            "treatment": extraction.NEW_TREATMENT,
            "new_treatment_name": name,
            "events": events,
            "total": total,
        }
    return {
        "arm": treatment,
        "treatment": treatment,
        "new_treatment_name": "",
        "events": events,
        "total": total,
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
        if request.model == screening.SCREENING_VERSION.triage_model:
            return LlmReply({"decision": "pass", "reason": "Could be an RCT."}, request.model)
        return LlmReply(
            {"decision": "include", "exclusion_category": "none", "reason": "Eligible."},
            request.model,
        )


EXTRACTOR = extraction.EXTRACTION_VERSION.model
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
    assert study.outcomes["responder"] == (
        ArmCount("placebo", 20, 150),
        ArmCount("alfadrug", 45, 150),
    )
    assert (study.pmid, study.doi, study.registry_ids) == ("501", "10.1000/501", ("NCT00000501",))
    provenance = study.extraction
    assert provenance is not None
    assert provenance.record == record.id
    assert (provenance.source_kind, provenance.source_ref) == ("registry_results", "NCT00000501")
    assert provenance.pipeline_version == extraction.EXTRACTION_VERSION.label
    assert provenance.extracted_on == date(2026, 12, 3)
    assert "Posted results of NCT00000501" in llm.prompts[(EXTRACTOR, record.id)]
    assert store.read_source_text(LMA, study.id) == "Posted results of NCT00000501"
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
    assert rob[study.id]["pipelineVersion"] == extraction.EXTRACTION_VERSION.label
    domains = {d["domain"]: d for d in rob[study.id]["domains"]}
    assert domains["deviations_from_intended_interventions"]["support"] == OPEN_LABEL
    assert [u["version"] for u in analysis["updates"]] == ["2026-12-03"]


def test_a_trial_in_children_is_included_but_not_pooled_in_an_adult_network(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path, analysed_age_group="adults")
    record = _record("701", date(2026, 11, 20))
    llm = FakeLlm()
    answer = _extracted(
        "PEDS-1",
        [("placebo", 5, 60), ("new:Gammadrug 5 mg", 30, 60)],
        sae=[("placebo", 1, 60), ("new:Gammadrug 5 mg", 2, 60)],
        age_group="children",
        ages="6 to 11 years",
    )
    # Data that may not match an Outcome would be escalated in a trial the network pools.
    answer["outcome_mismatches"] = [
        {
            "outcome": "responder",
            "reported_as": "Response at week 4",
            "why": "The Outcome is response at week 12; the trial reports week 4 only.",
            "arms": _arms([("placebo", 3, 60), ("alfadrug", 20, 60)]),
        }
    ]
    llm.script[(EXTRACTOR, record.id)] = answer
    llm.script[(NOTE_WRITER, f"{LMA}:2026-12-03")] = {
        "prose": "PEDS-1, a trial in children, is included but not pooled in this network."
    }
    before = {o.outcome.id: o.fit for o in analyse(store.load(LMA)).outcomes}

    version = _update(store, date(2026, 12, 3), [record], llm, _retriever())

    # Published: the review includes it (PRISMA counts it), with its age group recorded...
    assert version == "2026-12-03"
    state = store.load(LMA)
    [study] = [s for s in state.studies if s.id not in SEED_STUDIES]
    assert (study.age_group, study.ages) == ("children", "6 to 11 years")
    assert set(study.outcomes) == {"responder", "sae"}
    assert state.escalations == (), "nothing of it is pooled, so nothing to decide"
    # ...but no Outcome pools it, and the adult estimates are as they were.
    after = analyse(state)
    for outcome in after.outcomes:
        assert study not in state.pooled_studies(outcome.outcome.id)
        assert [(u.study_id, u.reason) for u in outcome.unpooled] == [(study.id, "other-age-group")]
        assert outcome.fit == before[outcome.outcome.id]
    [note] = state.update_notes
    facts = "\n".join(note.facts)
    assert "Added PEDS-1, from the PubMed abstract (pubmed:701); it is a trial in children, " in (
        facts
    )
    assert "Treatment response: PEDS-1 is included but not pooled: this network analyses " in (
        facts
    )
    assert "Alfadrug" not in facts, "no estimate moved"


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


def test_the_full_text_found_is_what_is_extracted_from_recorded_and_stored(
    tmp_path: Path,
) -> None:
    """Seam 1 with the real providers behind one fake fetcher: no posted results, but the
    article is in PubMed Central's open-access collection, so its XML is read (#14)."""
    store = _store(tmp_path)
    record = _record("901", date(2026, 11, 20))
    jats = (REPO / "tests" / "fixtures" / "full-text" / "ficta-1.xml").read_bytes()
    europe_pmc = "https://www.ebi.ac.uk/europepmc/webservices/rest"
    article = {"pmid": "901", "pmcid": "PMC9000001", "inEPMC": "Y", "isOpenAccess": "Y"}

    def fetch(url: str) -> bytes | None:
        if url.startswith(f"{europe_pmc}/search?"):
            return json.dumps({"resultList": {"result": [article]}}).encode()
        return {f"{europe_pmc}/PMC9000001/fullTextXML": jats}.get(url)

    class NoPdfs:
        def to_markdown(self, pdf: bytes) -> str:
            raise AssertionError("the XML comes first")

    articles = EuropePmcArticles(fetch)
    retriever = Retriever(
        [
            ClinicalTrialsGovResults(fetch),
            PmcFullText(articles),
            OpenAccessPdf(articles, NoPdfs(), fetch),
            FakeAbstracts(),
        ]
    )
    llm = FakeLlm()
    llm.script[(EXTRACTOR, record.id)] = _extracted(
        "FICTA-1", [("placebo", 18, 120), ("alfadrug", 61, 120)]
    )

    assert _update(store, date(2026, 12, 3), [record], llm, retriever) == "2026-12-03"

    [study] = [s for s in store.load(LMA).studies if s.label == "FICTA-1"]
    assert study.extraction is not None
    assert (study.extraction.source_kind, study.extraction.source_ref) == (
        "pmc_xml",
        "PMC9000001",
    )
    stored = store.read_source_text(LMA, study.id)
    assert "| EASI-75 | 61 (50.8%) | 18 (15.0%) |" in stored
    assert stored in llm.prompts[(EXTRACTOR, record.id)], "stored exactly as the model read it"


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
        f"evidence/{LMA}/source-texts/pubmed-801.md",
        f"evidence/{LMA}/studies/pubmed-801.yaml",
        f"evidence/{LMA}/update-notes/2026-12-03.yaml",
        f"evidence/{LMA}/versions/2026-12-03.json",
    ]


def test_a_study_enters_only_the_outcomes_it_reports_and_the_update_note_says_so(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    record = _record("901", date(2026, 11, 20))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, record.id)] = _extracted(
        "ALFA-9",
        [("placebo", 10, 100), ("alfadrug", 30, 100)],
        reported_without_numbers={"sae": "Serious adverse events are given only as a total."},
    )

    _update(store, date(2026, 12, 3), [record], llm, _retriever())

    state = store.load(LMA)
    [study] = [s for s in state.studies if s.id not in SEED_STUDIES]
    assert set(study.outcomes) == {"responder"}
    [(outcome, without)] = study.reported_without_data.items()
    assert (outcome, without.reason) == ("sae", "data-not-extractable")
    [note] = state.update_notes
    assert any("entered Treatment response" in f for f in note.facts)
    assert (
        "Serious adverse events: ALFA-9 reported it, but its data could not be extracted, "
        "so it is not pooled."
    ) in note.facts


def test_a_new_drug_becomes_a_new_treatment_and_is_announced(tmp_path: Path) -> None:
    store = _store(tmp_path)
    first = _record("911", date(2026, 11, 20))
    second = _record("912", date(2026, 12, 20))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, first.id)] = _extracted(
        "GAMMA-1", [("placebo", 10, 100), ("new:Gammadrug 5 mg", 35, 100)]
    )
    llm.script[(EXTRACTOR, second.id)] = _extracted(
        "GAMMA-2", [("placebo", 12, 110), ("new:gammadrug 5MG", 40, 110)]
    )

    _update(store, date(2026, 12, 3), [first], llm, _retriever())

    state = store.load(LMA)
    gamma = state.definition.treatments[-1]
    assert gamma.name == "Gammadrug 5 mg"
    assert gamma.added is not None
    assert (gamma.added.version, gamma.added.study) == ("2026-12-03", "pubmed-911")
    [study] = [s for s in state.studies if s.id not in SEED_STUDIES]
    assert treatments_of(study.outcomes["responder"]) == ("placebo", gamma.id)
    [note] = state.update_notes
    assert "New Treatment: Gammadrug 5 mg, created for GAMMA-1." in note.facts
    assert any(f.startswith("Treatment response, Gammadrug 5 mg vs Placebo") for f in note.facts)

    # The next trial of the same drug maps to the Treatment it created, even when the model
    # spells it differently: none is added.
    _update(store, date(2026, 12, 21), [first, second], llm, _retriever())

    state = store.load(LMA)
    assert [t.name for t in state.definition.treatments].count("Gammadrug 5 mg") == 1
    newest = state.update_notes[-1]
    assert not any(f.startswith("New Treatment") for f in newest.facts)
    out = tmp_path / "site"
    build_site_data(tmp_path / "evidence", out)
    [current] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    responder = next(o for o in current["outcomes"] if o["id"] == "responder")
    assert gamma.id in {e["treatment"]["id"] for e in responder["estimates"]}
    assert responder["studyCount"] == 5


def test_a_trial_that_does_not_connect_is_announced_and_a_linking_trial_brings_it_in(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    island = _record("921", date(2026, 11, 20))
    linking = _record("922", date(2026, 12, 20))
    llm = FakeLlm()
    llm.script[(EXTRACTOR, island.id)] = _extracted(
        "HEAD-1",
        [("new:Gammadrug 5 mg", 30, 90), ("new:Deltadrug 1 mg", 25, 90)],
        sae=[("new:Gammadrug 5 mg", 95, 90), ("new:Deltadrug 1 mg", 4, 90)],  # impossible
    )
    llm.script[(EXTRACTOR, linking.id)] = _extracted(
        "LINK-1", [("placebo", 9, 100), ("new:Gammadrug 5 mg", 33, 100)]
    )

    _update(store, date(2026, 12, 3), [island], llm, _retriever())

    [note] = store.load(LMA).update_notes
    assert (
        "Treatment response: HEAD-1 is included but not pooled: not connected to the network."
    ) in note.facts
    assert "New Treatment: Deltadrug 1 mg, created for HEAD-1." in note.facts
    assert not any("no estimate before, no estimate after" in f for f in note.facts)
    assert (
        "Serious adverse events: HEAD-1 reported it, but its data could not be extracted, "
        "so it is not pooled."
    ) in note.facts, "numbers the code can't use are listed, not dropped silently"

    _update(store, date(2026, 12, 21), [island, linking], llm, _retriever())

    newest = store.load(LMA).update_notes[-1]
    assert "Treatment response: HEAD-1 is now pooled." in newest.facts
    assert any(
        f.startswith("Treatment response, Deltadrug 1 mg vs Placebo: OR no estimate before")
        for f in newest.facts
    ), "the newly pooled study's Treatments get estimates too"
    out = tmp_path / "site"
    build_site_data(tmp_path / "evidence", out)
    [current] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    responder = next(o for o in current["outcomes"] if o["id"] == "responder")
    assert responder["notPooled"] == []
    assert responder["studyCount"] == 5


def test_design_rules_turn_reported_arms_into_data_that_counts_no_patient_twice(
    tmp_path: Path,
) -> None:
    """#16: a multi-arm, a crossover and a cluster trial in one daily update."""
    store = _store(tmp_path)
    multi, crossover, cluster = (
        _record(pmid, date(2026, 11, 20)) for pmid in ("901", "902", "903")
    )
    llm = FakeLlm()
    # Two arms on one Treatment (the Seed pools with and without topicals), an arm on a
    # drug outside the network, and one shared placebo arm, which is entered once, whole.
    llm.script[(EXTRACTOR, multi.id)] = _extracted(
        "MULTI-1",
        [],
        outcomes=[
            _outcome(
                "responder",
                [
                    _arm("placebo", 15, 150),
                    {**_arm("alfadrug", 30, 100), "arm": "Alfadrug alone"},
                    {**_arm("alfadrug", 40, 100), "arm": "Alfadrug + TCS"},
                    _arm("betadrug", 35, 100),
                    {**_arm("not_in_network", 33, 99), "arm": "Gammadrug"},
                ],
            )
        ],
    )
    # 60 patients took both drugs in turn: the all-period counts hold each one twice.
    llm.script[(EXTRACTOR, crossover.id)] = _extracted(
        "CROSS-1",
        [],
        design={"kind": "crossover", "mean_cluster_size": None, "icc": None},
        outcomes=[
            _outcome(
                "responder",
                _arms([("placebo", 12, 60), ("alfadrug", 30, 60)]),
                first_period=_arms([("placebo", 5, 30), ("alfadrug", 14, 30)]),
            ),
            _outcome(
                "sae",
                _arms([("placebo", 2, 60), ("alfadrug", 3, 60)]),
                estimate={
                    "treatment": "alfadrug",
                    "new_treatment_name": "",
                    "versus": "placebo",
                    "versus_new_treatment_name": "",
                    "measure": "odds_ratio",
                    "value": 1.5,
                    "ci_lower": 0.5,
                    "ci_upper": 4.5,
                    "standard_error": None,
                },
            ),
        ],
    )
    # Mean cluster size 21 and the default ICC 0.05: a design effect of 2.
    llm.script[(EXTRACTOR, cluster.id)] = _extracted(
        "CLUSTER-1",
        [("placebo", 20, 200), ("betadrug", 41, 210)],
        design={"kind": "cluster", "mean_cluster_size": 21, "icc": None},
    )

    _update(store, date(2026, 12, 3), [multi, crossover, cluster], llm, _retriever())

    state = store.load(LMA)
    new = {s.label: s for s in state.studies if s.id not in SEED_STUDIES}
    assert set(new) == {"MULTI-1", "CROSS-1", "CLUSTER-1"}

    def arms(label: str, outcome: str) -> list[tuple[str, int, int]]:
        data = new[label].outcomes[outcome]
        assert not isinstance(data, ContrastData)
        assert all(isinstance(a, ArmCount) for a in data)
        return [(a.treatment, a.events, a.total) for a in data if isinstance(a, ArmCount)]

    assert arms("MULTI-1", "responder") == [
        ("placebo", 15, 150),
        ("alfadrug", 70, 200),
        ("betadrug", 35, 100),
    ]
    assert arms("CROSS-1", "responder") == [("placebo", 5, 30), ("alfadrug", 14, 30)]
    assert arms("CLUSTER-1", "responder") == [("placebo", 10, 100), ("betadrug", 21, 105)]
    # No patient counted twice: each study analyses at most the participants it randomised.
    randomised = {"MULTI-1": 550, "CROSS-1": 60, "CLUSTER-1": 410}
    for label, participants in randomised.items():
        assert sum(total for _, _, total in arms(label, "responder")) <= participants
    # What a rule did is kept with the study, through the evidence store.
    cluster_provenance = new["CLUSTER-1"].extraction
    assert cluster_provenance is not None
    assert "design effect 2 (assumed ICC 0.05)" in cluster_provenance.notes["responder"]
    assert new["CLUSTER-1"].design == "cluster"

    # The crossover's sae has no first-period data but a paired odds ratio (#33): it is
    # pooled as that estimate, its all-period counts never, and it is not an Escalation
    # (NoIssues fails the test on any issue).
    sae = new["CROSS-1"].outcomes["sae"]
    assert sae == ContrastData(
        BaselineArm("placebo"),
        (ArmContrast("alfadrug", math.log(1.5), (math.log(4.5) - math.log(0.5)) / 3.92),),
    )
    crossover_provenance = new["CROSS-1"].extraction
    assert crossover_provenance is not None
    assert (
        "Paired estimate used: odds ratio 1.5 (95% CI 0.5 to 4.5)"
        in (crossover_provenance.notes["sae"])
    )
    assert state.escalations == ()

    out = tmp_path / "site"
    build_site_data(tmp_path / "evidence", out)
    [analysis] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    sae_analysis = next(o for o in analysis["outcomes"] if o["id"] == "sae")
    assert "CROSS-1" not in [e["study"]["label"] for e in sae_analysis["notPooled"]]


def _mean_arm(
    treatment: str, mean: float, sd: float | None, total: int, arm: str | None = None
) -> dict[str, Any]:
    """A continuous arm; without an SD, it gives a standard error of 0.25 instead."""
    return {
        "arm": arm or treatment,
        "treatment": treatment,
        "new_treatment_name": "",
        "mean": mean,
        "sd": sd,
        "se": None if sd is not None else 0.25,
        "ci_lower": None,
        "ci_upper": None,
        "total": total,
    }


def _continuous(outcome: str, arms: list[dict[str, Any]]) -> dict[str, Any]:
    """A continuous Outcome reported as the score its definition says."""
    return {**_outcome(outcome, arms), "score": "change_from_baseline", "score_differs": False}


def test_continuous_outcomes_enter_through_the_daily_update_with_the_handbook_rules(
    tmp_path: Path,
) -> None:
    """#48: a multi-arm and a cluster trial report a continuous Outcome."""
    store = _store(tmp_path, itch=True)
    multi, cluster = (_record(pmid, date(2026, 11, 20)) for pmid in ("911", "912"))
    llm = FakeLlm()
    # Two arms on one Treatment are combined by the Handbook formula; one arm gives a
    # standard error, from which its SD is derived.
    llm.script[(EXTRACTOR, multi.id)] = _extracted(
        "MULTI-2",
        [],
        outcomes=[
            _outcome("responder", _arms([("placebo", 10, 100), ("alfadrug", 50, 200)])),
            _continuous(
                "itch",
                [
                    _mean_arm("placebo", -1.0, None, 100),
                    _mean_arm("alfadrug", -2.0, 2.0, 100, arm="Alfadrug am"),
                    _mean_arm("alfadrug", -3.0, 2.0, 100, arm="Alfadrug pm"),
                ],
            ),
        ],
    )
    # Mean cluster size 21 and the default ICC 0.05: n is halved, means and SDs kept.
    llm.script[(EXTRACTOR, cluster.id)] = _extracted(
        "CLUSTER-2",
        [],
        design={"kind": "cluster", "mean_cluster_size": 21, "icc": None},
        outcomes=[
            _continuous(
                "itch",
                [_mean_arm("placebo", -1.1, 2.4, 200), _mean_arm("betadrug", -3.2, 2.5, 210)],
            )
        ],
    )

    version = _update(store, date(2026, 12, 3), [multi, cluster], llm, _retriever())

    assert version == "2026-12-03"
    state = store.load(LMA)
    new = {s.label: s for s in state.studies if s.id not in SEED_STUDIES}

    def means(label: str) -> list[tuple[str, float, float, int]]:
        data = new[label].outcomes["itch"]
        assert not isinstance(data, ContrastData)
        assert all(isinstance(a, ArmMean) for a in data)
        return [
            (a.treatment, a.mean, round(a.sd, 4), a.total) for a in data if isinstance(a, ArmMean)
        ]

    # 200 participants on Alfadrug: mean -2.5; the SD holds both arms' spread and the
    # difference between their means.
    assert means("MULTI-2") == [("placebo", -1.0, 2.5, 100), ("alfadrug", -2.5, 2.057, 200)]
    assert means("CLUSTER-2") == [("placebo", -1.1, 2.4, 100), ("betadrug", -3.2, 2.5, 105)]

    # What the rules and the SD derivation did, as the Update Note states it.
    [note] = state.update_notes
    assert (
        "Added MULTI-2, from the PubMed abstract (pubmed:911); it entered Treatment response "
        "and Itch score, change from baseline."
    ) in note.facts
    assert (
        "MULTI-2, Itch score, change from baseline: SD derived from the standard error for "
        "placebo (Cochrane Handbook 6.5.2.2); arms on one Treatment combined (means and SDs "
        "by the Cochrane Handbook formula)."
    ) in note.facts
    assert (
        "CLUSTER-2, Itch score, change from baseline: Participants divided by the design "
        "effect 2 (assumed ICC 0.05); means and SDs unchanged."
    ) in note.facts

    out = tmp_path / "site"
    build_site_data(tmp_path / "evidence", out)
    [analysis] = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    itch = next(o for o in analysis["outcomes"] if o["id"] == "itch")
    assert itch["studyCount"] == 5 and itch["notPooled"] == []
