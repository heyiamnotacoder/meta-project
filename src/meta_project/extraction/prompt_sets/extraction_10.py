"""extraction-10: extraction-9 plus each trial's age group and its ages as stated (#121).

The systemic pilot's protocol analyses trials in adults and trials in children as separate
networks, as its Seed does, and screening keeps trials of any age, so extraction says which
group a trial is in. What follows from it (which network pools the trial) is decided in
code, from the Living Meta-analysis's definition (ADR-0031). Everything else is
extraction-9's, word for word.

Released and locked (ADR-0023): nothing here may change, since Included Studies name it.
A new set is a new file in this package."""

from typing import Any

from meta_project.evidence import AGE_GROUPS, LivingMetaAnalysisDefinition
from meta_project.extraction._prompt_set import NEW_TREATMENT, NOT_IN_NETWORK, PromptSet
from meta_project.extraction.prompt_sets import extraction_9

_BEFORE = "- study_label is the trial's acronym or name"
_AGE_RULE = """\
- age_group: who the trial enrolled, by age. "children" when every participant is under \
18 years old (children, adolescents or both), or most are, as its eligibility criteria and \
baseline characteristics show; "adults" otherwise, including a trial of adults and \
adolescents in which most participants are adults. A trial that states no ages and does \
not describe its participants as children or adolescents is "adults". ages is the \
trial's age range as the source states it (for example "12 to 17 years" or "18 years and \
older"), or null when it states none.
"""
assert extraction_9.SYSTEM.count(_BEFORE) == 1
SYSTEM = extraction_9.SYSTEM.replace(_BEFORE, _AGE_RULE + _BEFORE)

_AGES: dict[str, Any] = {
    "age_group": {"type": "string", "enum": list(AGE_GROUPS)},
    "ages": {"anyOf": [{"type": "string"}, {"type": "null"}]},
}


def system(definition: LivingMetaAnalysisDefinition) -> str:
    return SYSTEM.format(
        title=definition.title,
        eligibility_rule=definition.eligibility_rule or "Any drug in the list below.",
        treatments="\n".join(f"- {t.id}: {t.name}" for t in definition.treatments),
        # extraction-9 is locked, so its private line format is reused as it is.
        outcomes="\n".join(extraction_9._outcome_line(o) for o in definition.outcomes),
        not_in_network=NOT_IN_NETWORK,
        new_treatment=NEW_TREATMENT,
    )


def schema(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    """extraction-9's answer, with the age group and ages after the design."""
    answer = extraction_9.schema(definition)
    properties: dict[str, Any] = {}
    for key, value in answer["properties"].items():
        properties[key] = value
        if key == "design":
            properties |= _AGES
    required = list(answer["required"])
    at = required.index("design") + 1
    return answer | {"properties": properties, "required": [*required[:at], *_AGES, *required[at:]]}


PROMPT_SET = PromptSet(
    id="extraction-10",
    model=extraction_9.PROMPT_SET.model,
    effort=extraction_9.EFFORT,
    system=system,
    schema=schema,
    describe=extraction_9.describe,
)
