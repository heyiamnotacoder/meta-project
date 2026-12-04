"""One eligible record's source text -> one Included Study, with its provenance."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from meta_project.evidence import (
    STUDY_DESIGNS,
    ExtractionProvenance,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    ReportedWithoutData,
    ScreenedRecord,
)
from meta_project.evidence import StudyDesign as DesignKind
from meta_project.extraction import _prompts
from meta_project.extraction._design_rules import (
    DEFAULT_WITHIN_PARTICIPANT_ICC,
    ClusterDesign,
    CrossoverDesign,
    ParallelDesign,
    ReportedArm,
    ReportedOutcome,
    StudyDesign,
    WithinParticipantDesign,
    apply_design_rules,
    describe,
)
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
    """Extract `record`'s arm-level data from `source`, then apply the design rules.

    The study enters the Outcomes it reports usable arms for; an Outcome its design makes
    unusable is kept as reported without data. Raises `LlmError` when the model declines
    or gives no usable answer, so nothing is included from it.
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
    reported: dict[str, ReportedOutcome] = {}
    for outcome in definition.outcomes:  # definition order, the first answer for each
        raw = next((o for o in raw_outcomes if _get(o, "outcome") == outcome.id), None)
        parsed = None if raw is None else _reported_outcome(raw, treatment_ids)
        if parsed is not None:
            reported[outcome.id] = parsed
    kind, design = _design(data.get("design"), record.id)
    applied = apply_design_rules(design, reported)
    label = data.get("study_label")
    unmapped = data.get("unmapped_arms")
    return Extraction(
        study=IncludedStudy(
            id=record.id.replace(":", "-"),
            label=label.strip() if isinstance(label, str) and label.strip() else record.title,
            outcomes=applied.outcomes,
            reported_without_data={
                outcome_id: ReportedWithoutData("unusable-design", reason)
                for outcome_id, reason in applied.unusable.items()
            },
            pmid=record.pmid,
            doi=record.doi,
            registry_ids=record.registry_ids,
            report="registry_result" if record.kind == "registry_result" else "journal_publication",
            design=kind,
            extraction=ExtractionProvenance(
                record=record.id,
                source_kind=source.kind,
                source_ref=source.ref,
                extracted_on=today,
                pipeline_version=version.label,
                model=reply.model,
                notes={
                    outcome_id: _sentence("; ".join(describe(a) for a in adjustments))
                    for outcome_id, adjustments in applied.adjustments.items()
                },
            ),
        ),
        unmapped_arms=tuple(str(a) for a in unmapped) if isinstance(unmapped, list) else (),
    )


def _design(raw: object, record_id: str) -> tuple[DesignKind, StudyDesign]:
    """The study's design, or `LlmError`: without it no design rule can be applied.

    A cluster size or ICC outside its range (an ICC of 5 meant as 5%) counts as not
    reported, so the rule falls back as it would for a trial that left it out."""
    kind = _get(raw, "kind")
    match kind:
        case "parallel":
            return kind, ParallelDesign()
        case "crossover":
            return kind, CrossoverDesign()
        case "within-participant":
            return kind, WithinParticipantDesign(icc=DEFAULT_WITHIN_PARTICIPANT_ICC)
        case "cluster":
            size = _number(_get(raw, "mean_cluster_size"))
            icc = _number(_get(raw, "icc"))
            return kind, ClusterDesign(
                mean_cluster_size=size if size is not None and size >= 1 else None,
                icc=icc if icc is not None and 0 <= icc <= 1 else None,
            )
    raise LlmError(
        f"{record_id}: the extraction gives no known design ({kind!r}, not one of "
        f"{', '.join(STUDY_DESIGNS)})"
    )


def _reported_outcome(raw: object, treatment_ids: set[str]) -> ReportedOutcome | None:
    """One Outcome as the model reports it, or None when its numbers are impossible."""
    arms = _reported_arms(_get(raw, "arms"), treatment_ids)
    first_period = _get(raw, "first_period_arms")
    first_period_arms = (
        None if first_period is None else _reported_arms(first_period, treatment_ids)
    )
    if arms is None or (first_period is not None and first_period_arms is None):
        return None
    return ReportedOutcome(
        arms=arms,
        first_period_arms=first_period_arms,
        paired_estimate=_get(raw, "paired_estimate") is True,
        cluster_adjusted_estimate=_get(raw, "cluster_adjusted_estimate") is True,
    )


def _reported_arms(raw_arms: object, treatment_ids: set[str]) -> tuple[ReportedArm, ...] | None:
    """The arms as reported, or None when a count is impossible, which leaves the Outcome
    out rather than guessing. An arm on an unknown Treatment is outside the network."""
    if not isinstance(raw_arms, Sequence) or isinstance(raw_arms, str):
        return None
    arms: list[ReportedArm] = []
    for raw in raw_arms:
        treatment, events, total = _get(raw, "treatment"), _get(raw, "events"), _get(raw, "total")
        in_network = treatment in treatment_ids
        try:
            if not (isinstance(events, int) and isinstance(total, int)) or total == 0:
                raise ValueError("counts are not whole numbers of participants")
            arms.append(
                ReportedArm(
                    label=_arm_label(raw, treatment),
                    treatment=treatment if in_network else None,
                    events=events,
                    total=total,
                )
            )
        except ValueError:
            if in_network:
                return None
            # An arm outside the network is never analysed: its numbers cost nothing.
    return tuple(arms)


def _arm_label(raw: object, treatment: object) -> str:
    for name in (_get(raw, "arm"), treatment):
        if isinstance(name, str) and name.strip():
            return name.strip()
    return "unnamed arm"


def _sentence(text: str) -> str:
    return f"{text[:1].upper()}{text[1:]}."


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _get(value: object, key: str) -> Any:
    return value.get(key) if isinstance(value, Mapping) else None
