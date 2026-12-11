"""The Update Note: facts written by code from the version difference, and two or three
sentences of prose by Opus that may state only those facts (spec #1, story 65).

Changing the prompt, schema or effort here is a new prompt set: bump `PROMPT_SET`.
"""

from dataclasses import dataclass
from datetime import date
from typing import assert_never

from meta_project.evidence import (
    Escalation,
    EscalationTrigger,
    LivingMetaAnalysisDefinition,
    Outcome,
    Resolution,
    UpdateNote,
)
from meta_project.llm import Effort, LlmClient, LlmError, LlmRequest
from meta_project.reporting._difference import (
    AddedStudy,
    AddedTreatment,
    EscalatedStudy,
    EstimateChange,
    Interval,
    PoolingChange,
    RankChange,
    VersionDifference,
)
from meta_project.reporting._numbers import states_only
from meta_project.reporting._outcome import UnpooledReason
from meta_project.reporting._review import (
    ConclusionFlip,
    EffectFlip,
    EffectFlipRule,
    NewGlobalInconsistency,
    NewNodeSplitInconsistency,
    TopRankFlip,
    UpdateReview,
)

PROMPT_SET = "update-note-4"
EFFORT: Effort = "medium"


@dataclass(frozen=True)
class UpdateNoteVersion:
    prompt_set: str
    model: str

    @property
    def label(self) -> str:
        return f"{self.prompt_set} ({self.model})"


UPDATE_NOTE_VERSION = UpdateNoteVersion(prompt_set=PROMPT_SET, model="claude-opus-5-5")
CODE = "code"
"""`prose_by` when the model's prose was not used and the code wrote it instead."""

SYSTEM = """\
You write the prose of an Update Note for a living network meta-analysis: {title}. \
Readers are clinicians. Write two or three plain sentences that summarise the facts \
below: which study was added, which Outcomes it entered, any new Treatment, any study \
that is not pooled or is now pooled, any decision the Maintainer made, and how the \
estimates and rankings moved. If the facts name a Conclusion Flip, say that the update \
is pending a human check.

State nothing that is not in the facts. Every number you write, in digits or in words \
(including "one", "first" or "both"), must appear in the facts exactly as written there, \
so don't round, convert, compute or combine numbers, and don't write dates. If a sentence \
would need a number that isn't there, leave the number out. Don't judge clinical \
importance or speculate about causes."""

SCHEMA = {
    "type": "object",
    "properties": {"prose": {"type": "string"}},
    "required": ["prose"],
    "additionalProperties": False,
}


def update_note_facts(
    difference: VersionDifference, definition: LivingMetaAnalysisDefinition
) -> tuple[str, ...]:
    """The difference as plain sentences, the only source of the note's numbers."""
    names = {t.id: t.name for t in definition.treatments}
    outcomes = {o.id: o for o in definition.outcomes}
    interval = _interval_kind(definition)
    facts = [_new_treatment(t) for t in difference.treatments_added]
    for study in difference.studies_added:
        facts.append(_added(study, outcomes))
        facts += [f"{study.label}, {outcomes[o].name}: {note}" for o, note in study.data_notes]
    # Retraction and expression-of-concern Escalations are on the study itself.
    decided_on_study = {e.escalation.subject for e in difference.escalated}
    facts += [
        _pooling(c, outcomes, by_maintainer=c.study_id in decided_on_study)
        for c in difference.pooling_changes
    ]
    facts += [_escalated(e, outcomes) for e in difference.escalated]
    facts += [_estimate(c, names, outcomes, interval) for c in difference.estimate_changes]
    facts += [_rank(c, names, outcomes) for c in difference.rank_changes]
    facts += conclusion_flip_facts(difference.review, definition)
    return tuple(facts)


def conclusion_flip_facts(
    review: UpdateReview, definition: LivingMetaAnalysisDefinition
) -> tuple[str, ...]:
    """Each Conclusion Flip as a plain sentence, for the Update Note and its issue."""
    names = {t.id: t.name for t in definition.treatments}
    outcomes = {o.id: o for o in definition.outcomes}
    interval = _interval_kind(definition)
    return tuple(_flip(f, names, outcomes, interval) for f in review.conclusion_flips)


def describe_new_inconsistency(
    review: UpdateReview, definition: LivingMetaAnalysisDefinition
) -> str:
    """What the automation saw when new inconsistency held an update: a sentence per finding,
    for the Escalation's `evidence_seen`."""
    names = {t.id: t.name for t in definition.treatments}
    outcomes = {o.id: o.name for o in definition.outcomes}
    sentences = []
    for found in review.new_inconsistency:
        outcome = outcomes[found.outcome_id]
        match found:
            case NewNodeSplitInconsistency(node_split=split):
                what = (
                    f"{outcome}, {names[split.treatment]} vs {names[split.versus]}: direct and "
                    f"indirect evidence now disagree (node-split p {_p(split.p_value)}"
                )
            case NewGlobalInconsistency(test=test):
                what = (
                    f"{outcome}: the trial designs now disagree beyond heterogeneity "
                    f"(design-by-treatment test p {_p(test.p_value)}"
                )
            case unknown:
                assert_never(unknown)
        was = found.previous_p_value
        sentences.append(what + (")." if was is None else f"; it was {was:.3f} before)."))
    return " ".join(sentences)


def _p(p_value: float) -> str:
    return "< 0.001" if p_value < 0.001 else f"= {p_value:.3f}"


def _interval_kind(definition: LivingMetaAnalysisDefinition) -> str:
    return "95% CI" if definition.framework == "frequentist" else "95% CrI"


def write_update_note(
    difference: VersionDifference,
    definition: LivingMetaAnalysisDefinition,
    version: str,
    today: date,
    llm: LlmClient,
) -> UpdateNote:
    """The Update Note of `version`. The model's prose is used only when every number in it
    is in the facts; otherwise, or when the model gives no usable answer, the code writes
    a sentence with no numbers of its own."""
    facts = update_note_facts(difference, definition)
    written = _model_prose(definition, version, facts, llm)
    if written is None or not states_only(written[0], "\n".join(facts)):
        written = (_code_prose(difference), CODE)
    prose, prose_by = written
    return UpdateNote(
        version=version,
        date=today,
        facts=facts,
        prose=prose,
        prose_by=prose_by,
        pipeline_version=UPDATE_NOTE_VERSION.label,
        pending_human_check=difference.review.pending_human_check,
    )


def _model_prose(
    definition: LivingMetaAnalysisDefinition, version: str, facts: tuple[str, ...], llm: LlmClient
) -> tuple[str, str] | None:
    """The model's prose and the model that wrote it, or None when there is none."""
    request = LlmRequest(
        model=UPDATE_NOTE_VERSION.model,
        system=SYSTEM.format(title=definition.title),
        prompt="Facts:\n" + "\n".join(f"- {fact}" for fact in facts),
        output_schema=SCHEMA,
        effort=EFFORT,
        subject=f"{definition.id}:{version}",
    )
    try:
        reply = llm.complete_json(request)
    except LlmError:
        return None
    prose = reply.data.get("prose")
    if not isinstance(prose, str) or not prose.strip():
        return None
    return " ".join(prose.split()), reply.model


def _code_prose(difference: VersionDifference) -> str:
    if difference.studies_added:
        added = _join([study.label for study in difference.studies_added])
        opening = f"This update adds {added}."
    else:
        changed = _join(list(dict.fromkeys(c.study_label for c in difference.pooling_changes)))
        opening = f"This update changes which Outcomes pool {changed}."
    return f"{opening} The facts below list what changed and how the estimates and rankings moved."


def _added(study: AddedStudy, outcomes: dict[str, Outcome]) -> str:
    match study.source_kind:
        case "registry_results":
            source = f"ClinicalTrials.gov posted results ({study.source_ref})"
        case "pmc_xml":
            source = f"the open-access full text in PubMed Central ({study.source_ref})"
        case "open_access_pdf":
            source = f"the open-access PDF ({study.source_ref})"
        case "abstract":
            source = f"the PubMed abstract ({study.source_ref})"
        case None:
            source = "data entered by hand"
        case unknown:
            assert_never(unknown)
    names = [outcomes[o].name for o in study.outcomes_entered]
    if study.other_age_group is not None:
        entered = f"is a trial in {study.other_age_group}, so it entered no Outcome"
    elif names:
        entered = f"entered {_join(names)}"
    else:
        entered = "gave no usable data for any Outcome, so it entered none"
    return f"Added {study.label}, from {source}; it {entered}."


def _new_treatment(treatment: AddedTreatment) -> str:
    return f"New Treatment: {treatment.name}, created for {treatment.study_label}."


NOT_POOLED_FACTS: dict[UnpooledReason, str] = {
    "data-not-extractable": "reported it, but its data could not be extracted, so it is not pooled",
    "unusable-design": "is included but not pooled: its design makes the data unusable",
    "not-connected": "is included but not pooled: not connected to the network",
    "fewer-than-two-arms": "is included but not pooled: too few arms with data",
    "no-events-in-any-arm": "is included but not pooled: no events (or only events) in any arm",
    "no-events-in-two-arms": "is included but not pooled: arms without events can't be compared",
    "held-for-maintainer": "is included but not pooled while it is held for the Maintainer",
    "excluded-by-maintainer": "is included but not pooled: the Maintainer excluded it",
    "other-age-group": "is included but not pooled: this network analyses another age group",
}
"""How a fact states each reason. Without number words, so that the prose guard (which
reads "two" or "first" as numbers) is not loosened by every note that lists one."""


def _pooling(change: PoolingChange, outcomes: dict[str, Outcome], by_maintainer: bool) -> str:
    outcome = outcomes[change.outcome].name
    if change.not_pooled is None and by_maintainer:
        return f"{outcome}: {change.study_label} is pooled again, by the Maintainer's decision."
    if change.not_pooled is None:
        return f"{outcome}: {change.study_label} is now pooled."
    return f"{outcome}: {change.study_label} {NOT_POOLED_FACTS[change.not_pooled]}."


TRIGGER_WORDS: dict[EscalationTrigger, str] = {
    "uncertain_eligibility": "its uncertain eligibility",
    "shared_registry_id": "its registry ID shared with an Included Study",
    "retraction": "its retraction",
    "expression_of_concern": "an expression of concern on it",
    "outcome_mismatch": "data that may not match an Outcome's definition",
    "new_inconsistency": "the new inconsistency its update brought",
}
"""What an Escalation was about, as the note words it after the study's label."""

KEEPS: frozenset[EscalationTrigger] = frozenset({"retraction", "expression_of_concern"})
"""Triggers on an Included Study, which the Maintainer keeps rather than includes."""


def _escalated(escalated: EscalatedStudy, outcomes: dict[str, Outcome]) -> str:
    escalation = escalated.escalation
    issue = "" if escalation.issue is None else f" (issue #{escalation.issue})"
    about = TRIGGER_WORDS[escalation.trigger]
    resolution = escalation.resolution
    if resolution is None:
        return (
            f"{escalated.study} is held out of every Outcome until the Maintainer decides on "
            f"{about}{issue}."
        )
    return (
        f"{escalated.study}: after {about}, the Maintainer ({resolution.decided_by}) "
        f"{_decided(escalation, resolution, outcomes)}{issue}."
    )


def _decided(escalation: Escalation, resolution: Resolution, outcomes: dict[str, Outcome]) -> str:
    if escalation.trigger == "outcome_mismatch":
        match resolution.decision:
            case "include":
                names = _join([outcomes[m.outcome].name for m in escalation.mismatches])
                return f"pooled that data in {names}"
            case "map":
                return f"put that data in {outcomes[str(resolution.target)].name}"
            case "exclude":
                return "left that data out"
    if resolution.decision == "exclude":
        return "excluded it"
    return "kept it in the analysis" if escalation.trigger in KEEPS else "included it"


def _estimate(
    change: EstimateChange, names: dict[str, str], outcomes: dict[str, Outcome], interval: str
) -> str:
    outcome = outcomes[change.outcome]
    return (
        f"{outcome.name}, {names[change.treatment]} vs {names[change.versus]}: "
        f"{outcome.effect_measure} {_interval(change.before, interval)} before, "
        f"{_interval(change.after, interval)} after."
    )


def _rank(change: RankChange, names: dict[str, str], outcomes: dict[str, Outcome]) -> str:
    where = f"{outcomes[change.outcome].name} ranking ({change.method})"
    treatment = names[change.treatment]
    if change.before is None:
        return f"{where}: {treatment} entered the ranking at {_ordinal(change.after)}."
    if change.after is None:
        return f"{where}: {treatment} left the ranking."
    return f"{where}: {treatment} moved from {_ordinal(change.before)} to {_ordinal(change.after)}."


FLIP = "Conclusion Flip, pending a human check"
FLIP_RULES: dict[EffectFlipRule, str] = {
    "interval-crossed-null": "the interval moved across no effect",
    "direction-reversed": "the effect changed direction",
}


def _flip(
    flip: ConclusionFlip, names: dict[str, str], outcomes: dict[str, Outcome], interval: str
) -> str:
    outcome = outcomes[flip.outcome_id]
    match flip:
        case EffectFlip():
            before, after = (
                Interval.shown(outcome.effect_measure, i) for i in (flip.before, flip.after)
            )
            return (
                f"{FLIP}: {outcome.name}, {names[flip.treatment]} vs {names[flip.versus]}: "
                f"{FLIP_RULES[flip.rule]}, {outcome.effect_measure} "
                f"{_interval(before, interval)} before, {_interval(after, interval)} after."
            )
        case TopRankFlip():
            return (
                f"{FLIP}: {outcome.name}: the top-ranked Treatment changed from "
                f"{names[flip.before]} to {names[flip.after]}."
            )
        case unknown:
            assert_never(unknown)


def _interval(value: Interval | None, kind: str) -> str:
    if value is None:
        return "no estimate"
    return f"{value.estimate:.2f} ({kind} {value.lower:.2f} to {value.upper:.2f})"


def _ordinal(place: int | None) -> str:
    if place is None:
        return "no place"
    suffix = "th" if 10 <= place % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(place % 10, "th")
    return f"{place}{suffix}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
