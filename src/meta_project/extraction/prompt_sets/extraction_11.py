"""extraction-11: extraction-10 plus the protocol's extraction rule (#100).

The reference extraction (#98) takes each Outcome's data by the protocol's rules: its
time window, analysis set, instruments and how arms map to Treatments. extraction-10 sees
only each Outcome's one-line name and takes the trial's own primary time point, so it
picks another visit, instrument or threshold wherever the two differ. This set sends the
Living Meta-analysis's `extraction_rule`, the protocol's text, as screening sends the
eligibility rule (ADR-0029), and takes the time point and analysis from it. Everything
else is extraction-10's, word for word.
"""

from meta_project.evidence import LivingMetaAnalysisDefinition
from meta_project.extraction._prompt_set import PromptSet
from meta_project.extraction.prompt_sets import extraction_9, extraction_10

_TIME_POINT = (
    "- Use the primary timepoint of the Outcome as the trial defines it, and the analysis of "
    "all randomised participants when the source gives more than one.\n"
)
_BY_RULE = (
    "- Take each Outcome's time point, analysis set and instrument from the protocol's rules "
    "above. Where they leave a choice open, use the trial's primary time point and the "
    "analysis of all randomised participants. Where they say more than these rules (how to "
    "turn a percentage into a count, which scale counts as the Outcome's), follow them.\n"
)
_WITHOUT_RULE = (
    "- Use the trial's primary time point for the Outcome, and the analysis of all "
    "randomised participants when the source gives more than one.\n"
)
_OUTCOMES_HEADING = "The Outcomes (id: definition (kind))."
_RULE_SECTION = "The protocol's rules for the data each Outcome takes:\n{rule}\n\n"


def system(definition: LivingMetaAnalysisDefinition) -> str:
    text = extraction_10.system(definition)
    assert text.count(_TIME_POINT) == 1 and text.count(_OUTCOMES_HEADING) == 1
    rule = definition.extraction_rule
    if rule is None:
        return text.replace(_TIME_POINT, _WITHOUT_RULE)
    text = text.replace(_TIME_POINT, _BY_RULE)
    return text.replace(_OUTCOMES_HEADING, _RULE_SECTION.format(rule=rule) + _OUTCOMES_HEADING)


PROMPT_SET = PromptSet(
    id="extraction-11",
    model=extraction_10.PROMPT_SET.model,
    effort=extraction_9.EFFORT,
    system=system,
    schema=extraction_10.schema,
    describe=extraction_9.describe,
)
