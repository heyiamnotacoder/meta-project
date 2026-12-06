"""One daily run over every Living Meta-analysis, and what happens when it can't finish."""

import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from meta_project import search
from meta_project.evidence import EvidenceStore
from meta_project.issues import Issue, IssueRef, IssueTracker
from meta_project.llm import LlmCallsExhausted, LlmClient, SpendingCapReached, UsageLimitReached
from meta_project.pipeline._daily_run import daily_run
from meta_project.retrieval import Retriever

FAILURE_TITLE = "Daily run failed"
USAGE_LIMIT_TITLE = "Claude usage limit reached"


@dataclass(frozen=True)
class RunReport:
    screened: Mapping[str, int]
    """Records screened, for each Living Meta-analysis that finished."""
    published: Mapping[str, str]
    """The version each Living Meta-analysis published, if it included a study."""
    waiting: Mapping[str, str]
    """Eligible records left for the next run (no source text, a failing source, no usable
    extraction, or a clash with an Included Study), with why."""
    failures: Mapping[str, str]
    """The traceback of each Living Meta-analysis that failed."""
    issues: tuple[IssueRef, ...]
    """What was raised for a human: the failures, then the stop (the spending cap or the
    subscription's usage limit). Empty if the run finished."""
    not_live: Mapping[str, tuple[str, ...]]
    """Each Living Meta-analysis not searched because it is not live yet, with what still
    stands before its first daily run (ADR-0016)."""


def run_daily_update(
    store: EvidenceStore,
    today: date,
    sources: Mapping[str, search.SearchSource],
    retriever: Retriever,
    llm: LlmClient,
    issues: IssueTracker,
    notices: search.NoticeSource,
    run_url: str | None = None,
) -> RunReport:
    """Run the daily run of each live Living Meta-analysis in turn, one at a time (ADR-0003):
    the Maintainer's decisions on Escalations, the search and screening, the retraction
    check, an issue for each new Escalation, then the inclusion of eligible records as a
    new dated version (`daily_run`, ADR-0011). One that is not live yet is not touched
    (ADR-0016).

    Any failure stops only that Living Meta-analysis, and the run goes on. Running out of
    model calls (the spending cap, or the Claude subscription's usage limit, ADR-0020)
    stops the whole run. Each kind of problem raises one issue: one listing every failure,
    and one for the stop. What a Living Meta-analysis screened before it
    stopped is already in its ledger, and an update is written only once complete, so the
    next run picks up the missed days and waiting records on its own (ADR-0005, 0006, 0011).
    """
    screened: dict[str, int] = {}
    published: dict[str, str] = {}
    waiting: dict[str, str] = {}
    failures: dict[str, str] = {}
    not_live: dict[str, tuple[str, ...]] = {}
    stop: LlmCallsExhausted | None = None
    for living_meta_analysis_id in store.living_meta_analysis_ids():
        try:
            blockers = store.load(living_meta_analysis_id).go_live_blockers
            if blockers:
                not_live[living_meta_analysis_id] = blockers
                continue
            run = daily_run(
                store, living_meta_analysis_id, today, sources, llm, issues, notices, retriever
            )
            screened[living_meta_analysis_id] = run.screened
            if run.version is not None:
                published[living_meta_analysis_id] = run.version
            waiting.update(run.waiting)
        except LlmCallsExhausted as exhausted:
            stop = exhausted
            break
        except Exception as error:
            failures[living_meta_analysis_id] = "".join(traceback.format_exception(error))
    raised = []
    if failures:
        raised.append(issues.open(_failure_issue(today, failures, run_url)))
    if stop is not None:
        raised.append(issues.open(_stop_issue(stop, run_url)))
    return RunReport(screened, published, waiting, failures, tuple(raised), not_live)


def _stop_issue(stop: LlmCallsExhausted, run_url: str | None) -> Issue:
    if isinstance(stop, SpendingCapReached):
        return _cap_issue(stop, run_url)
    if isinstance(stop, UsageLimitReached):
        return _usage_limit_issue(stop, run_url)
    raise TypeError(f"no issue for {type(stop).__name__}") from stop


def _usage_limit_issue(stop: UsageLimitReached, run_url: str | None) -> Issue:
    body = (
        "The daily run stopped because the Claude subscription it runs on has used up its "
        f"usage limit (ADR-0020). Claude Code said:\n\n> {stop}\n\n"
        "The limit resets on its own, and the next run catches up on what this one missed. "
        "Your own Claude use counts against the same limit."
    )
    return Issue(USAGE_LIMIT_TITLE, _with_run(body, run_url))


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
