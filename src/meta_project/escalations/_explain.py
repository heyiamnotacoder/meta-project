"""The issue that puts an Escalation in front of the Maintainer.

It states the trigger, the study, what the automation saw and the decision needed, and
how to answer, so the Maintainer can decide without redoing the investigation.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from meta_project.escalations._decide import COMMANDS
from meta_project.evidence import (
    Escalation,
    EscalationTrigger,
    EvidenceState,
    HumanDecision,
    LivingMetaAnalysisDefinition,
)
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
    "new_inconsistency": TriggerText(
        label="New inconsistency",
        question=(
            "This update makes the network significantly inconsistent, so the whole update "
            "is held. Should its studies be included anyway?"
        ),
        meanings={
            "include": "include them as they are; the next run publishes the update",
            "exclude": "leave them out of every Outcome",
        },
    ),
}


def issues_for(
    escalations: Sequence[Escalation], state: EvidenceState
) -> list[tuple[Issue, tuple[Escalation, ...]]]:
    """The issues to open for `escalations`, each with the Escalations it answers.

    New inconsistency holds a whole update, so the Escalations on its studies share one
    issue and one decision. Every other trigger gets an issue of its own."""
    groups: dict[tuple[str, ...], list[Escalation]] = {}
    for escalation in escalations:
        key = (
            (escalation.trigger, escalation.raised_on.isoformat())
            if escalation.trigger == "new_inconsistency"
            else (escalation.id,)
        )
        groups.setdefault(key, []).append(escalation)
    return [(issue_for(tuple(group), state), tuple(group)) for group in groups.values()]


def issue_for(escalations: tuple[Escalation, ...], state: EvidenceState) -> Issue:
    """One issue for Escalations that share a trigger, a run and the evidence seen."""
    first = escalations[0]
    definition = state.definition
    text = TEXTS[first.trigger]
    if first.trigger != "new_inconsistency":  # One subject; see `issues_for`.
        title = first.subject_title
        if len(title) > TITLE_LENGTH:
            title = title[: TITLE_LENGTH - 1].rstrip() + "…"
        what = f"{title} [{first.subject}]"
        studies = [f"**Study:** {first.subject_title}", *_identifiers(first, state)]
        held = "the study is"
    else:
        # No count in the title: if a run fails after opening the issue, the next run's
        # issue for the rest has the same title, and the tracker adds to the open one.
        what = f"the update of {first.raised_on.isoformat()} is held"
        studies = ["**Studies:**"]
        for escalation in escalations:
            studies += ["", escalation.subject_title, *_identifiers(escalation, state)]
        held = "these studies are"
    lines = [
        f"**{text.label}** in the Living Meta-analysis **{definition.title}** "
        f"(`{definition.id}`), raised by the daily run of {first.raised_on.isoformat()}.",
        "",
        *studies,
        "",
        f"**What the automation saw:** {first.evidence_seen}",
        "",
        f"**Decision needed:** {text.question}",
    ]
    if first.trigger == "uncertain_eligibility" and definition.eligibility_rule:
        lines += ["", "The eligibility rule:", "", f"> {definition.eligibility_rule}"]
    lines += [
        "",
        f"Until you decide, {held} held out of every Outcome.",
        "",
        "**To decide,** comment with one of these on a line of its own "
        "(add a note on other lines if you like):",
        "",
        *_commands(first, state),
        "",
        "The next daily run records your decision, applies it and closes this issue.",
        "",
        *(f"<!-- meta-project-escalation: {definition.id}/{e.id} -->" for e in escalations),
    ]
    return Issue(
        title=f"Escalation ({definition.id}): {text.label}: {what}",
        body="\n".join(lines),
    )


def conclusion_flip_issue(
    definition: LivingMetaAnalysisDefinition, version: str, flips: Sequence[str]
) -> Issue:
    """The soft check on a Conclusion Flip: the update has published, marked as pending."""
    lines = [
        f"The update of **{definition.title}** (`{definition.id}`) published as version "
        f"{version} is a **Conclusion Flip**. It is published, and the site and its Update "
        "Note mark it as pending a human check.",
        "",
        "**What changed:**",
        "",
        *(f"- {flip}" for flip in flips),
        "",
        "**Check needed:** do these changed conclusions look right? If something is wrong, "
        "an Escalation decision or a fix to the evidence corrects it in the next update.",
    ]
    return Issue(
        title=f"Conclusion Flip ({definition.id}): version {version} pending a human check",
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
