"""One daily run over every Living Meta-analysis, and what happens when it can't finish."""

import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from meta_project import search
from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueRef, IssueTracker
from meta_project.llm import LlmClient, SpendingCapReached
from meta_project.pipeline._daily_search import daily_search

FAILURE_TITLE = "Daily run failed"


@dataclass(frozen=True)
class RunReport:
    screened: Mapping[str, int]
    """Records screened, for each Living Meta-analysis that finished."""
    issue: IssueRef | None
    """The issue raised because the run didn't finish, if it didn't."""


def run_daily_search(
    store: EvidenceStore,
    today: date,
    sources: Mapping[str, search.SearchSource],
    llm: LlmClient,
    issues: IssueTracker,
    run_url: str | None = None,
) -> RunReport:
    """Search and screen each Living Meta-analysis in turn, one at a time (ADR-0003).

    Reaching the spending cap stops the whole run and raises one issue. Any other failure
    stops only that Living Meta-analysis; the run goes on, and raises one issue at the end
    listing every failure. What a failed Living Meta-analysis finished is already in its
    ledger, so the next run picks up the missed days on its own (ADR-0005, ADR-0006).
    """
    screened: dict[str, int] = {}
    failures: dict[str, str] = {}
    for living_meta_analysis_id in store.living_meta_analysis_ids():
        try:
            screened[living_meta_analysis_id] = daily_search(
                store, living_meta_analysis_id, today, sources, llm
            )
        except SpendingCapReached as stop:
            return RunReport(screened, issues.open(_cap_issue(stop, run_url)))
        except Exception as error:
            failures[living_meta_analysis_id] = "".join(traceback.format_exception(error))
    if failures:
        return RunReport(screened, issues.open(_failure_issue(today, failures, run_url)))
    return RunReport(screened, None)


def _cap_issue(stop: SpendingCapReached, run_url: str | None) -> Issue:
    body = (
        f"The daily run stopped before an LLM call, because it could take this month's spend "
        f"over the cap.\n\n- Spent in {stop.month}: ${stop.spent:.2f}\n- Cap: ${stop.cap:.2f}\n"
        f"- The next call could have cost up to: ${stop.next_call:.2f}\n\n"
        "Runs resume on their own next month and catch up on the days missed. To resume "
        "sooner, raise the `LLM_MONTHLY_CAP_USD` repository variable."
    )
    return Issue(f"LLM spending cap reached for {stop.month}", _with_run(body, run_url))


def _failure_issue(today: date, failures: Mapping[str, str], run_url: str | None) -> Issue:
    sections = "\n\n".join(
        f"### {living_meta_analysis_id}\n\n```\n{trace.strip()}\n```"
        for living_meta_analysis_id, trace in failures.items()
    )
    body = (
        f"The daily run of {today.isoformat()} failed for {len(failures)} Living "
        f"Meta-analysis(es). The next successful run covers the missed days on its own.\n\n"
        f"{sections}"
    )
    return Issue(FAILURE_TITLE, _with_run(body, run_url))


def _with_run(body: str, run_url: str | None) -> str:
    return f"{body}\n\nRun: {run_url}" if run_url else body
