"""Run the real daily search blind on a past window, then score it (ADR-0008)."""

import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

from meta_project import pipeline, screening, search
from meta_project.benchmark._back_test_set import BackTestSet, BenchmarkError
from meta_project.benchmark._scoring import ScreeningScore, score_screening
from meta_project.evidence import (
    Escalation,
    EvidenceState,
    EvidenceStore,
    LedgerEntry,
    LivingMetaAnalysisDefinition,
)
from meta_project.llm import LlmClient


@dataclass(frozen=True)
class BackTestResult:
    back_test: BackTestSet
    definition: LivingMetaAnalysisDefinition
    """The real definition the back-test ran under (before it was made blind)."""
    pipeline_version: screening.PipelineVersion
    ran_on: date
    ledger: tuple[LedgerEntry, ...]
    """What the blind run screened. Never written to the evidence store."""
    score: ScreeningScore


def run_back_test(
    store: EvidenceStore,
    back_test: BackTestSet,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
    ran_on: date,
) -> BackTestResult:
    """Run `pipeline.daily_search` as if today were the Seed's last search and the Seed had
    been searched only up to the back-test's as-of date, then score what it screened."""
    real = store.load(back_test.living_meta_analysis_id)
    blind = _BlindStore(real, back_test)
    pipeline.daily_search(
        blind,
        back_test.living_meta_analysis_id,
        today=back_test.through,
        sources=sources,
        llm=llm,
        # The daily run spreads a backlog over several days; a back-test is one sitting.
        max_records=sys.maxsize,
    )
    return BackTestResult(
        back_test=back_test,
        definition=real.definition,
        pipeline_version=screening.PIPELINE_VERSION,
        ran_on=ran_on,
        ledger=blind.ledger,
        score=score_screening(blind.ledger, back_test),
    )


class _BlindStore:
    """An in-memory copy of a Living Meta-analysis as of the back-test's as-of date: its real
    eligibility rule and queries, a Search Strategy starting at the as-of date, no Included
    Studies and an empty Screening Ledger. Nothing it receives reaches the evidence store."""

    def __init__(self, real: EvidenceState, back_test: BackTestSet) -> None:
        strategy = real.definition.search
        if strategy is None or real.definition.eligibility_rule is None:
            raise BenchmarkError(
                f"{back_test.living_meta_analysis_id} has no Search Strategy or eligibility "
                "rule to back-test"
            )
        self._id = back_test.living_meta_analysis_id
        # The daily search starts where the Seed stopped searching; making that the as-of
        # date is what makes the copy blind to everything after it.
        self._definition = replace(
            real.definition, search=replace(strategy, seed_last_search=back_test.as_of)
        )
        self.ledger: tuple[LedgerEntry, ...] = ()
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
