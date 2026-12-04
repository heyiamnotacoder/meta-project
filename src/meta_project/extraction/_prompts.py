"""The extraction prompt. Changing any text here, the schema or the effort level is a new
prompt set: bump `PROMPT_SET` so every Included Study still names what extracted it."""

from typing import Any

from meta_project.evidence import (
    ROB2_LEVELS,
    LivingMetaAnalysisDefinition,
    RoB2Domain,
    ScreenedRecord,
)
from meta_project.llm import Effort
from meta_project.retrieval import SourceText

PROMPT_SET = "extraction-2"
EFFORT: Effort = "high"
NOT_IN_NETWORK = "not_in_network"

SYSTEM = """\
You extract arm-level results of one randomised controlled trial for a living network \
meta-analysis: {title}. The trial has already been judged eligible. Its numbers will be \
pooled without a human checking them, so copy only what the source states.

The network's Treatments (id: definition):
{treatments}

The Outcomes (id: definition). Each is binary: for each arm, `events` is the number of \
participants with the outcome and `total` the number of participants analysed in that arm:
{outcomes}

Rules:
- Report an Outcome only when the source gives, for at least two arms, both the number \
of participants with the outcome and the number analysed (or a percentage and a \
denominator you can turn into a count: round to the nearest whole participant). Leave \
out every other Outcome.
- Use the primary timepoint of the Outcome as the trial defines it, and the analysis of \
all randomised participants when the source gives more than one.
- Map each arm to the Treatment it matches at the same level of detail (drug and dose). \
Use "{not_in_network}" for an arm whose drug or dose is not in the list, and name that \
arm in unmapped_arms.
- `arm` is the arm's name as the source gives it.
- study_label is the trial's acronym or name, as the source gives it, or "First author \
year" when it has none.

Risk of bias: for each Outcome you report, judge the result you extracted with the Cochrane \
RoB 2 tool for randomised parallel-group trials (a crossover trial's first-period data are \
analysed as a parallel trial). Judge each of the five domains by the tool's signalling \
questions as "low", "some-concerns" or "high", and give its support: one or two sentences \
on what the source says, or does not say, that decides it. When the source is silent on a \
point the tool needs, judge it as the tool says to judge missing information. The overall \
judgement follows the tool: "low" only when every domain is low, "high" when any domain is \
high or several domains have some concerns that together substantially lower confidence \
in the result, and "some-concerns" otherwise."""

ROB2_DOMAIN_ORDER: tuple[RoB2Domain, ...] = (
    "randomisation",
    "deviations_from_intended_interventions",
    "missing_outcome_data",
    "measurement_of_the_outcome",
    "selection_of_the_reported_result",
)
"""The five domains of RoB 2 for parallel trials. Period and carryover is for crossover
trials analysed as such, which the design rules never do (ADR-0006)."""


def system(definition: LivingMetaAnalysisDefinition) -> str:
    return SYSTEM.format(
        title=definition.title,
        treatments="\n".join(f"- {t.id}: {t.name}" for t in definition.treatments),
        outcomes="\n".join(f"- {o.id}: {o.name}" for o in definition.outcomes),
        not_in_network=NOT_IN_NETWORK,
    )


def schema(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    arm = {
        "type": "object",
        "properties": {
            "arm": {"type": "string"},
            "treatment": {
                "type": "string",
                "enum": [*(t.id for t in definition.treatments), NOT_IN_NETWORK],
            },
            "events": {"type": "integer"},
            "total": {"type": "integer"},
        },
        "required": ["arm", "treatment", "events", "total"],
        "additionalProperties": False,
    }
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
                "properties": dict.fromkeys(ROB2_DOMAIN_ORDER, domain),
                "required": list(ROB2_DOMAIN_ORDER),
                "additionalProperties": False,
            },
            "overall": level,
        },
        "required": ["domains", "overall"],
        "additionalProperties": False,
    }
    outcome = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in definition.outcomes]},
            "arms": {"type": "array", "items": arm},
            "rob2": rob2,
        },
        "required": ["outcome", "arms", "rob2"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "study_label": {"type": "string"},
            "outcomes": {"type": "array", "items": outcome},
            "unmapped_arms": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["study_label", "outcomes", "unmapped_arms"],
        "additionalProperties": False,
    }


def describe(record: ScreenedRecord, source: SourceText) -> str:
    """The study as the model sees it."""
    return f"Record: {record.title}\n\nSource ({source.kind}, {source.ref}):\n\n{source.text}"
