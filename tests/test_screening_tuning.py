"""The screening Tuning Run (#94): any screening Prompt Set run on chosen Batches of a frozen
Record Snapshot and scored against the Reference Set, with no search and nothing written to
the evidence store (ADR-0027). Every model reply is kept (`RecordedReplies`, ADR-0025), so a
stopped run carries on without asking anything twice.

The snapshot, Reference Set and Batches are small fixture files; the source that fetches the
abstracts again and the LLM are scripted fakes.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from meta_project import screening
from meta_project.benchmark import (
    BenchmarkError,
    Rate,
    RecordedReplies,
    build_benchmark_site_data,
    read_batches,
    read_record_snapshot,
    read_reference_set,
    refuse_second_screening_held_out,
    run_screening_tuning,
    write_screening_tuning_report,
)
from meta_project.llm import LlmReply, LlmRequest, UsageLimitReached
from meta_project.search import Record

LMA = "test-lma"
RULE = "Randomised trials of any topical drug in people with the condition."
RAN_ON = date(2026, 12, 7)

# key, kind, reference decision, reason, study, batch; and what the scripted LLM answers:
# triage "exclude", or the eligibility decision after triage passes.
FIXTURE: list[tuple[str, str, str, str | None, str | None, int, str]] = [
    ("pubmed:1", "journal_article", "include", None, "Alpha 2024", 1, "include"),
    ("pubmed:2", "journal_article", "include", None, "Alpha 2024+Zeta 2024", 1,
     "triage-exclude"),
    ("pubmed:3", "journal_article", "include", None, "Beta 2024", 1, "triage-exclude"),
    ("pubmed:4", "journal_article", "exclude", "A narrative review.", None, 1, "triage-exclude"),
    ("pubmed:5", "journal_article", "exclude", "Adults with psoriasis.", "Gamma 2024", 1,
     "include"),
    ("clinicaltrials.gov:NCT00000005", "registry_result", "exclude",
     "The registry entry of a psoriasis trial.", "Gamma 2024", 1, "uncertain"),
    ("pubmed:6", "journal_article", "include", None, "Delta 2025", 2, "uncertain"),
    ("pubmed:7", "journal_article", "exclude", "Not randomised.", None, 2, "exclude"),
    ("pubmed:8", "journal_article", "include", None, "Held 2025", 3, "include"),
    ("pubmed:9", "journal_article", "exclude", "Not randomised.", None, 4, "exclude"),
]  # fmt: skip
HELD_OUT = {3, 4}


def _write_fixture(root: Path, signed_off: dict[str, str] | None = None) -> Path:
    folder = root / "reference" / LMA
    folder.mkdir(parents=True)
    snapshot = {
        "living_meta_analysis": LMA,
        "searched_from": "2023-06-29",
        "through": "2026-12-05",
        "taken_on": "2026-12-06",
        "code_version": "abc1234",
        "queries": {"pubmed": "test condition"},
        "records": len(FIXTURE),
        "records_by_source": {},
    }
    (folder / "snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    lines, reference = [], []
    for key, kind, decision, reason, study, _, _ in FIXTURE:
        source, native_id = key.split(":", 1)
        lines.append(
            {
                "key": key,
                "source": source,
                "native_id": native_id,
                "kind": kind,
                "title": f"Title of {key}",
                "entry_date": "2024-01-01",
                "pmid": native_id if source == "pubmed" else None,
                "doi": None,
                "registry_ids": [native_id] if source != "pubmed" else [],
                "abstract_sha256": _sha(f"Abstract of {key}."),
            }
        )
        line: dict[str, Any] = {
            "key": key,
            "decision": decision,
            "study": study,
            "read": "abstract",
        }
        if reason is not None:
            line["reason"] = reason
        reference.append(line)
    _jsonl(folder / "records.jsonl", lines)
    _jsonl(folder / "reference-set.jsonl", reference)
    (folder / "reference-set.json").write_text(
        json.dumps({"livingMetaAnalysis": LMA, "records": len(FIXTURE), "signedOff": signed_off}),
        encoding="utf-8",
    )
    batches = [
        {
            "number": n,
            "heldOut": n in HELD_OUT,
            "records": [key for key, *_, batch, _ in FIXTURE if batch == n],
        }
        for n in (1, 2, 3, 4)
    ]
    (folder / "batches.json").write_text(
        json.dumps({"livingMetaAnalysis": LMA, "seed": 7, "batchSize": 200, "batches": batches}),
        encoding="utf-8",
    )
    return folder


def _jsonl(path: Path, lines: Sequence[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class FakeSource:
    """Fetches each record again, with the abstract it had when frozen, except that one
    abstract has changed since and one record is gone."""

    def __init__(self, source: str, changed: str = "", gone: str = "") -> None:
        self.source, self.changed, self.gone = source, changed, gone
        self.fetched: list[str] = []

    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        self.fetched.extend(native_ids)
        return [
            Record(
                source=self.source,
                native_id=i,
                title="Retitled since",
                abstract="Edited." if i == self.changed else f"Abstract of {self.source}:{i}.",
                entry_date=date(2024, 1, 1),
            )
            for i in native_ids
            if i != self.gone
        ]


def _fetchers(changed: str = "", gone: str = "") -> dict[str, FakeSource]:
    return {
        "pubmed": FakeSource("pubmed", changed, gone),
        "clinicaltrials.gov": FakeSource("clinicaltrials.gov"),
    }


SCRIPT = {key: answer for key, *_, answer in FIXTURE}


class ScriptedLlm:
    """Answers each record as FIXTURE says; stops with the plan's usage limit when it is
    asked about `stop_at`. Records which records it triaged, and with what system text."""

    def __init__(self, stop_at: str | None = None) -> None:
        self.stop_at = stop_at
        self.triaged: list[str] = []
        self.systems: set[str] = set()

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if request.subject == self.stop_at:
            raise UsageLimitReached("usage limit reached")
        self.systems.add(request.system)
        answer = SCRIPT[request.subject]
        if request.model == screening.SCREENING_VERSION.triage_model:
            self.triaged.append(request.subject)
            decision = "exclude" if answer == "triage-exclude" else "pass"
            return LlmReply({"decision": decision, "reason": f"Triage: {decision}."}, request.model)
        category = "other" if answer == "exclude" else "none"
        data = {"decision": answer, "exclusion_category": category, "reason": f"Judged {answer}."}
        return LlmReply(data, request.model)


CANDIDATE = replace(
    screening.LIVE_PROMPT_SET,
    id="screening-candidate",
    triage=replace(screening.LIVE_PROMPT_SET.triage, system="Candidate triage. {rule}"),
)
"""An unlocked candidate Prompt Set, as a tuning session writes one."""


def _run(
    tmp_path: Path,
    batches: Sequence[int] = (1, 2),
    prompt_set: screening.PromptSet = CANDIDATE,
    llm: ScriptedLlm | None = None,
    fetchers: dict[str, FakeSource] | None = None,
    replies: str = "replies.jsonl",
    at_a_time: int = 1,
) -> Any:
    folder = tmp_path / "reference" / LMA
    if not folder.exists():
        _write_fixture(tmp_path)
    return run_screening_tuning(
        read_record_snapshot(folder),
        read_reference_set(folder),
        read_batches(folder),
        RULE,
        prompt_set,
        batches,
        fetchers=fetchers if fetchers is not None else _fetchers(),
        llm=RecordedReplies(tmp_path / "runs" / replies, llm or ScriptedLlm()),
        ran_on=RAN_ON,
        at_a_time=at_a_time,
    )


def test_a_tuning_run_scores_the_prompt_set_against_the_reference_set(tmp_path: Path) -> None:
    llm = ScriptedLlm()
    result = _run(tmp_path, llm=llm)
    score = result.score

    # Only the chosen Batches are screened, with the candidate's own text.
    assert sorted(llm.triaged) == sorted(key for key, *_, b, _ in FIXTURE if b in (1, 2))
    assert f"Candidate triage. {RULE}" in llm.systems
    # Included studies Alpha (one of its records a joint report with Zeta, so one study),
    # Beta, Delta: Beta is lost at triage; "uncertain" is kept.
    reference = read_reference_set(tmp_path / "reference" / LMA)
    assert [s.label for s in reference.reference_studies if s.decision == "include"] == [
        "Alpha 2024+Zeta 2024",
        "Beta 2024",
        "Delta 2025",
        "Held 2025",
    ]
    assert score.sensitivity.triage == Rate(2, 3)
    assert score.sensitivity.eligibility == Rate(2, 2)
    assert score.sensitivity.overall == Rate(2, 3)
    # Every other record: pubmed:4, pubmed:5, the registry entry, pubmed:7.
    assert score.specificity.triage == Rate(1, 4)
    assert score.specificity.eligibility == Rate(1, 3)
    assert score.specificity.overall == Rate(2, 4)
    assert (score.records_screened, score.records_held_for_human) == (8, 2)
    # Registry Results are reported apart (ADR-0024).
    by_kind = {k.kind: k for k in result.by_record_kind}
    articles, registry_results = by_kind["journal_article"], by_kind["registry_result"]
    assert (articles.records_screened, registry_results.records_screened) == (7, 1)
    assert articles.specificity.overall == Rate(2, 3)
    assert registry_results.specificity.overall == Rate(0, 1)


def test_every_disagreement_shows_the_pipelines_reason_beside_the_references(
    tmp_path: Path,
) -> None:
    disagreements = _run(tmp_path).score.disagreements

    assert [
        (
            d.kind,
            d.study,
            d.stage,
            d.reference_decision,
            d.reference_reason,
            [(r.record_id, r.decision, r.reason) for r in d.records],
        )
        for d in disagreements
    ] == [
        (
            "missed_included_study",
            "Beta 2024",
            "triage",
            "include",
            None,
            [("pubmed:3", "excluded_at_triage", "Triage: exclude.")],
        ),
        (
            "kept_record_not_included",
            "Gamma 2024",
            "eligibility",
            "exclude",
            "Adults with psoriasis.",
            [("pubmed:5", "included", "Judged include.")],
        ),
        (
            "kept_record_not_included",
            "Gamma 2024",
            "eligibility",
            "exclude",
            "The registry entry of a psoriasis trial.",
            [("clinicaltrials.gov:NCT00000005", "uncertain", "Judged uncertain.")],
        ),
    ]


def test_records_not_seen_as_the_reviewers_saw_them_are_listed(tmp_path: Path) -> None:
    result = _run(tmp_path, fetchers=_fetchers(changed="1", gone="7"))

    assert result.abstracts_changed == ("pubmed:1",)
    assert result.abstracts_unavailable == ("pubmed:7",)


def test_a_run_stopped_part_way_resumes_without_asking_anything_twice(tmp_path: Path) -> None:
    uninterrupted = _run(tmp_path, replies="uninterrupted.jsonl")

    stopped = ScriptedLlm(stop_at="pubmed:5")
    with pytest.raises(UsageLimitReached):
        _run(tmp_path, llm=stopped, at_a_time=2)
    resumed = ScriptedLlm()
    result = _run(tmp_path, llm=resumed, at_a_time=2)

    # Each record answered before the stop was kept as it returned and is not asked again.
    assert "pubmed:5" in resumed.triaged
    assert set(stopped.triaged).isdisjoint(resumed.triaged)
    assert len(stopped.triaged) + len(resumed.triaged) == 8
    assert result.score == uninterrupted.score


def test_scoring_a_held_out_batch_with_an_unlocked_prompt_set_is_refused(
    tmp_path: Path,
) -> None:
    llm = ScriptedLlm()

    with pytest.raises(BenchmarkError, match="locked"):
        _run(tmp_path, batches=(3, 4), llm=llm)
    assert llm.triaged == []


def test_held_out_batches_are_scored_once_together_and_alone(tmp_path: Path) -> None:
    locked, results = screening.PROMPT_SETS.get("screening-2"), tmp_path / "results"
    with pytest.raises(BenchmarkError, match="apart"):
        _run(tmp_path, batches=(2, 3, 4), prompt_set=locked)
    with pytest.raises(BenchmarkError, match=r"every Held-out Batch together"):
        _run(tmp_path, batches=(3,), prompt_set=locked)

    held_out = _run(tmp_path, batches=(3, 4), prompt_set=locked)
    written = write_screening_tuning_report(held_out, results, code_version="abc1234")

    assert written.name == "screening--test-lma--screening-2--held-out.json"
    report = json.loads(written.read_text(encoding="utf-8"))
    assert (report["heldOut"], report["batches"]) == (True, [3, 4])
    assert report["promptSet"]["locked"] is True
    with pytest.raises(BenchmarkError, match="already"):
        refuse_second_screening_held_out(results, LMA)
    with pytest.raises(BenchmarkError, match="already"):
        write_screening_tuning_report(held_out, results, code_version="abc1234")


def test_an_unknown_batch_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BenchmarkError, match="Batch 9"):
        _run(tmp_path, batches=(9,))


def test_reports_are_one_per_prompt_set_and_batches_and_stay_off_the_site(
    tmp_path: Path,
) -> None:
    _write_fixture(tmp_path, signed_off={"by": "Dhruvik", "date": "2026-12-08"})
    results = tmp_path / "results"
    first = write_screening_tuning_report(_run(tmp_path, batches=(1,)), results, None)
    second = write_screening_tuning_report(_run(tmp_path, batches=(1, 2)), results, None)

    assert first.parent == second.parent == results / "tuning"
    assert first.name == "screening--test-lma--screening-candidate--batches-1.json"
    assert second.name == "screening--test-lma--screening-candidate--batches-1-2.json"
    report = json.loads(second.read_text(encoding="utf-8"))  # checked against the schema
    assert report["referenceSignedOff"] == {"by": "Dhruvik", "date": "2026-12-08"}
    assert report["screening"]["sensitivity"]["overall"] == {"agreed": 2, "total": 3}
    assert report["disagreements"][1]["referenceReason"] == "Adults with psoriasis."
    site = json.loads(build_benchmark_site_data(results, tmp_path / "site").read_text())
    assert "test-lma" not in json.dumps(site)
