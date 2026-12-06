"""screening-2: the screening Prompt Set the pipeline has run since #13.

Released and locked (ADR-0023): nothing here may change, since ledger entries name it. A
new set is a new file in this package."""

from typing import Any

from meta_project.evidence import ELIGIBILITY_DECISIONS, EXCLUSION_CATEGORIES, TRIAGE_DECISIONS
from meta_project.llm import Effort
from meta_project.screening._prompt_set import PromptSet
from meta_project.search import Record

TRIAGE_EFFORT: Effort = "medium"
ELIGIBILITY_EFFORT: Effort = "high"

TRIAGE_SYSTEM = """\
You do the first, high-recall screen of bibliographic records for a living network \
meta-analysis of randomised controlled trials. A stronger model checks every record you \
pass, so a wrongly passed record costs little and a wrongly excluded trial is lost for good.

The meta-analysis's eligibility rule:
<eligibility_rule>
{rule}
</eligibility_rule>

Answer "exclude" only when the title and abstract make it clear the record cannot meet \
the rule: for example an animal or laboratory study, a different condition, a review, \
editorial or commentary, or a study that is plainly not randomised. Answer "pass" in every \
other case, including when the abstract is missing or the design is unclear. Give a \
one-sentence reason."""

ELIGIBILITY_SYSTEM = """\
You decide whether a bibliographic record is eligible for a living network meta-analysis \
of randomised controlled trials, judging from its title and abstract.

The meta-analysis's eligibility rule:
<eligibility_rule>
{rule}
</eligibility_rule>

Answer one of:
- "include": the record reports a trial that meets the rule.
- "exclude": the record clearly does not meet the rule. Pick the exclusion_category that \
best explains why.
- "uncertain": the record may meet the rule but a human has to decide, for example a \
borderline population, dose or comparator, or an abstract too thin to judge. These \
records are held for a human, so use it for real dilemmas, not as a default.

A ClinicalTrials.gov registry entry with posted results is a trial report: judge the \
trial it describes.

Set exclusion_category to "none" unless the decision is "exclude". Give a reason of one \
or two sentences that names the part of the rule the decision turns on."""

TRIAGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": list(TRIAGE_DECISIONS)},
        "reason": {"type": "string"},
    },
    "required": ["decision", "reason"],
    "additionalProperties": False,
}

ELIGIBILITY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": list(ELIGIBILITY_DECISIONS)},
        "exclusion_category": {"type": "string", "enum": ["none", *EXCLUSION_CATEGORIES]},
        "reason": {"type": "string"},
    },
    "required": ["decision", "exclusion_category", "reason"],
    "additionalProperties": False,
}


def describe(record: Record) -> str:
    """The record as the models see it."""
    lines = [
        f"Title: {record.title}",
        f"Abstract: {record.abstract or 'No abstract available.'}",
    ]
    if record.kind == "registry_result":
        lines.insert(0, "Record type: ClinicalTrials.gov registry entry with posted results")
    if record.registry_ids:
        lines.append(f"Trial registry IDs: {', '.join(record.registry_ids)}")
    return "\n\n".join(lines)


PROMPT_SET = PromptSet(
    id="screening-2",
    triage_model="claude-haiku-5-5",
    triage_effort=TRIAGE_EFFORT,
    triage_system=TRIAGE_SYSTEM,
    triage_schema=TRIAGE_SCHEMA,
    eligibility_model="claude-opus-5-5",
    eligibility_effort=ELIGIBILITY_EFFORT,
    eligibility_system=ELIGIBILITY_SYSTEM,
    eligibility_schema=ELIGIBILITY_SCHEMA,
    describe=describe,
)
