"""Extract one study from one record, blind, as the daily run would, for scoring against a
reference: shared by the back-test (#22) and the extraction Tuning Run (#99)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from meta_project import extraction, search
from meta_project.benchmark._extraction_agreement import ExtractionPair
from meta_project.benchmark._rob_agreement import RobPair
from meta_project.evidence import IncludedStudy, LivingMetaAnalysisDefinition, ScreenedRecord
from meta_project.llm import LlmClient, LlmError
from meta_project.retrieval import NoSourceTextError, RetrievalError, Retriever

_NOT_EXTRACTED = (NoSourceTextError, RetrievalError, search.SourceError, LlmError)
"""Failures that would leave a record waiting in the daily run: here the study is listed as
not extracted, and the run goes on. The plan's usage limit and the Spending Cap are not
among them: they stop the whole run, so it can carry on later."""

JOINT_REPORT = (
    "Only a joint report of several trials was included, and extraction gives one study per record."
)


@dataclass(frozen=True)
class NotExtracted:
    study: str
    record: str | None
    """None when there was no record to extract from."""
    reason: str


def extract_pair(
    label: str,
    record: ScreenedRecord,
    reference: IncludedStudy,
    definition: LivingMetaAnalysisDefinition,
    retriever: Retriever,
    llm: LlmClient,
    today: date,
    prompt_set: extraction.PromptSet = extraction.LIVE_PROMPT_SET,
) -> ExtractionPair | NotExtracted:
    """`record`'s study extracted with `prompt_set` from its best source text, beside the
    reference's data for it; or why it couldn't be. Data the model held for the
    Maintainer is scored as not extracted, with why."""
    try:
        source = retriever.retrieve(record)
        found = extraction.extract(record, source, definition, llm, today, prompt_set=prompt_set)
    except _NOT_EXTRACTED as error:
        return NotExtracted(label, record.id, str(error))
    held = {m.outcome: f"Held for the Maintainer: {m.why}" for m in found.mismatches}
    return ExtractionPair(label, record.id, reference, found.study, held)


def rob_pairs(pairs: Sequence[ExtractionPair]) -> list[RobPair]:
    """RoB 2 on every extracted Outcome that both the reference and the pipeline judged."""
    return [
        RobPair(pair.study, outcome, pair.reference.rob2[outcome], pair.pipeline.rob2[outcome])
        for pair in pairs
        for outcome in pair.reference.rob2
        if outcome in pair.pipeline.rob2
    ]
