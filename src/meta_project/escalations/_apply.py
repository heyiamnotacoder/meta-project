"""Applying the Maintainer's decision on where mismatched data goes."""

from dataclasses import replace

from meta_project.evidence import ArmCount, EvidenceState, IncludedStudy


def with_maintainer_decisions(study: IncludedStudy, state: EvidenceState) -> IncludedStudy:
    """`study`, as extracted from its record, with the data of each decided Outcome
    definition mismatch placed where the Maintainer said: in the Outcome it was found for
    (`include`), in the Outcome they named (`map`), or nowhere (`exclude`).

    The numbers placed are the ones the Maintainer saw on the issue, kept in the
    Escalation, and they take the place of anything extracted for that Outcome since."""
    outcomes: dict[str, tuple[ArmCount, ...]] = dict(study.outcomes)
    for escalation in state.resolved_escalations(study.record or ""):
        resolution = escalation.resolution
        if escalation.trigger != "outcome_mismatch" or resolution is None:
            continue
        for mismatch in escalation.mismatches:
            match resolution.decision:
                case "include":
                    outcomes[mismatch.outcome] = mismatch.arms
                case "map":
                    outcomes[str(resolution.target)] = mismatch.arms
                case "exclude":
                    pass
    if outcomes == study.outcomes:
        return study
    order = [o.id for o in state.definition.outcomes]
    return replace(
        study,
        outcomes={o: outcomes[o] for o in order if o in outcomes},
        reported_without_data={
            o: why for o, why in study.reported_without_data.items() if o not in outcomes
        },
    )
