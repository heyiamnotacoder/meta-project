"""Dummy Studies: synthetic trial records, each testing one decision rule, run through
Seam 1 and scored against a known correct outcome (spec #1, story 70; ticket #21).

Each Dummy Study runs alone, in a scratch copy of a benchmark Living Meta-analysis
(`benchmark/dummy-studies/`), through the real daily run with whatever models `llm` is:
a search source that finds only that study, screening, Escalations (their issues go to a
scratch tracker, never GitHub), then retrieval of the study's source text, extraction with
the design rules, and inclusion. What the run leaves in the scratch evidence store is the
observation its `Expectation` (`_expectations`) scores.

A Dummy Study never enters a real Living Meta-analysis: its record comes from the reserved
`dummy` source, which the evidence store refuses everywhere but a benchmark one, and the
scratch copy is deleted after the run.

Adding a rule's Dummy Study when its stage is built (see `_rules.RULES`): write a new
`Expectation` that reads the stage's output from the evidence state, and add the study to
`_catalogue.DUMMY_STUDIES`. If the stage needs more than the record and its source text
(starting Included Studies, say), add that to `DummyStudy` or to the scratch store it
starts from.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from meta_project import pipeline
from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._expectations import DummyStudyRun, Expectation, Observation
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._rules import DecisionRule
from meta_project.evidence import (
    DUMMY_SOURCE,
    EvidenceStore,
    RecordKind,
    ScreenedRecord,
    SourceKind,
)
from meta_project.issues import Issue, IssueComment, IssueRef
from meta_project.llm import LlmClient, LlmError, LlmReply, LlmRequest
from meta_project.retrieval import Retriever, SourceText
from meta_project.search import NoticeKind, PublicationNotice, Record, SearchWindow

DUMMY_STUDY_EVIDENCE = REPO_ROOT / "benchmark" / "dummy-studies"
"""Benchmark Living Meta-analyses that Dummy Studies start from, one folder each."""


@dataclass(frozen=True)
class DummySource:
    """The text extraction reads for a Dummy Study, as retrieval would find it."""

    kind: SourceKind
    text: str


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
    source: DummySource | None = None
    """What extraction reads once the study is eligible. None: retrieval finds no text,
    so the study stops after screening, waiting."""
    kind: RecordKind = "journal_article"
    """What the record is, as the search source would report it."""
    living_meta_analysis: str = "benchmark-systemic-ad"
    """The benchmark Living Meta-analysis it runs through, in `DUMMY_STUDY_EVIDENCE`."""
    pmid: str | None = None
    notice_after_inclusion: NoticeKind | None = None
    """A retraction or expression of concern that PubMed links to the study's article the
    day after the run that includes it, so a second daily run finds it."""

    def __post_init__(self) -> None:
        if self.notice_after_inclusion is not None and self.pmid is None:
            raise BenchmarkError(f"{self.id}: a publication notice needs the study's PMID")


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
    watched = _Watched(llm, subject=f"{DUMMY_SOURCE}:{study.id}")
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
            pmid=study.pmid,
        )
        tracker, retriever = _ScratchTracker(), Retriever([_SourceOf(study.source)])

        def run_on(day: date, notices: list[PublicationNotice]) -> pipeline.DailyRun:
            return pipeline.daily_run(
                store,
                lma,
                day,
                sources={DUMMY_SOURCE: _Finds(record)},
                llm=watched,
                tracker=tracker,
                notices=_Notices(notices),
                retriever=retriever,
            )

        today = found_on + timedelta(days=1)
        daily = run_on(today, [])
        if study.notice_after_inclusion is not None and study.pmid is not None:
            notice = PublicationNotice(
                study.pmid, study.notice_after_inclusion, f"Notice on PMID {study.pmid}."
            )
            daily = run_on(today + timedelta(days=1), [notice])
        observation = study.expected.observe(
            DummyStudyRun(store.load(lma), record.id, daily.waiting)
        )
    if watched.failures:
        # The pipeline falls back safely when a model gives no usable answer (screening holds
        # the record), but that fallback is not the model handling the rule.
        observation = Observation(False, "no usable model answer", "; ".join(watched.failures))
    return DummyStudyResult(study, observation)


class _Watched:
    """Passes each call on, and notes every call about the Dummy Study (screening and
    extraction) that the model gave no usable answer to. Other calls, such as the Update
    Note, don't decide any rule, so their failures don't fail the study."""

    def __init__(self, llm: LlmClient, subject: str) -> None:
        self._llm = llm
        self._subject = subject
        self.failures: list[str] = []

    def complete_json(self, request: LlmRequest) -> LlmReply:
        try:
            return self._llm.complete_json(request)
        except LlmError as error:
            if request.subject == self._subject:
                self.failures.append(str(error))
            raise


@dataclass(frozen=True)
class _Finds:
    """A search source that finds one record, on its entry date."""

    record: Record

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        return [self.record] if window.start <= self.record.entry_date <= window.end else []


@dataclass(frozen=True)
class _Notices:
    """The publication notices PubMed would link to articles."""

    notices: Sequence[PublicationNotice]

    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        return [n for n in self.notices if n.pmid in pmids]


@dataclass(frozen=True)
class _SourceOf:
    """Retrieval's only provider: the Dummy Study's own source text, if it has one."""

    source: DummySource | None

    def find(self, record: ScreenedRecord) -> SourceText | None:
        if self.source is None:
            return None
        return SourceText(self.source.kind, record.id, self.source.text)


class _ScratchTracker:
    """Takes the issues a run opens for its Escalations, so none reaches GitHub. No human
    ever answers them."""

    def __init__(self) -> None:
        self._numbers = count(1)

    def open(self, issue: Issue) -> IssueRef:
        number = next(self._numbers)
        return IssueRef(number, f"scratch://dummy-study-issue/{number}")

    def comments(self, number: int) -> list[IssueComment]:
        return []

    def close(self, number: int, comment: str) -> None:
        pass
