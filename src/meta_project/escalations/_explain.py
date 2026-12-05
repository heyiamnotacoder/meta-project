"""The issue that puts an Escalation in front of the Maintainer.

It states the trigger, the study, what the automation saw and the decision needed, and
how to answer, so the Maintainer can decide without redoing the investigation.
"""

from dataclasses import dataclass

from meta_project.escalations._decide import COMMANDS
from meta_project.evidence import Escalation, EscalationTrigger, EvidenceState, HumanDecision
from meta_project.issues import Issue

TITLE_LENGTH = 90


@dataclass(frozen=True)
class TriggerText:
    """How the issue words one trigger."""

    label: str
    question: str
    """The decision needed."""
    meanings: dict[HumanDecision, str]
    """What each decision the trigger takes does to the subject."""


KEEP_OR_DROP: dict[HumanDecision, str] = {
    "include": "keep the study in every Outcome it reports",
    "exclude": "take the study out of every Outcome",
}

TEXTS: dict[EscalationTrigger, TriggerText] = {
    "uncertain_eligibility": TriggerText(
        label="Uncertain eligibility",
        question="Does this record meet the eligibility rule?",
        meanings={
            "include": "it is eligible; it goes on to extraction like any included record",
            "exclude": "it is not eligible; it is excluded",
        },
    ),
    "shared_registry_id": TriggerText(
        label="Registry ID shared with an Included Study",
        question=(
            "Is this a separate trial that should be included, or another report of the "
            "trial already included, which should be left out?"
        ),
        meanings={
            "include": "it is a separate trial; it goes on to extraction",
            "exclude": "it reports a trial already counted; it is left out",
        },
    ),
    "retraction": TriggerText(
        label="Retraction of an Included Study",
        question="Should this study stay in the analysis now that it has been retracted?",
        meanings=KEEP_OR_DROP,
    ),
    "expression_of_concern": TriggerText(
        label="Expression of concern on an Included Study",
        question="Should this study stay in the analysis despite the expression of concern?",
        meanings=KEEP_OR_DROP,
    ),
    "outcome_mismatch": TriggerText(
        label="Outcome definition mismatch",
        question=(
            "Does this data belong in the Outcome it was found for, in another Outcome, or in none?"
        ),
        meanings={
            "include": "it matches the Outcome it was found for; it is pooled there",
            "map": "it belongs in the Outcome you name instead; it is pooled there",
            "exclude": (
                "it matches no Outcome; it is left out, and the study enters only the "
                "Outcomes it reports as defined"
            ),
        },
    ),
}


def issue_for(escalation: Escalation, state: EvidenceState) -> Issue:
    definition = state.definition
    title = escalation.subject_title
    if len(title) > TITLE_LENGTH:
        title = title[: TITLE_LENGTH - 1].rstrip() + "…"
    text = TEXTS[escalation.trigger]
    lines = [
        f"**{text.label}** in the Living Meta-analysis **{definition.title}** "
        f"(`{definition.id}`), raised by the daily run of {escalation.raised_on.isoformat()}.",
        "",
        f"**Study:** {escalation.subject_title}",
        *_identifiers(escalation, state),
        "",
        f"**What the automation saw:** {escalation.evidence_seen}",
        "",
        f"**Decision needed:** {text.question}",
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
        *_commands(escalation, state),
        "",
        "The next daily run records your decision, applies it and closes this issue.",
        "",
        f"<!-- meta-project-escalation: {definition.id}/{escalation.id} -->",
    ]
    return Issue(
        title=f"Escalation ({definition.id}): {text.label}: {title} [{escalation.subject}]",
        body="\n".join(lines),
    )


def _commands(escalation: Escalation, state: EvidenceState) -> list[str]:
    meanings = TEXTS[escalation.trigger].meanings
    lines = []
    for command, decision in COMMANDS.items():
        if decision not in meanings or (decision == "map" and not escalation.map_targets):
            continue
        if decision == "map":
            names = {o.id: o.name for o in state.definition.outcomes}
            outcomes = ", ".join(f"`{o}` ({names[o]})" for o in escalation.map_targets)
            lines.append(f"- `{command} <Outcome id>`: {meanings[decision]}; one of {outcomes}")
        else:
            lines.append(f"- `{command}`: {meanings[decision]}")
    return lines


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
