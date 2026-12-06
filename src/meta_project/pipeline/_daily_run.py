"""One daily run of one Living Meta-analysis: the Maintainer's decisions first, then the
search and screening, then the retraction check, then issues for any new Escalation, then
the inclusion of every eligible record, published with every other change since the last
version (a study held, excluded or returned by an Escalation) as one dated version
(ADR-0011), and, during a Proof of Concept, reports for the Maintainer (ADR-0021).
A failing search skips the retraction check until the next run, which catches up: a
notice, once published, stays linked to its article."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from meta_project import search
from meta_project.evidence import Escalation, EvidenceStore
from meta_project.issues import IssueTracker
from meta_project.llm import LlmClient
from meta_project.pipeline._daily_search import daily_search
from meta_project.pipeline._escalate import check_publication_notices, open_issues, record_decisions
from meta_project.pipeline._include import include_eligible
from meta_project.pipeline._proof_of_concept import report_proof_of_concept
from meta_project.retrieval import Retriever


@dataclass(frozen=True)
class DailyRun:
    """What one daily run changed."""

    resolved: tuple[Escalation, ...]
    """Escalations the Maintainer resolved since the last run; they apply from this run.
    The Update Note reports each that adds, excludes or returns a study."""
    screened: int
    """Records the search found and screened today."""
    version: str | None
    """The version this run published, or None when no study was added and no study's
    pooling changed."""
    waiting: Mapping[str, str]
    """Eligible records left waiting, by record id, with why: the next run tries again."""


def daily_run(
    store: EvidenceStore,
    living_meta_analysis_id: str,
    today: date,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
    tracker: IssueTracker,
    notices: search.NoticeSource,
    retriever: Retriever,
) -> DailyRun:
    before = store.load(living_meta_analysis_id)
    resolved = record_decisions(store, living_meta_analysis_id, tracker, today)
    try:
        screened = daily_search(store, living_meta_analysis_id, today, sources, llm)
    finally:
        # Escalations raised before a failure or a cap stop still reach the Maintainer today.
        open_issues(store, living_meta_analysis_id, tracker)
    check_publication_notices(store, living_meta_analysis_id, notices, today)
    open_issues(store, living_meta_analysis_id, tracker)
    try:
        version, waiting = include_eligible(
            store, living_meta_analysis_id, today, retriever, llm, tracker
        )
    finally:
        # Outcome definition mismatches and a held update reach the Maintainer today.
        open_issues(store, living_meta_analysis_id, tracker)
    if before.definition.registration == "proof-of-concept":
        after = store.load(living_meta_analysis_id)
        report_proof_of_concept(before, after, version, today, tracker)
    return DailyRun(resolved=resolved, screened=screened, version=version, waiting=waiting)
