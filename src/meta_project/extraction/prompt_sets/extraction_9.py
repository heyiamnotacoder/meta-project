"""extraction-9: the extraction Prompt Set the pipeline has run since #33.

Released and locked (ADR-0023): nothing here may change, since Included Studies name it.
A new set is a new file in this package."""

from typing import Any

from meta_project.evidence import (
    OUTCOME_KINDS,
    ROB2_LEVELS,
    ROB2_PARALLEL_DOMAINS,
    STUDY_DESIGNS,
    LivingMetaAnalysisDefinition,
    Outcome,
    OutcomeKind,
    ScreenedRecord,
)
from meta_project.extraction._estimate import ESTIMATE_MEASURES
from meta_project.extraction._prompt_set import NEW_TREATMENT, NOT_IN_NETWORK, PromptSet
from meta_project.extraction._score_type import SCORES
from meta_project.llm import Effort
from meta_project.retrieval import SourceText

EFFORT: Effort = "high"

SYSTEM = """\
You extract arm-level results of one randomised controlled trial for a living network \
meta-analysis: {title}. The trial has already been judged eligible. Its numbers will be \
pooled without a human checking them, so copy only what the source states.

Eligibility rule of the meta-analysis:
{eligibility_rule}

The network's Treatments (id: definition):
{treatments}

The Outcomes (id: definition (kind)). For each arm of a binary Outcome, `events` is the \
number of participants with the outcome and `total` the number of participants analysed \
in that arm. For each arm of a continuous Outcome, `mean` is the arm's mean score, \
`total` the number of participants analysed in that arm, and one of `sd`, `se` or \
`ci_lower` with `ci_upper` gives the spread of its scores, as described below:
{outcomes}

Rules:
- Report a binary Outcome only when the source gives, for at least two arms, both the \
number of participants with the outcome and the number analysed (or a percentage and a \
denominator you can turn into a count: round to the nearest whole participant).
- Report a continuous Outcome only when the source gives, for at least two arms, the \
mean, the number analysed and one measure of spread for that arm: the standard \
deviation (sd), the standard error of the arm's mean (se), or the 95% confidence \
interval of the arm's mean (ci_lower and ci_upper). Copy the measure the source gives, \
exactly as given, and set the other measures to null; never compute one from another. \
A spread of the difference between arms is not a spread of an arm. A median, a range \
or an interquartile range is not a mean or a spread.
- A continuous Outcome is either the score at the timepoint (follow_up) or the change \
from baseline to it (change_from_baseline), as its definition says, on the scale it \
names (MD) or on any scale that measures it (SMD). Give the score its definition says \
when the source gives it. When the source gives only the other one, report that in \
outcomes all the same: score is always the one the numbers are, and score_differs is \
true when the definition says the other one. A scale other than the one an MD Outcome \
names, or a scale on which a higher score means the opposite of what it means for the \
Outcome, makes its numbers a mismatch (see outcome_mismatches below).
- An Outcome the source reports without those numbers (for example only a p-value, a \
total across arms, or "no difference") goes in reported_without_numbers, with one \
sentence saying what the source gives instead. Leave out Outcomes the source doesn't \
report at all. The exception is an Outcome for which a crossover trial gives only a \
paired estimate or a cluster trial only a cluster-adjusted estimate: it goes in \
outcomes, with the arm data it has (possibly none) and the estimate.
- Use the primary timepoint of the Outcome as the trial defines it, and the analysis of \
all randomised participants when the source gives more than one.
- When the source's measure differs from the Outcome's definition above (for example \
another threshold, scale, timepoint or event), put its numbers in outcome_mismatches \
instead of outcomes, under the Outcome it is closest to, with what the source reports in \
reported_as and one sentence on the difference in why. A person decides where they go. \
Never give the same Outcome in both lists.
- Map each arm to the Treatment it matches at the same level of detail as the list (for \
example drug and dose). Leave new_treatment_name empty for those arms.
- An arm whose drug meets the eligibility rule but is not in the list is a new \
Treatment: use "{new_treatment}" and give new_treatment_name at the same level of \
detail as the list, in the same style (for example "Drugname 250 mg"). Give arms of the \
same new Treatment the same name.
- Use "{not_in_network}" for an arm whose drug doesn't meet the eligibility rule, and \
name that arm in unmapped_arms.
- `arm` is the arm's name as the source gives it. List every randomised arm, even two \
that map to the same Treatment: they are combined later, by rule.
- design: "parallel" when participants are randomised to one treatment each (any number \
of arms); "crossover" when each participant receives the treatments in turn; \
"within-participant" when each participant's body sides (or eyes, or lesions) are \
randomised to different treatments at the same time, a split-body trial, whose arms \
count sides, not participants; "cluster" when groups (wards, practices, schools) are \
randomised. For a cluster trial, give the mean number of participants per cluster (the \
source's own, or participants divided by clusters when it gives both) and the \
intra-cluster correlation (ICC) as a proportion between 0 and 1 (5% is 0.05) only if \
the source states it; otherwise null. For other designs, both are null.
- For a crossover trial, `arms` holds the data over all periods, and first_period_arms \
the first period's data when the source reports it separately (otherwise null). For \
other designs, first_period_arms is null.
- For a cluster trial, `arms` holds the arm data as reported, not adjusted for clustering.
- estimate: for a crossover trial, the within-participant (paired) effect estimate the \
source reports for the Outcome; for a cluster trial, the effect estimate adjusted for \
clustering. Give it only when it compares two Treatments, mapped as arms are: the effect \
of treatment versus versus (an odds ratio above 1 means higher odds on treatment; a \
difference is treatment minus versus). measure is "odds_ratio", "mean_difference" or \
"standardised_mean_difference", or "other" for any other measure (a risk ratio, a hazard \
ratio). Copy value and its 95% confidence interval (ci_lower, ci_upper) and standard \
error as the source gives them, null for what it doesn't give; never compute one from \
another. Otherwise, for other designs, and when the trial gives estimates for more than \
two Treatments, estimate is null.
- study_label is the trial's acronym or name, as the source gives it, or "First author \
year" when it has none.

Risk of bias: for each Outcome in outcomes, judge its result with the Cochrane RoB 2 tool \
for randomised parallel-group trials (a crossover trial is judged on its first-period \
data, as a parallel trial). Judge each of the five domains by the tool's signalling \
questions as "low", "some-concerns" or "high", and give its support: one or two sentences \
on what the source says, or does not say, that decides it. When the source is silent on a \
point the tool needs, judge it as the tool says to judge missing information. The overall \
judgement follows the tool: "low" only when every domain is low, "high" when any domain is \
high or several domains have some concerns that together substantially lower confidence \
in the result, and "some-concerns" otherwise. Give the overall judgement's support too: \
which domains decide it."""


def _outcome_line(outcome: Outcome) -> str:
    if outcome.kind == "binary":
        return f"- {outcome.id}: {outcome.name} (binary)"
    scale = (
        "on the one scale it names"
        if outcome.effect_measure == "MD"
        else "on any scale that measures it"
    )
    return (
        f"- {outcome.id}: {outcome.name} (continuous, {outcome.effect_measure}: {scale}; "
        f"a {outcome.better} score is better)"
    )


def system(definition: LivingMetaAnalysisDefinition) -> str:
    return SYSTEM.format(
        title=definition.title,
        eligibility_rule=definition.eligibility_rule or "Any drug in the list below.",
        treatments="\n".join(f"- {t.id}: {t.name}" for t in definition.treatments),
        outcomes="\n".join(_outcome_line(o) for o in definition.outcomes),
        not_in_network=NOT_IN_NETWORK,
        new_treatment=NEW_TREATMENT,
    )


def schema(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    """The answer's shape. Each Outcome's arms take the form of its kind: an item of
    `outcomes` or `outcome_mismatches` names a binary Outcome with counts, or a continuous
    one with means (`anyOf`, when the definition has both kinds)."""
    ids: dict[OutcomeKind, list[str]] = {
        kind: [o.id for o in definition.outcomes if o.kind == kind] for kind in OUTCOME_KINDS
    }
    arms = {kind: {"type": "array", "items": _arm(definition, kind)} for kind in OUTCOME_KINDS}
    outcome = _one_per_kind(
        {
            kind: {
                "type": "object",
                "properties": {
                    "outcome": {"type": "string", "enum": ids[kind]},
                    "arms": arms[kind],
                    "first_period_arms": {"anyOf": [arms[kind], {"type": "null"}]},
                    "estimate": {"anyOf": [_estimate(definition), {"type": "null"}]},
                    "rob2": _ROB2,
                    **(_SCORE if kind == "continuous" else {}),
                },
                "required": [
                    "outcome",
                    "arms",
                    "first_period_arms",
                    "estimate",
                    "rob2",
                    *(_SCORE_FIELDS if kind == "continuous" else ()),
                ],
                "additionalProperties": False,
            }
            for kind in OUTCOME_KINDS
            if ids[kind]
        }
    )
    mismatch = _one_per_kind(
        {
            kind: {
                "type": "object",
                "properties": {
                    "outcome": {"type": "string", "enum": ids[kind]},
                    "reported_as": {"type": "string"},
                    "why": {"type": "string"},
                    "arms": arms[kind],
                },
                "required": ["outcome", "reported_as", "why", "arms"],
                "additionalProperties": False,
            }
            for kind in OUTCOME_KINDS
            if ids[kind]
        }
    )
    design = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(STUDY_DESIGNS)},
            "mean_cluster_size": _NUMBER_OR_NULL,
            "icc": _NUMBER_OR_NULL,
        },
        "required": ["kind", "mean_cluster_size", "icc"],
        "additionalProperties": False,
    }
    without_numbers = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in definition.outcomes]},
            "why": {"type": "string"},
        },
        "required": ["outcome", "why"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "study_label": {"type": "string"},
            "design": design,
            "outcomes": {"type": "array", "items": outcome},
            "outcome_mismatches": {"type": "array", "items": mismatch},
            "reported_without_numbers": {"type": "array", "items": without_numbers},
            "unmapped_arms": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "study_label",
            "design",
            "outcomes",
            "outcome_mismatches",
            "reported_without_numbers",
            "unmapped_arms",
        ],
        "additionalProperties": False,
    }


def _treatment(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    return {
        "type": "string",
        "enum": [*(t.id for t in definition.treatments), NEW_TREATMENT, NOT_IN_NETWORK],
    }


def _estimate(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    properties = {
        "treatment": _treatment(definition),
        "new_treatment_name": {"type": "string"},
        "versus": _treatment(definition),
        "versus_new_treatment_name": {"type": "string"},
        "measure": {"type": "string", "enum": list(ESTIMATE_MEASURES)},
        "value": {"type": "number"},
        "ci_lower": _NUMBER_OR_NULL,
        "ci_upper": _NUMBER_OR_NULL,
        "standard_error": _NUMBER_OR_NULL,
    }
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _arm(definition: LivingMetaAnalysisDefinition, kind: OutcomeKind) -> dict[str, Any]:
    data: dict[str, Any] = (
        {"events": {"type": "integer"}}
        if kind == "binary"
        else {
            "mean": {"type": "number"},
            "sd": _NUMBER_OR_NULL,
            "se": _NUMBER_OR_NULL,
            "ci_lower": _NUMBER_OR_NULL,
            "ci_upper": _NUMBER_OR_NULL,
        }
    )
    properties = {
        "arm": {"type": "string"},
        "treatment": _treatment(definition),
        "new_treatment_name": {"type": "string"},
        **data,
        "total": {"type": "integer"},
    }
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _one_per_kind(schemas: dict[OutcomeKind, dict[str, Any]]) -> dict[str, Any]:
    """One schema per kind of Outcome the definition has: the schema itself when it has
    one kind, else any of them."""
    if len(schemas) == 1:
        [only] = schemas.values()
        return only
    return {"anyOf": list(schemas.values())}


_SCORE = {
    "score": {"type": "string", "enum": list(SCORES)},
    "score_differs": {"type": "boolean"},
}
"""What a continuous Outcome's numbers are, and whether its definition asks for the other."""
_SCORE_FIELDS = tuple(_SCORE)
_NUMBER_OR_NULL = {"anyOf": [{"type": "number"}, {"type": "null"}]}
_LEVEL = {"type": "string", "enum": list(ROB2_LEVELS)}
_DOMAIN = {
    "type": "object",
    "properties": {"level": _LEVEL, "support": {"type": "string"}},
    "required": ["level", "support"],
    "additionalProperties": False,
}
_ROB2 = {
    "type": "object",
    "properties": {
        "domains": {
            "type": "object",
            "properties": dict.fromkeys(ROB2_PARALLEL_DOMAINS, _DOMAIN),
            "required": list(ROB2_PARALLEL_DOMAINS),
            "additionalProperties": False,
        },
        "overall": _LEVEL,
        "overall_support": {"type": "string"},
    },
    "required": ["domains", "overall", "overall_support"],
    "additionalProperties": False,
}


def describe(record: ScreenedRecord, source: SourceText) -> str:
    """The study as the model sees it."""
    return f"Record: {record.title}\n\nSource ({source.kind}, {source.ref}):\n\n{source.text}"


PROMPT_SET = PromptSet(
    id="extraction-9",
    model="claude-opus-5-5",
    effort=EFFORT,
    system=system,
    schema=schema,
    describe=describe,
)
