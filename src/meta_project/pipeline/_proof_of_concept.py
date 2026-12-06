"""What the Maintainer is told while a Proof of Concept runs (ADR-0021). Nothing from it is
on the site, so each new trial is reported on an issue with its Update Note, and another
issue says when the search has caught up to today: the moment to recheck everything
before registering on PROSPERO."""

from datetime import date, timedelta

from meta_project.evidence import EvidenceState, IncludedStudy
from meta_project.issues import Issue, IssueTracker

BEHIND = timedelta(days=7)
"""How far behind today the search must have been for reaching today to be news. Daily
runs leave it a day or two behind; the catch-up from a Seed's last search, or runs missed
for a week, leave it further."""

APPROVE = (
    "To approve the Proof of Concept, register on PROSPERO (drafts in `docs/prospero/`) and "
    "add `prospero: CRD…` to `evidence/{id}/living-meta-analysis.yaml`. The site then "
    "publishes it, and the versions written until then stay marked as a Proof of Concept."
)


def report_proof_of_concept(
    before: EvidenceState,
    after: EvidenceState,
    version: str | None,
    today: date,
    tracker: IssueTracker,
) -> None:
    """Report one daily run of a Proof of Concept: the trials it added, and the day its
    search first reaches today. Each kind of report has one title, so the issue tracker
    keeps it on one issue and adds later reports as comments (`IssueTracker.open`)."""
    if after.definition.registration != "proof-of-concept":
        return
    if version is not None:
        _report_new_trials(before, after, version, tracker)
    if _was_behind(before, today) and after.searched_through == today:
        _report_caught_up(after, today, tracker)


def _report_new_trials(
    before: EvidenceState, after: EvidenceState, version: str, tracker: IssueTracker
) -> None:
    known = {study.id for study in before.studies_found_by_search}
    added = [s for s in after.studies_found_by_search if s.id not in known]
    if not added:
        return
    lma = after.definition.id
    studies = "\n".join(f"- {_describe(study, lma)}" for study in added)
    note = next(n for n in after.update_notes if n.version == version)
    facts = "\n".join(f"- {fact}" for fact in note.facts)
    body = (
        f"Version {version} of {after.definition.title} includes trials found by the daily "
        f"search:\n\n{studies}\n\n### Update Note\n\n{note.prose}\n\n{facts}\n\n"
        f"Check each study file's numbers against its source.\n\n{APPROVE.format(id=lma)}"
    )
    tracker.open(Issue(f"Proof of Concept: {lma} included new trials", body))


def _report_caught_up(state: EvidenceState, today: date, tracker: IssueTracker) -> None:
    strategy, lma = state.definition.search, state.definition.id
    assert strategy is not None, "a Live Living Meta-analysis has a Search Strategy"
    screened = len(state.screening_ledger)
    included = len(state.studies_found_by_search)
    held = sum(1 for e in state.escalations if e.is_open)
    body = (
        f"The daily search of {state.definition.title} has covered every record from the "
        f"Seed's last search ({strategy.seed_last_search}) to today ({today}): "
        f"{_count(screened, 'record')} screened, {_count(included, 'trial')} included, "
        f"{_count(held, 'Escalation')} still open. The Screening Ledger is "
        f"`evidence/{lma}/screening-ledger.jsonl`. This is the time to recheck the Proof of "
        f"Concept.\n\n{APPROVE.format(id=lma)}"
    )
    tracker.open(Issue(f"Proof of Concept: {lma} has searched up to today", body))


def _was_behind(state: EvidenceState, today: date) -> bool:
    """`searched_through` is the end of the latest window that found a record (ADR-0005).
    With several trials a day in a pilot's field, a run that reaches today finds one."""
    return state.searched_through is None or state.searched_through < today - BEHIND


def _describe(study: IncludedStudy, lma: str) -> str:
    ids = ([f"PMID {study.pmid}"] if study.pmid else []) + list(study.registry_ids)
    named = f"{study.label} ({', '.join(ids)})" if ids else study.label
    return f"{named}: `evidence/{lma}/studies/{study.id}.yaml`"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"
