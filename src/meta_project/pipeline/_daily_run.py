"""One daily run of one Living Meta-analysis: the Maintainer's decisions first, then the
search and screening, then the retraction check, then issues for any new Escalation.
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


@dataclass(frozen=True)
class DailyRun:
    """What one daily run changed."""

    resolved: tuple[Escalation, ...]
    """Escalations the Maintainer resolved since the last run; they apply from this run.
    The Update Note reports them as resolved by a human (#12)."""
    screened: int


def daily_run(
    store: EvidenceStore,
    living_meta_analysis_id: str,
    today: date,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
    tracker: IssueTracker,
    notices: search.NoticeSource,
) -> DailyRun:
    resolved = record_decisions(store, living_meta_analysis_id, tracker, today)
    try:
        screened = daily_search(store, living_meta_analysis_id, today, sources, llm)
    finally:
        # Escalations raised before a failure or a cap stop still reach the Maintainer today.
        open_issues(store, living_meta_analysis_id, tracker)
    check_publication_notices(store, living_meta_analysis_id, notices, today)
    open_issues(store, living_meta_analysis_id, tracker)
    return DailyRun(resolved=resolved, screened=screened)
