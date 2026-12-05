"""The extraction prompt. Changing any text here, the schema or the effort level is a new
prompt set: bump `PROMPT_SET` so every Included Study still names what extracted it."""

from typing import Any

from meta_project.evidence import (
    ROB2_LEVELS,
    ROB2_PARALLEL_DOMAINS,
    STUDY_DESIGNS,
    LivingMetaAnalysisDefinition,
    Outcome,
    ScreenedRecord,
)
from meta_project.llm import Effort
from meta_project.retrieval import SourceText

PROMPT_SET = "extraction-6"
EFFORT: Effort = "high"
NOT_IN_NETWORK = "not_in_network"
NEW_TREATMENT = "new_treatment"

SYSTEM = """\
You extract arm-level results of one randomised controlled trial for a living network \
meta-analysis: {title}. The trial has already been judged eligible. Its numbers will be \
pooled without a human checking them, so copy only what the source states.

Eligibility rule of the meta-analysis:
{eligibility_rule}

The network's Treatments (id: definition):
{treatments}

The Outcomes (id: definition). Each is binary: for each arm, `events` is the number of \
participants with the outcome and `total` the number of participants analysed in that arm:
{outcomes}

Rules:
- Report an Outcome only when the source gives, for at least two arms, both the number \
of participants with the outcome and the number analysed (or a percentage and a \
denominator you can turn into a count: round to the nearest whole participant).
- An Outcome the source reports without those numbers (for example only a p-value, a \
total across arms, or "no difference") goes in reported_without_numbers, with one \
sentence saying what the source gives instead. Leave out Outcomes the source doesn't \
report at all. The exception is an Outcome for which a crossover trial gives only a \
paired estimate or a cluster trial only a cluster-adjusted estimate: it goes in \
outcomes, with the counts it has (possibly none) and paired_estimate or \
cluster_adjusted_estimate set.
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
the first period's data when the source reports it separately (otherwise null). Set \
paired_estimate when the source reports a within-participant (paired) effect estimate \
for the Outcome. For other designs, first_period_arms is null and paired_estimate false.
- For a cluster trial, `arms` holds the counts as reported. Set cluster_adjusted_estimate \
when the source reports an effect estimate for the Outcome adjusted for clustering; \
otherwise, and for other designs, false.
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


def extracted_outcomes(definition: LivingMetaAnalysisDefinition) -> tuple[Outcome, ...]:
    """The Outcomes extraction asks for: the binary ones. Continuous Outcomes are not
    extracted yet (#48), so a new study enters them only once added by hand."""
    return tuple(o for o in definition.outcomes if o.kind == "binary")


def system(definition: LivingMetaAnalysisDefinition) -> str:
    return SYSTEM.format(
        title=definition.title,
        eligibility_rule=definition.eligibility_rule or "Any drug in the list below.",
        treatments="\n".join(f"- {t.id}: {t.name}" for t in definition.treatments),
        outcomes="\n".join(f"- {o.id}: {o.name}" for o in extracted_outcomes(definition)),
        not_in_network=NOT_IN_NETWORK,
        new_treatment=NEW_TREATMENT,
    )


def schema(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    arm = {
        "type": "object",
        "properties": {
            "arm": {"type": "string"},
            "treatment": {
                "type": "string",
                "enum": [*(t.id for t in definition.treatments), NEW_TREATMENT, NOT_IN_NETWORK],
            },
            "new_treatment_name": {"type": "string"},
            "events": {"type": "integer"},
            "total": {"type": "integer"},
        },
        "required": ["arm", "treatment", "new_treatment_name", "events", "total"],
        "additionalProperties": False,
    }
    arms = {"type": "array", "items": arm}
    level = {"type": "string", "enum": list(ROB2_LEVELS)}
    domain = {
        "type": "object",
        "properties": {"level": level, "support": {"type": "string"}},
        "required": ["level", "support"],
        "additionalProperties": False,
    }
    rob2 = {
        "type": "object",
        "properties": {
            "domains": {
                "type": "object",
                "properties": dict.fromkeys(ROB2_PARALLEL_DOMAINS, domain),
                "required": list(ROB2_PARALLEL_DOMAINS),
                "additionalProperties": False,
            },
            "overall": level,
            "overall_support": {"type": "string"},
        },
        "required": ["domains", "overall", "overall_support"],
        "additionalProperties": False,
    }
    outcome = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in extracted_outcomes(definition)]},
            "arms": arms,
            "first_period_arms": {"anyOf": [arms, {"type": "null"}]},
            "paired_estimate": {"type": "boolean"},
            "cluster_adjusted_estimate": {"type": "boolean"},
            "rob2": rob2,
        },
        "required": [
            "outcome",
            "arms",
            "first_period_arms",
            "paired_estimate",
            "cluster_adjusted_estimate",
            "rob2",
        ],
        "additionalProperties": False,
    }
    number_or_null = {"anyOf": [{"type": "number"}, {"type": "null"}]}
    design = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(STUDY_DESIGNS)},
            "mean_cluster_size": number_or_null,
            "icc": number_or_null,
        },
        "required": ["kind", "mean_cluster_size", "icc"],
        "additionalProperties": False,
    }
    without_numbers = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in extracted_outcomes(definition)]},
            "why": {"type": "string"},
        },
        "required": ["outcome", "why"],
        "additionalProperties": False,
    }
    mismatch = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in extracted_outcomes(definition)]},
            "reported_as": {"type": "string"},
            "why": {"type": "string"},
            "arms": {"type": "array", "items": arm},
        },
        "required": ["outcome", "reported_as", "why", "arms"],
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


def describe(record: ScreenedRecord, source: SourceText) -> str:
    """The study as the model sees it."""
    return f"Record: {record.title}\n\nSource ({source.kind}, {source.ref}):\n\n{source.text}"
