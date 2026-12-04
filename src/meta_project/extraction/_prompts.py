"""The extraction prompt. Changing any text here, the schema or the effort level is a new
prompt set: bump `PROMPT_SET` so every Included Study still names what extracted it."""

from typing import Any

from meta_project.evidence import LivingMetaAnalysisDefinition, ScreenedRecord
from meta_project.llm import Effort
from meta_project.retrieval import SourceText

PROMPT_SET = "extraction-3"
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
report at all.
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
- `arm` is the arm's name as the source gives it.
- study_label is the trial's acronym or name, as the source gives it, or "First author \
year" when it has none."""


def system(definition: LivingMetaAnalysisDefinition) -> str:
    return SYSTEM.format(
        title=definition.title,
        eligibility_rule=definition.eligibility_rule or "Any drug in the list below.",
        treatments="\n".join(f"- {t.id}: {t.name}" for t in definition.treatments),
        outcomes="\n".join(f"- {o.id}: {o.name}" for o in definition.outcomes),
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
    outcome = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in definition.outcomes]},
            "arms": {"type": "array", "items": arm},
        },
        "required": ["outcome", "arms"],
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
    mismatch = {
        "type": "object",
        "properties": {
            "outcome": {"type": "string", "enum": [o.id for o in definition.outcomes]},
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
            "outcomes": {"type": "array", "items": outcome},
            "outcome_mismatches": {"type": "array", "items": mismatch},
            "reported_without_numbers": {"type": "array", "items": without_numbers},
            "unmapped_arms": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "study_label",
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
