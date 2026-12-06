"""The Maintainer's signal during a proof of concept (ADR-0021): the first trial the
pipeline adds to a Living Meta-analysis that is not yet registered on PROSPERO."""

from meta_project.evidence import EvidenceState, IncludedStudy
from meta_project.issues import Issue, IssueTracker


def announce_first_new_trial(
    before: EvidenceState, after: EvidenceState, version: str | None, tracker: IssueTracker
) -> None:
    """Open one issue when a proof of concept publishes its first study found by the daily
    search, so the Maintainer can check it before registering on PROSPERO. Every study the
    pipeline adds is newer than the Seed: the search starts at the Seed's last search."""
    definition = after.definition
    if version is None or definition.registration != "proof-of-concept":
        return
    if _found_by_search(before):
        return
    added = _found_by_search(after)
    if not added:
        return
    studies = "\n".join(f"- {_describe(study)}" for study in added)
    body = (
        f"{definition.title} included its first trials found by the daily search, in "
        f"version {version} (`#/{definition.id}/{version}` on the site):\n\n{studies}\n\n"
        "Check the extraction, the Update Note and the re-fitted estimates. To approve the "
        "proof of concept, register on PROSPERO (drafts in `docs/prospero/`) and add "
        f"`prospero: CRD…` to `evidence/{definition.id}/living-meta-analysis.yaml`. Versions "
        "published until then stay marked as a proof of concept (ADR-0021)."
    )
    tracker.open(Issue(f"Proof of concept: {definition.id} included its first new trial", body))


def _found_by_search(state: EvidenceState) -> tuple[IncludedStudy, ...]:
    return tuple(study for study in state.studies if study.extraction is not None)


def _describe(study: IncludedStudy) -> str:
    ids = [f"PMID {study.pmid}"] if study.pmid else []
    ids += list(study.registry_ids)
    return f"{study.label} ({', '.join(ids)})" if ids else study.label
