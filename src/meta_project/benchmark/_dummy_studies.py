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
from meta_project.benchmark._rules import DecisionRule
from meta_project.evidence import (
    DUMMY_SOURCE,
    EligibilityDecision,
    EvidenceState,
    EvidenceStore,
)
from meta_project.llm import LlmClient
from meta_project.search import Record, SearchWindow

DUMMY_STUDY_EVIDENCE = Path(__file__).resolve().parents[3] / "benchmark" / "dummy-studies"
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
        entry = next((e for e in state.screening_ledger if e.record.id == record_id), None)
        if entry is None:
            return Observation(False, "not screened", "The record never reached screening.")
        judgement = entry.eligibility or entry.triage
        return Observation(
            entry.final_decision == self.decision, entry.final_decision, judgement.reason
        )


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
    living_meta_analysis: str = "benchmark-systemic-ad"
    """The benchmark Living Meta-analysis it runs through, in `DUMMY_STUDY_EVIDENCE`."""


@dataclass(frozen=True)
class DummyStudyResult:
    study: DummyStudy
    passed: bool
    observed: str
    detail: str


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
    with TemporaryDirectory(prefix="meta-project-dummy-study-") as scratch:
        store = templates.copy(lma, Path(scratch))
        definition = store.load(lma).definition
        if definition.purpose != "benchmark" or definition.search is None:
            # Checked before any model is paid for; the evidence store would refuse anyway.
            raise BenchmarkError(f"{lma} is not a searched benchmark Living Meta-analysis")
        found_on = definition.search.seed_last_search + timedelta(days=1)
        record = Record(
            source=DUMMY_SOURCE,
            native_id=study.id,
            title=study.title,
            abstract=study.abstract,
            entry_date=found_on,
            registry_ids=study.registry_ids,
        )
        pipeline.daily_search(
            store,
            lma,
            today=found_on + timedelta(days=1),
            sources={DUMMY_SOURCE: _Finds(record)},
            llm=llm,
        )
        observation = study.expected.observe(store.load(lma), record.id)
    return DummyStudyResult(study, observation.passed, observation.observed, observation.detail)


@dataclass(frozen=True)
class _Finds:
    """A search source that finds one record, on its entry date."""

    record: Record

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        return [self.record] if window.start <= self.record.entry_date <= window.end else []
