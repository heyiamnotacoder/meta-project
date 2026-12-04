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
    the issue. Returns the Escalations resolved, which apply from this run on."""
    resolved = []
    state = store.load(living_meta_analysis_id)
    outcome_ids = [o.id for o in state.definition.outcomes]
    for escalation in state.escalations:
        if not escalation.is_open or escalation.issue is None:
            continue
        comments = tracker.comments(escalation.issue)
        resolution = escalations.read_decision(escalation, comments, outcome_ids, today)
        if resolution is None:
            continue
        done = replace(escalation, resolution=resolution)
        # Closed first: if saving then fails, the next run reads the same decision from
        # the closed issue and tries again, instead of leaving the issue open for good.
        tracker.close(escalation.issue, escalations.closing_comment(done))
        store.update_escalation(living_meta_analysis_id, done)
        resolved.append(done)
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
    """Open one issue for each Escalation that has none yet. Returns the number opened.

    The Escalation is saved before its issue is opened, so a run that fails in between
    opens the issue next time instead of losing the Escalation."""
    state = store.load(living_meta_analysis_id)
    opened = 0
    for escalation in state.escalations:
        if escalation.issue is not None or not escalation.is_open:
            continue
        opened_issue = tracker.open(escalations.issue_for(escalation, state))
        store.update_escalation(
            living_meta_analysis_id, replace(escalation, issue=opened_issue.number)
        )
        opened += 1
    return opened
