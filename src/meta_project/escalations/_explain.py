"""The issue that puts an Escalation in front of the Maintainer.

It states the trigger, the study, what the automation saw and the decision needed, and
how to answer, so the Maintainer can decide without redoing the investigation.
"""

from meta_project.escalations._decide import COMMANDS
from meta_project.evidence import Escalation, EscalationTrigger, EvidenceState
from meta_project.issues import Issue

TITLE_LENGTH = 90

LABELS: dict[EscalationTrigger, str] = {
    "uncertain_eligibility": "Uncertain eligibility",
    "shared_registry_id": "Registry ID shared with an Included Study",
    "retraction": "Retraction of an Included Study",
    "expression_of_concern": "Expression of concern on an Included Study",
}

QUESTIONS: dict[EscalationTrigger, str] = {
    "uncertain_eligibility": "Does this record meet the eligibility rule?",
    "shared_registry_id": (
        "Is this a separate trial that should be included, or another report of the trial "
        "already included, which should be left out?"
    ),
    "retraction": "Should this study stay in the analysis now that it has been retracted?",
    "expression_of_concern": (
        "Should this study stay in the analysis despite the expression of concern?"
    ),
}

MEANINGS: dict[EscalationTrigger, dict[str, str]] = {
    "uncertain_eligibility": {
        "include": "it is eligible; it goes on to extraction like any included record",
        "exclude": "it is not eligible; it is excluded",
    },
    "shared_registry_id": {
        "include": "it is a separate trial; it goes on to extraction",
        "exclude": "it reports a trial already counted; it is left out",
    },
    "retraction": {
        "include": "keep the study in every Outcome it reports",
        "exclude": "take the study out of every Outcome",
    },
    "expression_of_concern": {
        "include": "keep the study in every Outcome it reports",
        "exclude": "take the study out of every Outcome",
    },
}


def issue_for(escalation: Escalation, state: EvidenceState) -> Issue:
    definition = state.definition
    title = escalation.subject_title
    if len(title) > TITLE_LENGTH:
        title = title[: TITLE_LENGTH - 1].rstrip() + "…"
    meanings = MEANINGS[escalation.trigger]
    lines = [
        f"**{LABELS[escalation.trigger]}** in the Living Meta-analysis **{definition.title}** "
        f"(`{definition.id}`), raised by the daily run of {escalation.raised_on.isoformat()}.",
        "",
        f"**Study:** {escalation.subject_title}",
        *_identifiers(escalation, state),
        "",
        f"**What the automation saw:** {escalation.evidence_seen}",
        "",
        f"**Decision needed:** {QUESTIONS[escalation.trigger]}",
    ]
    if escalation.trigger == "uncertain_eligibility" and definition.eligibility_rule:
        lines += ["", "The eligibility rule:", "", f"> {definition.eligibility_rule}"]
    lines += [
        "",
        "Until you decide, the study is held out of every Outcome.",
        "",
        "**To decide,** comment with one of these on a line of its own "
        "(add a note on other lines if you like):",
        "",
        *(f"- `{command}`: {meanings[decision]}" for command, decision in COMMANDS.items()),
        "",
        "The next daily run records your decision, applies it and closes this issue.",
        "",
        f"<!-- meta-project-escalation: {definition.id}/{escalation.id} -->",
    ]
    return Issue(
        title=f"Escalation ({definition.id}): {LABELS[escalation.trigger]}: {title} "
        f"[{escalation.subject}]",
        body="\n".join(lines),
    )


def _identifiers(escalation: Escalation, state: EvidenceState) -> list[str]:
    study = next((s for s in state.studies if s.id == escalation.subject), None)
    entry = next((e for e in state.screening_ledger if e.record.id == escalation.subject), None)
    if study is not None:
        pmid, registry_ids = study.pmid, study.registry_ids
        lines = [f"- Included Study `{study.id}`"]
    elif entry is not None:
        pmid, registry_ids = entry.record.pmid, entry.record.registry_ids
        lines = [f"- Screening Ledger record `{entry.record.id}`"]
        if entry.record.doi:
            lines.append(f"- DOI [{entry.record.doi}](https://doi.org/{entry.record.doi})")
    else:
        return [f"- `{escalation.subject}`"]
    if pmid:
        lines.append(f"- PubMed [{pmid}](https://pubmed.ncbi.nlm.nih.gov/{pmid}/)")
    lines += [f"- Registry [{i}](https://clinicaltrials.gov/study/{i})" for i in registry_ids]
    return lines
