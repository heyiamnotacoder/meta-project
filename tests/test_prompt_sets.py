"""Prompt Sets: named, locked and selectable for screening and extraction (#90, ADR-0023).

screening-2 and extraction-9 are the sets the pipeline ran with before Prompt Sets were
values, byte for byte (their fingerprints in the lock files were taken from that code), so
every ledger entry and study still names what made it. screening-4, chosen by tuning (#96),
is locked and live since #97. `screen` and `extract` send whichever set they
are given (Seam 1, scripted model). A released set can't change; a new one can be added.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

import pytest

from meta_project import extraction, pipeline, screening
from meta_project.evidence import (
    DateRange,
    FrequentistAnalysis,
    LivingMetaAnalysisDefinition,
    Outcome,
    ScreenedRecord,
    Treatment,
)
from meta_project.llm import LlmReply, LlmRequest
from meta_project.prompt_registry import PromptRegistry, UnknownPromptSet
from meta_project.retrieval import SourceText
from meta_project.search import Record

TODAY = date(2026, 12, 6)


@dataclass
class RecordingModel:
    """Answers every request with `answer` and keeps what it was sent."""

    answer: Mapping[str, Any]
    requests: list[LlmRequest] = field(default_factory=list)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        self.requests.append(request)
        return LlmReply(self.answer, request.model)


# The live sets and the Pipeline Version


def test_the_live_sets_are_the_chosen_locked_sets_and_the_pipeline_version_names_them() -> None:
    # screening-4: chosen by screening tuning (#96), locked and made live by #97.
    # extraction-10: extraction-9 plus each trial's age group (#121).
    assert screening.LIVE_PROMPT_SET.id == "screening-4"
    assert extraction.LIVE_PROMPT_SET.id == "extraction-10"
    assert screening.PROMPT_SETS.is_locked(screening.LIVE_PROMPT_SET)
    assert extraction.PROMPT_SETS.is_locked(extraction.LIVE_PROMPT_SET)
    assert screening.SCREENING_VERSION.label == (
        "screening-4 (triage claude-haiku-5-5, eligibility claude-opus-5-5)"
    )
    assert extraction.EXTRACTION_VERSION.label == "extraction-10 (claude-opus-5-5)"
    assert pipeline.PIPELINE_VERSION.label == (
        "screening-4 (triage claude-haiku-5-5, eligibility claude-opus-5-5); "
        "extraction extraction-10 (claude-opus-5-5)"
    )


def test_released_sets_stay_locked_after_the_live_set_moves_on() -> None:
    # Ledger entries name screening-2 (#13 to #97): it stays locked and findable.
    assert screening.PROMPT_SETS.is_locked(screening.PROMPT_SETS.get("screening-2"))


def test_no_locked_prompt_set_has_changed() -> None:
    # A failure here means a released Prompt Set was edited: add a new set instead.
    assert screening.PROMPT_SETS.problems() == ()
    assert extraction.PROMPT_SETS.problems() == ()


def test_a_set_is_found_by_its_id() -> None:
    assert screening.PROMPT_SETS.get("screening-4") is screening.LIVE_PROMPT_SET
    with pytest.raises(UnknownPromptSet):
        extraction.PROMPT_SETS.get("extraction-0")


# Seam 1: the given set is what is sent

RECORD = Record(
    source="pubmed",
    native_id="7",
    title="A trial",
    abstract="Randomised.",
    entry_date=date(2026, 12, 1),
    pmid="7",
)
CANDIDATE = replace(
    screening.LIVE_PROMPT_SET,
    id="screening-test",
    triage=replace(
        screening.LIVE_PROMPT_SET.triage,
        model="claude-triage-candidate",
        system="Candidate triage. Rule: {rule}",
    ),
    eligibility=replace(
        screening.LIVE_PROMPT_SET.eligibility,
        model="claude-eligibility-candidate",
        system="Candidate eligibility. Rule: {rule}",
    ),
)


def test_screen_sends_the_given_prompt_set_and_names_it_in_the_ledger() -> None:
    model = RecordingModel({"decision": "pass", "reason": "Fine."})
    window = DateRange(date(2026, 12, 1), date(2026, 12, 2))

    [entry] = screening.screen((RECORD,), "RCTs only", model, TODAY, window, prompt_set=CANDIDATE)

    triage, eligibility = model.requests
    assert (triage.model, triage.system) == (
        "claude-triage-candidate",
        "Candidate triage. Rule: RCTs only",
    )
    assert (eligibility.model, eligibility.system) == (
        "claude-eligibility-candidate",
        "Candidate eligibility. Rule: RCTs only",
    )
    assert entry.pipeline_version == CANDIDATE.version.label


def test_screen_without_a_prompt_set_sends_the_live_one() -> None:
    model = RecordingModel({"decision": "pass", "reason": "Fine."})
    window = DateRange(date(2026, 12, 1), date(2026, 12, 2))

    [entry] = screening.screen((RECORD,), "RCTs only", model, TODAY, window)

    assert model.requests[0] == screening.LIVE_PROMPT_SET.triage_request(RECORD, "RCTs only")
    assert entry.pipeline_version == screening.SCREENING_VERSION.label


def test_extract_sends_the_given_prompt_set_and_names_it_in_the_study() -> None:
    definition = LivingMetaAnalysisDefinition(
        id="lma",
        title="Test network",
        condition="Test condition",
        analysis=FrequentistAnalysis(effects="common"),
        reference_treatment="vehicle",
        treatments=(Treatment("vehicle", "Vehicle"), Treatment("cream", "Cream 1%")),
        outcomes=(Outcome("clear", "Clear skin", "binary", "OR", "higher"),),
    )
    record = ScreenedRecord("pubmed:7", "pubmed", "A trial", date(2026, 12, 1), "7", None, ())
    source = SourceText("abstract", "pubmed:7", "Abstract.")
    candidate = replace(
        extraction.LIVE_PROMPT_SET,
        id="extraction-test",
        model="claude-extraction-candidate",
        system=lambda d: f"Candidate extraction for {d.title}.",
    )
    model = RecordingModel(
        {
            "study_label": "TRIAL-7",
            "design": {"kind": "parallel", "mean_cluster_size": None, "icc": None},
            "outcomes": [],
            "outcome_mismatches": [],
            "reported_without_numbers": [],
            "unmapped_arms": [],
        }
    )

    found = extraction.extract(record, source, definition, model, TODAY, prompt_set=candidate)

    [request] = model.requests
    assert request.model == "claude-extraction-candidate"
    assert request.system == "Candidate extraction for Test network."
    assert request.output_schema == extraction.LIVE_PROMPT_SET.schema(definition)
    assert found.study.extraction is not None
    assert (
        found.study.extraction.pipeline_version == "extraction-test (claude-extraction-candidate)"
    )


# The lock: a released set can't change; a new set can be added


@dataclass(frozen=True)
class FakeSet:
    id: str
    text: str

    def fingerprint(self) -> str:
        return f"hash of {self.text}"


def _registry(*sets: FakeSet, locked: Mapping[str, str], live: str) -> PromptRegistry[FakeSet]:
    by_id = {s.id: s for s in sets}
    return PromptRegistry(sets=by_id, locked=locked, live=by_id[live])


def test_editing_a_locked_set_breaks_the_lock() -> None:
    registry = _registry(FakeSet("s-1", "edited"), locked={"s-1": "hash of original"}, live="s-1")

    [problem] = registry.problems()
    assert "s-1 is locked but has changed" in problem
    assert not registry.is_locked(registry.live)


def test_adding_a_new_set_keeps_the_lock() -> None:
    registry = _registry(
        FakeSet("s-1", "original"),
        FakeSet("s-2", "candidate"),
        locked={"s-1": "hash of original"},
        live="s-1",
    )

    assert registry.problems() == ()
    assert not registry.is_locked(registry.get("s-2"))


def test_removing_a_locked_set_or_running_an_unlocked_one_live_breaks_the_lock() -> None:
    registry = _registry(
        FakeSet("s-2", "candidate"), locked={"s-1": "hash of original"}, live="s-2"
    )

    assert registry.problems() == (
        "s-1 is locked but no longer exists.",
        "The live set s-2 is not locked.",
    )
