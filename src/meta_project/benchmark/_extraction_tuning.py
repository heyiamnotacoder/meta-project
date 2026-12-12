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

Split = Literal["tuning", "held-out"]
"""Which studies a run scores: the tuning ones, or the held-out ones (scored once, with a
locked Prompt Set)."""
SPLITS: tuple[Split, ...] = ("tuning", "held-out")


@dataclass(frozen=True)
class Unavailable:
    """Why a study has no record to extract it from."""

    reason: str


@dataclass(frozen=True)
class TuningStudy:
    label: str
    reference: IncludedStudy
    """The data the pipeline's extraction is scored against."""
    record: ScreenedRecord | Unavailable
    """The record to extract it from, or why there is none."""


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
    version: extraction.ExtractionVersion
    """The Prompt Set and model that extracted."""
    locked: bool
    """Whether the Prompt Set was a released one, exactly as locked."""
    studies: Split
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
    studies: Split = "tuning",
    prompt_sets: PromptRegistry[extraction.PromptSet] = extraction.PROMPT_SETS,
) -> ExtractionTuningResult:
    """Extract every study of `references` with `prompt_set` and score each reference.

    The held-out `studies` are refused unless `prompt_set` is locked in `prompt_sets`. To
    carry on after a stop, pass an `llm` that keeps its replies (`RecordedReplies`):
    extraction is redone from them without asking the model again."""
    refuse_unlocked_held_out(prompt_set, studies, prompt_sets)
    scores = tuple(
        _score(reference, definition, prompt_set, llm, retriever, ran_on)
        for reference in references
    )
    locked = prompt_sets.is_locked(prompt_set)
    return ExtractionTuningResult(definition, prompt_set.version, locked, studies, ran_on, scores)


def refuse_unlocked_held_out(
    prompt_set: extraction.PromptSet,
    studies: Split,
    prompt_sets: PromptRegistry[extraction.PromptSet] = extraction.PROMPT_SETS,
) -> None:
    """Held-out studies are scored only with a locked Prompt Set (ADR-0025)."""
    if studies == "held-out" and not prompt_sets.is_locked(prompt_set):
        raise BenchmarkError(
            f"{prompt_set.id} is not locked: held-out studies are scored only with a locked "
            "Prompt Set (ADR-0025)"
        )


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
        if isinstance(study.record, Unavailable):
            not_extracted.append(NotExtracted(study.label, None, study.record.reason))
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
