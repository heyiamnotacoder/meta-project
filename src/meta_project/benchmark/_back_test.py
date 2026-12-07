"""Run the real daily search blind on a past window, extract each Seed-included study it
keeps, and score both against the Seed (ADR-0008)."""

import sys
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

from meta_project import extraction, pipeline, search
from meta_project.benchmark._back_test_set import BackTestSet, BenchmarkError
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._extraction_agreement import (
    ExtractionAgreementScore,
    ExtractionPair,
    score_extraction,
)
from meta_project.benchmark._rob_agreement import RobAgreementScore, RobPair, score_rob_agreement
from meta_project.benchmark._scoring import ScreeningScore, match_records, score_screening
from meta_project.evidence import (
    Escalation,
    EvidenceState,
    EvidenceStore,
    IncludedStudy,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
    SearchStrategy,
)
from meta_project.llm import LlmClient, LlmError
from meta_project.retrieval import NoSourceTextError, RetrievalError, Retriever

_NOT_EXTRACTED = (NoSourceTextError, RetrievalError, search.SourceError, LlmError)
"""Failures that would leave a record waiting in the daily run: here the study is listed as
not extracted, and the back-test goes on. A spending-cap stop is not one of them."""


@dataclass(frozen=True)
class NotExtracted:
    study: str
    record: str
    reason: str


@dataclass(frozen=True)
class BackTestResult:
    back_test: BackTestSet
    definition: LivingMetaAnalysisDefinition
    """The real definition the back-test ran under (before it was made blind)."""
    queries: Mapping[str, str]
    """The search queries it ran, by source."""
    pipeline_version: pipeline.PipelineVersion
    ran_on: date
    ledger: tuple[LedgerEntry, ...]
    """What the blind run screened. Never written to the evidence store."""
    score: ScreeningScore
    extraction: ExtractionAgreementScore
    not_extracted: tuple[NotExtracted, ...]
    """Kept Seed-included studies the pipeline found no usable source text or answer for."""
    rob: RobAgreementScore
    """RoB 2 agreement on each extracted Outcome that both the Seed and the pipeline judged."""


def run_back_test(
    store: EvidenceStore,
    back_test: BackTestSet,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
    retriever: Retriever,
    ran_on: date,
    checkpoint: Checkpoint | None = None,
) -> BackTestResult:
    """Run `pipeline.daily_search` as if today were the Seed's last search and the Seed had
    been searched only up to the back-test's as-of date, then extract each Seed-included
    study it kept whose Seed data is in the evidence store, and score both.

    With a `checkpoint`, the records screened are saved there after each search window, and
    a run that finds it carries on from it, as the daily run carries on from its ledger: a
    run stopped by the plan's usage limit or the Spending Cap loses only the window it was
    in. Extraction (a few calls) is not checkpointed and is redone."""
    real = store.load(back_test.living_meta_analysis_id)
    seed_data = _seed_data(real, back_test)
    blind = _BlindStore(real, back_test, searched=sources.keys(), checkpoint=checkpoint)
    pipeline.daily_search(
        blind,
        back_test.living_meta_analysis_id,
        today=back_test.through,
        sources=sources,
        llm=llm,
        # The daily run spreads a backlog over several days; a back-test is one sitting.
        max_records=sys.maxsize,
    )
    pairs, not_extracted = _extract_kept_studies(
        blind, back_test, seed_data, retriever, llm, back_test.through
    )
    return BackTestResult(
        back_test=back_test,
        definition=real.definition,
        queries=blind.queries,
        pipeline_version=pipeline.PIPELINE_VERSION,
        ran_on=ran_on,
        ledger=blind.ledger,
        score=score_screening(blind.ledger, back_test),
        extraction=score_extraction(pairs),
        not_extracted=tuple(not_extracted),
        rob=score_rob_agreement(_rob_pairs(pairs)),
    )


def _seed_data(real: EvidenceState, back_test: BackTestSet) -> dict[str, IncludedStudy]:
    """The Seed's own data for each included study that names it, by the study's label."""
    studies = {study.id: study for study in real.studies}
    found = {}
    for seed_study in back_test.studies:
        if seed_study.evidence_study is None:
            continue
        if seed_study.evidence_study not in studies:
            raise BenchmarkError(
                f"{seed_study.label}: {back_test.living_meta_analysis_id} has no study "
                f"{seed_study.evidence_study!r}"
            )
        found[seed_study.label] = studies[seed_study.evidence_study]
    return found


_JOINT_REPORT = (
    "Only a joint report of several trials was included, and extraction gives one study per record."
)


def _extract_kept_studies(
    blind: "_BlindStore",
    back_test: BackTestSet,
    seed_data: Mapping[str, IncludedStudy],
    retriever: Retriever,
    llm: LlmClient,
    today: date,
) -> tuple[list[ExtractionPair], list[NotExtracted]]:
    """Extract each study from the first of its records the pipeline included, as the daily
    run would. Records held for a human ("uncertain") are not extracted until a human decides,
    so they aren't here either."""
    by_study, _ = match_records(blind.ledger, back_test)
    trials_reported = Counter(e.record.id for entries in by_study.values() for e in entries)
    definition = blind.load(back_test.living_meta_analysis_id).definition
    pairs, not_extracted = [], []
    for label, seed in seed_data.items():
        included = [e for e in by_study.get(label, ()) if e.final_decision == "include"]
        if not included:
            continue  # Lost at screening: already a screening disagreement.
        # Extraction gives one study per record, so a joint report of several trials can't
        # be scored against one trial's Seed data: use a report of this trial alone.
        entry = next((e for e in included if trials_reported[e.record.id] == 1), None)
        if entry is None:
            not_extracted.append(NotExtracted(label, included[0].record.id, _JOINT_REPORT))
            continue
        try:
            source = retriever.retrieve(entry.record)
            found = extraction.extract(entry.record, source, definition, llm, today)
        except _NOT_EXTRACTED as error:
            not_extracted.append(NotExtracted(label, entry.record.id, str(error)))
            continue
        held = {m.outcome: f"Held for the Maintainer: {m.why}" for m in found.mismatches}
        pairs.append(ExtractionPair(label, entry.record.id, seed, found.study, held))
    return pairs, not_extracted


def _rob_pairs(pairs: Sequence[ExtractionPair]) -> list[RobPair]:
    return [
        RobPair(pair.study, outcome, pair.reference.rob2[outcome], pair.pipeline.rob2[outcome])
        for pair in pairs
        for outcome in pair.reference.rob2
        if outcome in pair.pipeline.rob2
    ]


class _BlindStore:
    """An in-memory copy of a Living Meta-analysis as of the back-test's as-of date: its real
    eligibility rule and queries (or the back-test set's, before it has a Search Strategy), a
    Search Strategy starting at the as-of date, no Included Studies and an empty Screening
    Ledger. Nothing it receives reaches the evidence store."""

    def __init__(
        self,
        real: EvidenceState,
        back_test: BackTestSet,
        searched: Collection[str],
        checkpoint: Checkpoint | None = None,
    ) -> None:
        self._id = back_test.living_meta_analysis_id
        self.queries = _queries(real.definition, back_test, searched)
        if real.definition.eligibility_rule is None:
            raise BenchmarkError(f"{self._id} has no eligibility rule to back-test")
        # The daily search starts where the Seed stopped searching; making that the as-of
        # date is what makes the copy blind to everything after it.
        self._definition = replace(
            real.definition,
            search=SearchStrategy(seed_last_search=back_test.as_of, queries=self.queries),
        )
        self._checkpoint = checkpoint
        self.ledger: tuple[LedgerEntry, ...] = ()
        if checkpoint is not None:
            self.ledger = checkpoint.resume(
                {
                    "livingMetaAnalysis": self._id,
                    "asOf": back_test.as_of.isoformat(),
                    "through": back_test.through.isoformat(),
                    "queries": dict(self.queries),
                    "eligibilityRule": real.definition.eligibility_rule,
                    "screeningVersion": pipeline.PIPELINE_VERSION.screening.label,
                }
            )
        self.escalations: tuple[Escalation, ...] = ()

    def load(self, living_meta_analysis_id: str) -> EvidenceState:
        self._check(living_meta_analysis_id)
        return EvidenceState(
            self._definition,
            studies=(),
            screening_ledger=self.ledger,
            escalations=self.escalations,
        )

    def append_to_screening_ledger(
        self, living_meta_analysis_id: str, entries: Sequence[LedgerEntry]
    ) -> None:
        self._check(living_meta_analysis_id)
        if self._checkpoint is not None:
            self._checkpoint.append(entries)
        self.ledger = (*self.ledger, *entries)

    def add_escalations(
        self, living_meta_analysis_id: str, escalations: Sequence[Escalation]
    ) -> None:
        """Kept in memory only: a back-test raises no issue and is scored on the ledger."""
        self._check(living_meta_analysis_id)
        self.escalations = (*self.escalations, *escalations)

    def _check(self, living_meta_analysis_id: str) -> None:
        if living_meta_analysis_id != self._id:
            raise BenchmarkError(f"the blind copy holds {self._id}, not {living_meta_analysis_id}")


def _queries(
    definition: LivingMetaAnalysisDefinition, back_test: BackTestSet, searched: Collection[str]
) -> Mapping[str, str]:
    """The Living Meta-analysis's own Search Strategy, for the sources the back-test
    searches (PubMed alone: ADR-0008); the back-test set's queries only before it has one,
    so a back-test never runs a search the daily run wouldn't."""
    if definition.search is not None:
        if back_test.queries is not None:
            raise BenchmarkError(
                f"{definition.id} has a Search Strategy, so the back-test set may not give "
                "its own queries"
            )
        queries = {k: v for k, v in definition.search.queries.items() if k in searched}
        if not queries:
            raise BenchmarkError(
                f"{definition.id}'s Search Strategy has no query for {sorted(searched)}"
            )
        return queries
    if back_test.queries is None:
        raise BenchmarkError(
            f"{definition.id} has no Search Strategy yet, so the back-test set must give queries"
        )
    return back_test.queries
