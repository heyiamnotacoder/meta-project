"""The Escalation steps of a daily run (#17): record the Maintainer's decisions, check the
Included Studies for retractions, and open an issue for each new Escalation."""

from dataclasses import replace
from datetime import date

from meta_project import escalations
from meta_project.evidence import Escalation, EvidenceStore
from meta_project.issues import IssueTracker
from meta_project.search import NoticeSource


def record_decisions(
    store: EvidenceStore, living_meta_analysis_id: str, tracker: IssueTracker, today: date
) -> tuple[Escalation, ...]:
    """Record each decision the Maintainer has made on an open Escalation's issue, and close
    the issue. Escalations that share an issue share its decision. Returns the Escalations
    resolved, which apply from this run on."""
    by_issue: dict[int, list[Escalation]] = {}
    for escalation in store.load(living_meta_analysis_id).escalations:
        if escalation.is_open and escalation.issue is not None:
            by_issue.setdefault(escalation.issue, []).append(escalation)
    resolved = []
    for issue, waiting in by_issue.items():
        # The Escalations sharing an issue share a trigger, so any of them reads it.
        resolution = escalations.read_decision(waiting[0], tracker.comments(issue), today)
        if resolution is None:
            continue
        done = [replace(escalation, resolution=resolution) for escalation in waiting]
        # Closed first: if saving then fails, the next run reads the same decision from
        # the closed issue and tries again, instead of leaving the issue open for good.
        tracker.close(issue, escalations.closing_comment(done[0]))
        for escalation in done:
            store.update_escalation(living_meta_analysis_id, escalation)
        resolved += done
    return tuple(resolved)


def check_publication_notices(
    store: EvidenceStore, living_meta_analysis_id: str, notices: NoticeSource, today: date
) -> None:
    """Escalate each new retraction or expression of concern on an Included Study. Only
    studies with a PMID can be looked up; Registry Results have no notices to find."""
    state = store.load(living_meta_analysis_id)
    pmids = sorted({study.pmid for study in state.studies if study.pmid})
    if pmids:
        raised = escalations.from_notices(notices.publication_notices(pmids), state, today)
        store.add_escalations(living_meta_analysis_id, raised)


def open_issues(store: EvidenceStore, living_meta_analysis_id: str, tracker: IssueTracker) -> int:
    """Open an issue for the Escalations that have none yet: one for each, except that the
    Escalations of one held update share one. Returns the number of issues opened.

    The Escalations are saved before their issue is opened, so a run that fails in between
    opens the issue next time instead of losing them."""
    state = store.load(living_meta_analysis_id)
    unopened = [e for e in state.escalations if e.issue is None and e.is_open]
    opened = 0
    for issue, answered in escalations.issues_for(unopened, state):
        opened_issue = tracker.open(issue)
        for escalation in answered:
            store.update_escalation(
                living_meta_analysis_id, replace(escalation, issue=opened_issue.number)
            )
        opened += 1
    return opened
