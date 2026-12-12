"""extraction-12: extraction-11 plus two sentences (#100).

Under extraction-11 most remaining disagreements were data the model held for a person
although its measure fits the Outcome: a subgroup title its own denominators contradict, a
registry spread or itch scale whose label is unclear, an adverse event the source says no
participant had. Held data is not pooled, so each counts as not extracted. This set says
that only a measure that differs goes to a person, and that "no participant had it" is a
count of zero. Everything else is extraction-11's, word for word. Candidate 2 also
clarifies each pilot's extraction rule; that is the definition's text, which every set
from extraction-11 on reads (ADR-0032).
"""

from meta_project.evidence import LivingMetaAnalysisDefinition
from meta_project.extraction._prompt_set import PromptSet
from meta_project.extraction.prompt_sets import extraction_10, extraction_11

_AFTER_COUNT = "denominator you can turn into a count: round to the nearest whole participant)."
ZERO_EVENTS = (
    " A source that says no participant in an arm had the outcome gives 0 events for that "
    "arm, out of its number analysed."
)
_AFTER_MISMATCH = "A person decides where they go."
HOLD_ONLY_A_DIFFERING_MEASURE = (
    " Use it only for a measure that differs. Data whose measure fits the Outcome goes in "
    "outcomes even when a label is unclear (a subgroup title, an unnamed spread, a scale's "
    "name), as long as the source's own numbers or definitions, or the protocol's rules, "
    "settle it."
)
assert extraction_10.SYSTEM.count(_AFTER_COUNT) == 1
assert extraction_10.SYSTEM.count(_AFTER_MISMATCH) == 1


def system(definition: LivingMetaAnalysisDefinition) -> str:
    text = extraction_11.system(definition)
    text = text.replace(_AFTER_COUNT, _AFTER_COUNT + ZERO_EVENTS)
    return text.replace(_AFTER_MISMATCH, _AFTER_MISMATCH + HOLD_ONLY_A_DIFFERING_MEASURE)


PROMPT_SET = PromptSet(
    id="extraction-12",
    model=extraction_11.PROMPT_SET.model,
    effort=extraction_11.PROMPT_SET.effort,
    system=system,
    schema=extraction_11.PROMPT_SET.schema,
    describe=extraction_11.PROMPT_SET.describe,
)
