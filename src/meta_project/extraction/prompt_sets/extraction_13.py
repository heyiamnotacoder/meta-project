"""extraction-13: extraction-12 plus three sentences (#100).

Under extraction-12 the model still held data the protocol's rules settle. It read the
visit the rules choose as "another timepoint" when a closer visit gave the Outcome only in
a form it can't use; it held an adverse event the source names by one of the terms an
Outcome's definition lists because the source did not name them all; and it held a "none
occurred" stated over the whole trial because the Outcome's period is shorter. This set
says that the rules choose among the visits that give usable numbers, that one listed
event meets a list, and that none over a longer period is none over a shorter one.
Everything else is extraction-12's, word for word.
"""

from meta_project.evidence import LivingMetaAnalysisDefinition
from meta_project.extraction._prompt_set import PromptSet
from meta_project.extraction.prompt_sets import extraction_12

_AFTER_ZERO_EVENTS = extraction_12.ZERO_EVENTS
NONE_OVER_A_LONGER_PERIOD = (
    " None over a longer period that contains the Outcome's period is none over it too."
)
_AFTER_HOLD = extraction_12.HOLD_ONLY_A_DIFFERING_MEASURE
RULES_CHOOSE_THE_VISIT = (
    " The visit the protocol's rules choose is not a different timepoint: a visit reports "
    "an Outcome only when it gives numbers the Outcome can use, and the rules choose among "
    "those visits."
)
ANY_LISTED_EVENT = (
    " An Outcome defined by a list of events (participants with any of them) is met by a "
    "source that reports one of them."
)


def system(definition: LivingMetaAnalysisDefinition) -> str:
    text = extraction_12.system(definition)
    text = text.replace(_AFTER_ZERO_EVENTS, _AFTER_ZERO_EVENTS + NONE_OVER_A_LONGER_PERIOD)
    return text.replace(_AFTER_HOLD, _AFTER_HOLD + RULES_CHOOSE_THE_VISIT + ANY_LISTED_EVENT)


PROMPT_SET = PromptSet(
    id="extraction-13",
    model=extraction_12.PROMPT_SET.model,
    effort=extraction_12.PROMPT_SET.effort,
    system=system,
    schema=extraction_12.PROMPT_SET.schema,
    describe=extraction_12.PROMPT_SET.describe,
)
