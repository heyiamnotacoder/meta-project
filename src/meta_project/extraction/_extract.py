"""One eligible record's source text -> one Included Study, with its provenance."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from meta_project.evidence import (
    ROB2_LEVELS,
    ROB2_PARALLEL_DOMAINS,
    ArmCount,
    ExtractionProvenance,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    RoB2Judgement,
    RoB2Level,
    ScreenedRecord,
)
from meta_project.extraction import _prompts
from meta_project.llm import LlmClient, LlmError, LlmRequest
from meta_project.retrieval import SourceText


@dataclass(frozen=True)
class ExtractionVersion:
    """The model ID plus the prompt-set version that extract arm-level data."""

    prompt_set: str
    model: str

    @property
    def label(self) -> str:
        return f"{self.prompt_set} ({self.model})"


PIPELINE_VERSION = ExtractionVersion(prompt_set=_prompts.PROMPT_SET, model="claude-opus-5-5")


@dataclass(frozen=True)
class Extraction:
    study: IncludedStudy
    unmapped_arms: tuple[str, ...]
    """Arms the model could not map to a Treatment, as the source names them."""


def extract(
    record: ScreenedRecord,
    source: SourceText,
    definition: LivingMetaAnalysisDefinition,
    llm: LlmClient,
    today: date,
) -> Extraction:
    """Extract `record`'s arm-level data from `source`.

    The study enters only the Outcomes with at least two usable arms. Raises `LlmError`
    when the model declines or gives no usable answer, so nothing is included from it.
    """
    version = PIPELINE_VERSION
    reply = llm.complete_json(
        LlmRequest(
            model=version.model,
            system=_prompts.system(definition),
            prompt=_prompts.describe(record, source),
            output_schema=_prompts.schema(definition),
            effort=_prompts.EFFORT,
            subject=record.id,
        )
    )
    data = reply.data
    raw_outcomes = data.get("outcomes")
    if not isinstance(raw_outcomes, list):
        raise LlmError(f"{record.id}: the extraction has no list of outcomes")
    treatment_ids = {t.id for t in definition.treatments}
    outcomes: dict[str, tuple[ArmCount, ...]] = {}
    rob2: dict[str, RoB2Judgement] = {}
    for outcome in definition.outcomes:  # definition order, the first answer for each
        raw = next((o for o in raw_outcomes if _get(o, "outcome") == outcome.id), None)
        arms = None if raw is None else _arm_counts(_get(raw, "arms"), treatment_ids)
        if arms is not None:
            outcomes[outcome.id] = arms
            if (judgement := _rob2(_get(raw, "rob2"))) is not None:
                rob2[outcome.id] = judgement
    label = data.get("study_label")
    unmapped = data.get("unmapped_arms")
    return Extraction(
        study=IncludedStudy(
            id=record.id.replace(":", "-"),
            label=label.strip() if isinstance(label, str) and label.strip() else record.title,
            outcomes=outcomes,
            pmid=record.pmid,
            doi=record.doi,
            registry_ids=record.registry_ids,
            report="registry_result" if record.kind == "registry_result" else "journal_publication",
            rob2=rob2,
            extraction=ExtractionProvenance(
                record=record.id,
                source_kind=source.kind,
                source_ref=source.ref,
                extracted_on=today,
                pipeline_version=version.label,
                model=reply.model,
            ),
        ),
        unmapped_arms=tuple(str(a) for a in unmapped) if isinstance(unmapped, list) else (),
    )


def _arm_counts(raw_arms: object, treatment_ids: set[str]) -> tuple[ArmCount, ...] | None:
    """The analysable arms of one Outcome, or None when it cannot enter the network.

    Arms outside the network are dropped. Two arms on the same Treatment, or a count that
    is impossible, leave the Outcome out rather than guessing; the design rules (#16)
    will combine arms properly.
    """
    if not isinstance(raw_arms, Sequence):
        return None
    arms: list[ArmCount] = []
    for raw in raw_arms:
        treatment, events, total = _get(raw, "treatment"), _get(raw, "events"), _get(raw, "total")
        if treatment not in treatment_ids:
            continue
        if not (isinstance(events, int) and isinstance(total, int) and 0 <= events <= total):
            return None
        if total == 0 or any(arm.treatment == treatment for arm in arms):
            return None
        arms.append(ArmCount(treatment=str(treatment), events=events, total=total))
    return tuple(arms) if len(arms) >= 2 else None


def _rob2(raw: object) -> RoB2Judgement | None:
    """The RoB 2 judgement of one Outcome, or None when any part of it is unusable: the
    Outcome then counts as not yet assessed, which leaves its certainty unrated rather than
    resting on a partial judgement. An overall judgement that breaks the tool's fixed rules
    (low only when every domain is low, high whenever a domain is) is unusable too."""
    domains: dict[str, RoB2Level] = {}
    support: dict[str, str] = {}
    for domain in ROB2_PARALLEL_DOMAINS:
        answer = _get(_get(raw, "domains"), domain)
        level, reason = _get(answer, "level"), _text(_get(answer, "support"))
        if level not in ROB2_LEVELS or reason is None:
            return None
        domains[domain] = cast(RoB2Level, level)
        support[domain] = reason
    overall, overall_support = _get(raw, "overall"), _text(_get(raw, "overall_support"))
    if overall not in ROB2_LEVELS or overall_support is None:
        return None
    levels = set(domains.values())
    if (overall == "low") != (levels == {"low"}) or ("high" in levels and overall != "high"):
        return None
    return RoB2Judgement(
        overall=cast(RoB2Level, overall),
        domains=domains,
        support=support,
        overall_support=overall_support,
    )


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _get(value: object, key: str) -> Any:
    return value.get(key) if isinstance(value, Mapping) else None
