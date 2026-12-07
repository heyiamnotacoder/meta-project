"""The extraction Tuning Run (#99, ADR-0025): any extraction Prompt Set, scored on fixed
studies against data checked by people.

Each study is extracted from its record's best source text with the chosen Prompt Set,
exactly as the daily run would (`extraction.extract`), and the result is scored against
each reference it belongs to (`score_extraction`, `score_rob_agreement`): the reference
extraction of the post-Seed studies (#98), and the Seed's own data for the Seed studies of
the back-test sets (#22). Nothing is searched and nothing is written to the evidence store.

Held-out studies are scored only with a locked Prompt Set, so the score the paper reports
comes from studies no candidate was tuned on.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from meta_project import extraction
from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._blind_extraction import NotExtracted, extract_pair, rob_pairs
from meta_project.benchmark._extraction_agreement import (
    ExtractionAgreementScore,
    ExtractionPair,
    score_extraction,
)
from meta_project.benchmark._rob_agreement import RobAgreementScore, score_rob_agreement
from meta_project.evidence import IncludedStudy, LivingMetaAnalysisDefinition, ScreenedRecord
from meta_project.llm import LlmClient
from meta_project.prompt_registry import PromptRegistry
from meta_project.retrieval import Retriever

ReferenceKind = Literal["reference_extraction", "seed"]


@dataclass(frozen=True)
class TuningStudy:
    label: str
    reference: IncludedStudy
    """The data the pipeline's extraction is scored against."""
    record: ScreenedRecord | None
    """The record to extract it from; None when there is none to use, with why in
    `unavailable`."""
    unavailable: str | None = None


@dataclass(frozen=True)
class ExtractionReference:
    """One reference's studies: a reference extraction's, or a Seed's."""

    kind: ReferenceKind
    source: str
    """What the reference is, as the report names it: a Seed's citation, or the reference
    extraction's folder."""
    studies: tuple[TuningStudy, ...]


@dataclass(frozen=True)
class ReferenceScore:
    kind: ReferenceKind
    source: str
    extraction: ExtractionAgreementScore
    not_extracted: tuple[NotExtracted, ...]
    rob: RobAgreementScore


@dataclass(frozen=True)
class ExtractionTuningResult:
    definition: LivingMetaAnalysisDefinition
    prompt_set: extraction.ExtractionVersion
    locked: bool
    """Whether the Prompt Set was a released one, exactly as locked."""
    held_out: bool
    """Whether these were the held-out studies."""
    ran_on: date
    scores: tuple[ReferenceScore, ...]


def run_extraction_tuning(
    definition: LivingMetaAnalysisDefinition,
    references: Sequence[ExtractionReference],
    prompt_set: extraction.PromptSet,
    llm: LlmClient,
    retriever: Retriever,
    ran_on: date,
    *,
    held_out: bool = False,
    prompt_sets: PromptRegistry[extraction.PromptSet] = extraction.PROMPT_SETS,
) -> ExtractionTuningResult:
    """Extract every study of `references` with `prompt_set` and score each reference.

    Pass `held_out` for the held-out studies: refused unless `prompt_set` is locked in
    `prompt_sets`. To carry on after a stop, pass an `llm` that keeps its replies
    (`RecordedReplies`): extraction is redone from them without asking the model again."""
    locked = prompt_sets.is_locked(prompt_set)
    if held_out and not locked:
        raise BenchmarkError(
            f"{prompt_set.id} is not locked: held-out studies are scored only with a locked "
            "Prompt Set (ADR-0025)"
        )
    scores = tuple(
        _score(reference, definition, prompt_set, llm, retriever, ran_on)
        for reference in references
    )
    return ExtractionTuningResult(definition, prompt_set.version, locked, held_out, ran_on, scores)


def _score(
    reference: ExtractionReference,
    definition: LivingMetaAnalysisDefinition,
    prompt_set: extraction.PromptSet,
    llm: LlmClient,
    retriever: Retriever,
    today: date,
) -> ReferenceScore:
    pairs: list[ExtractionPair] = []
    not_extracted: list[NotExtracted] = []
    for study in reference.studies:
        if study.record is None:
            not_extracted.append(NotExtracted(study.label, "", study.unavailable or "No record."))
            continue
        found = extract_pair(
            study.label,
            study.record,
            study.reference,
            definition,
            retriever,
            llm,
            today,
            prompt_set,
        )
        if isinstance(found, NotExtracted):
            not_extracted.append(found)
        else:
            pairs.append(found)
    return ReferenceScore(
        kind=reference.kind,
        source=reference.source,
        extraction=score_extraction(pairs),
        not_extracted=tuple(not_extracted),
        rob=score_rob_agreement(rob_pairs(pairs)),
    )
