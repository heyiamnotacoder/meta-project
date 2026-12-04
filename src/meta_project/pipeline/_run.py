"""One daily run over every Living Meta-analysis, and what happens when it can't finish."""

import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from meta_project import search
from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueRef, IssueTracker
from meta_project.llm import LlmClient, SpendingCapReached
from meta_project.pipeline._daily_update import daily_update
from meta_project.retrieval import Retriever

FAILURE_TITLE = "Daily run failed"


@dataclass(frozen=True)
class RunReport:
    screened: Mapping[str, int]
    """Records screened, for each Living Meta-analysis that finished."""
    published: Mapping[str, str]
    """The version each Living Meta-analysis published, if it included a study."""
    waiting: Mapping[str, str]
    """Eligible records left for the next run (no source text, or no usable extraction),
    with why."""
    failures: Mapping[str, str]
    """The traceback of each Living Meta-analysis that failed."""
    issues: tuple[IssueRef, ...]
    """What was raised for a human: the failures, then the cap stop. Empty if the run
    finished."""


def run_daily_update(
    store: EvidenceStore,
    today: date,
    sources: Mapping[str, search.SearchSource],
    retriever: Retriever,
    llm: LlmClient,
    issues: IssueTracker,
    run_url: str | None = None,
) -> RunReport:
    """Update each Living Meta-analysis in turn, one at a time (ADR-0003): search, screen,
    then include its eligible records as a new dated version (ADR-0009).

    Any failure stops only that Living Meta-analysis, and the run goes on. Reaching the
    spending cap stops the whole run. Each kind of problem raises one issue: one listing
    every failure, and one for the cap. What a Living Meta-analysis screened before it
    stopped is already in its ledger, and an update is written only once complete, so the
    next run picks up the missed days and waiting records on its own (ADR-0005, ADR-0006, ADR-0009).
    """
    screened: dict[str, int] = {}
    published: dict[str, str] = {}
    waiting: dict[str, str] = {}
    failures: dict[str, str] = {}
    cap_stop: SpendingCapReached | None = None
    for living_meta_analysis_id in store.living_meta_analysis_ids():
        try:
            update = daily_update(store, living_meta_analysis_id, today, sources, retriever, llm)
            screened[living_meta_analysis_id] = update.screened
            if update.version is not None:
                published[living_meta_analysis_id] = update.version
            waiting.update(update.waiting)
        except SpendingCapReached as stop:
            cap_stop = stop
            break
        except Exception as error:
            failures[living_meta_analysis_id] = "".join(traceback.format_exception(error))
    raised = []
    if failures:
        raised.append(issues.open(_failure_issue(today, failures, run_url)))
    if cap_stop is not None:
        raised.append(issues.open(_cap_issue(cap_stop, run_url)))
    return RunReport(screened, published, waiting, failures, tuple(raised))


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
