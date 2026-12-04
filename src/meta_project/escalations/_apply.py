"""Applying the Maintainer's decision on where mismatched data goes."""

from dataclasses import replace

from meta_project.evidence import ArmCount, EvidenceState, IncludedStudy


def with_maintainer_decisions(study: IncludedStudy, state: EvidenceState) -> IncludedStudy:
    """`study`, as extracted from its record, with the data of each decided Outcome
    definition mismatch placed where the Maintainer said: in the Outcome it was found for
    (`include`), in the Outcome they named (`map`), or nowhere (`exclude`).

    The numbers placed are the ones the Maintainer saw on the issue, kept in the
    Escalation, and they take the place of anything extracted for that Outcome since."""
    record = None if study.extraction is None else study.extraction.record
    outcomes: dict[str, tuple[ArmCount, ...]] = dict(study.outcomes)
    for escalation in state.resolved_escalations(record or ""):
        resolution = escalation.resolution
        if escalation.trigger != "outcome_mismatch" or resolution is None:
            continue
        for mismatch in escalation.mismatches:
            match resolution.decision:
                case "include":
                    outcomes[mismatch.outcome] = mismatch.arms
                case "map" if resolution.target is not None:
                    outcomes[resolution.target] = mismatch.arms
                case _:
                    pass
    if outcomes == study.outcomes:
        return study
    order = [o.id for o in state.definition.outcomes]
    return replace(study, outcomes={o: outcomes[o] for o in order if o in outcomes})
