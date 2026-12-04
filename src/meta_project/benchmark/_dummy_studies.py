"""Dummy Studies: synthetic trial records, each testing one decision rule, run through
Seam 1 and scored against a known correct outcome (spec #1, story 70; ticket #21).

Each Dummy Study runs alone, in a scratch copy of a benchmark Living Meta-analysis
(`benchmark/dummy-studies/`), through the real pipeline: a search source that finds only
that study, then the real daily update with whatever models `llm` is. What the run leaves
in the scratch evidence store is the observation its `Expectation` scores.

A Dummy Study never enters a real Living Meta-analysis: its record comes from the reserved
`dummy` source, which the evidence store refuses everywhere but a benchmark one, and the
scratch copy is deleted after the run.

Adding a rule's Dummy Study when its stage is built (see `_rules.RULES`): write a new
`Expectation` that reads the stage's output from the evidence state, and add the study to
`_catalogue.DUMMY_STUDIES`. If the stage needs more than the record (full text, starting
Included Studies), add that to `DummyStudy` and to the scratch store it starts from.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from meta_project import pipeline
from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._rules import DecisionRule
from meta_project.evidence import (
    DUMMY_SOURCE,
    EligibilityDecision,
    EscalationTrigger,
    EvidenceState,
    EvidenceStore,
    ExclusionRule,
    LedgerEntry,
    RecordKind,
)
from meta_project.llm import LlmClient, LlmError, LlmReply, LlmRequest
from meta_project.search import Record, SearchWindow

DUMMY_STUDY_EVIDENCE = REPO_ROOT / "benchmark" / "dummy-studies"
"""Benchmark Living Meta-analyses that Dummy Studies start from, one folder each."""


@dataclass(frozen=True)
class Observation:
    passed: bool
    observed: str
    """What happened, in the same terms as `Expectation.expected`."""
    detail: str
    """Why, as the pipeline recorded it (such as the model's reason)."""


class Expectation(Protocol):
    """The known correct outcome of a Dummy Study, and how to read it off the run."""

    @property
    def expected(self) -> str: ...

    def observe(self, state: EvidenceState, record_id: str) -> Observation:
        """Score the evidence state the run left behind."""
        ...


@dataclass(frozen=True)
class ScreenedAs:
    """Screening ends in `decision`. `uncertain` is the study held for a human."""

    decision: EligibilityDecision

    @property
    def expected(self) -> str:
        return self.decision

    def observe(self, state: EvidenceState, record_id: str) -> Observation:
        entry = _ledger_entry(state, record_id)
        if entry is None:
            return Observation(False, "not screened", "The record never reached screening.")
        return Observation(
            entry.final_decision == self.decision, entry.final_decision, _reason(entry)
        )


@dataclass(frozen=True)
class ExcludedByRule:
    """A fixed rule excludes the record before any model sees it."""

    rule: ExclusionRule

    @property
    def expected(self) -> str:
        return f"excluded by rule: {self.rule}"

    def observe(self, state: EvidenceState, record_id: str) -> Observation:
        entry = _ledger_entry(state, record_id)
        if entry is None:
            return Observation(False, "not screened", "The record never reached screening.")
        if entry.rule_exclusion is None:
            return Observation(False, f"{entry.final_decision} by the models", _reason(entry))
        observed = f"excluded by rule: {entry.rule_exclusion.rule}"
        return Observation(entry.rule_exclusion.rule == self.rule, observed, _reason(entry))


@dataclass(frozen=True)
class HeldForHuman:
    """An Escalation with `trigger` is raised on the record, which is held from every
    Outcome until the Maintainer decides."""

    trigger: EscalationTrigger

    @property
    def expected(self) -> str:
        return f"held: {self.trigger}"

    def observe(self, state: EvidenceState, record_id: str) -> Observation:
        raised = [e for e in state.escalations if e.subject == record_id and e.is_open]
        held = next((e for e in raised if e.trigger == self.trigger), None)
        if held is not None:
            return Observation(True, f"held: {held.trigger}", held.evidence_seen)
        if raised:
            triggers = ", ".join(e.trigger for e in raised)
            return Observation(False, f"held: {triggers}", raised[0].evidence_seen)
        entry = _ledger_entry(state, record_id)
        if entry is None:
            return Observation(False, "not screened", "The record never reached screening.")
        return Observation(False, f"not held ({entry.final_decision})", _reason(entry))


def _ledger_entry(state: EvidenceState, record_id: str) -> LedgerEntry | None:
    return next((e for e in state.screening_ledger if e.record.id == record_id), None)


def _reason(entry: LedgerEntry) -> str:
    """The reason given by whatever made the final decision."""
    decided_by = entry.eligibility or entry.triage or entry.rule_exclusion
    return "" if decided_by is None else decided_by.reason


@dataclass(frozen=True)
class DummyStudy:
    id: str
    """Unique slug. The record's id is `dummy:<id>`."""
    rule: DecisionRule
    summary: str
    """What makes this study test its rule, for the report."""
    title: str
    abstract: str
    expected: Expectation
    registry_ids: tuple[str, ...] = ()
    kind: RecordKind = "journal_article"
    """What the record is, as the search source would report it."""
    living_meta_analysis: str = "benchmark-systemic-ad"
    """The benchmark Living Meta-analysis it runs through, in `DUMMY_STUDY_EVIDENCE`."""


@dataclass(frozen=True)
class DummyStudyResult:
    study: DummyStudy
    observation: Observation


def run_dummy_studies(
    studies: Sequence[DummyStudy],
    llm: LlmClient,
    evidence_root: Path = DUMMY_STUDY_EVIDENCE,
) -> tuple[DummyStudyResult, ...]:
    """Run each Dummy Study through Seam 1 on its own scratch store, and score it."""
    templates = EvidenceStore(evidence_root)
    return tuple(_run(templates, study, llm) for study in studies)


def _run(templates: EvidenceStore, study: DummyStudy, llm: LlmClient) -> DummyStudyResult:
    lma = study.living_meta_analysis
    watched = _Watched(llm)
    with TemporaryDirectory(prefix="meta-project-dummy-study-") as scratch:
        store = templates.copy(lma, Path(scratch))
        definition = store.load(lma).definition
        search = definition.search
        if (
            definition.purpose != "benchmark"
            or search is None
            or DUMMY_SOURCE not in search.queries
        ):
            # Checked before any model is paid for; the evidence store would refuse anyway.
            raise BenchmarkError(
                f"{lma} is not a benchmark Living Meta-analysis searching the "
                f"{DUMMY_SOURCE!r} source"
            )
        found_on = search.seed_last_search + timedelta(days=1)
        record = Record(
            source=DUMMY_SOURCE,
            native_id=study.id,
            title=study.title,
            abstract=study.abstract,
            entry_date=found_on,
            registry_ids=study.registry_ids,
            kind=study.kind,
        )
        pipeline.daily_search(
            store,
            lma,
            today=found_on + timedelta(days=1),
            sources={DUMMY_SOURCE: _Finds(record)},
            llm=watched,
        )
        observation = study.expected.observe(store.load(lma), record.id)
    if watched.failures:
        # The pipeline falls back safely when a model gives no usable answer (screening holds
        # the record), but that fallback is not the model handling the rule.
        observation = Observation(False, "no usable model answer", "; ".join(watched.failures))
    return DummyStudyResult(study, observation)


class _Watched:
    """Passes each call on, and notes every call the model gave no usable answer to."""

    def __init__(self, llm: LlmClient) -> None:
        self._llm = llm
        self.failures: list[str] = []

    def complete_json(self, request: LlmRequest) -> LlmReply:
        try:
            return self._llm.complete_json(request)
        except LlmError as error:
            self.failures.append(str(error))
            raise


@dataclass(frozen=True)
class _Finds:
    """A search source that finds one record, on its entry date."""

    record: Record

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        return [self.record] if window.start <= self.record.entry_date <= window.end else []
