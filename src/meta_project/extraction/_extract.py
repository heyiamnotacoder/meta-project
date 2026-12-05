"""One eligible record's source text -> one Included Study, with its provenance, and a new
Treatment for each eligible drug not yet in the network. The design rules (ADR-0006) turn
the arms the study reports into the arms it is analysed with."""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from meta_project.evidence import (
    ROB2_LEVELS,
    ROB2_PARALLEL_DOMAINS,
    STUDY_DESIGNS,
    ArmCount,
    ExtractionProvenance,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    OutcomeMismatch,
    ReportedWithoutData,
    RoB2Judgement,
    RoB2Level,
    ScreenedRecord,
    Treatment,
    treatment_name_key,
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


EXTRACTION_VERSION = ExtractionVersion(prompt_set=_prompts.PROMPT_SET, model="claude-opus-5-5")


@dataclass(frozen=True)
class Extraction:
    study: IncludedStudy
    new_treatments: tuple[Treatment, ...]
    """Eligible drugs not yet in the network, at its level of detail, that `study`'s arms
    use. The caller adds them to the network with the study (ADR-0012)."""
    unmapped_arms: tuple[str, ...]
    """Arms on drugs that don't meet the eligibility rule, as the source names them."""
    mismatches: tuple[OutcomeMismatch, ...] = ()
    """Data the source may define differently from the Outcome it is closest to. It is
    not in `study`: only the Maintainer can say where it goes (an Escalation, #17)."""


def extract(
    record: ScreenedRecord,
    source: SourceText,
    definition: LivingMetaAnalysisDefinition,
    llm: LlmClient,
    today: date,
) -> Extraction:
    """Extract `record`'s arm-level data from `source`, then apply the design rules.

    The study enters only the Outcomes with at least two analysable arms; one its design
    makes unusable is recorded as reported without data, with the reason. Outcomes the source
    reports without usable numbers are recorded as "reported, data not extractable". An
    arm on an eligible drug new to the network gets a new Treatment, named by the model at
    the network's level of detail; one whose name matches a Treatment already there maps
    to it. Data the model flags as defined differently from its Outcome is kept apart, on
    the Network's own Treatments only. Raises `LlmError` when the model declines or gives
    no usable answer, so nothing is included from it.
    """
    version = EXTRACTION_VERSION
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
    kind, design = _design(data.get("design"), record.id)
    treatments = _TreatmentMap(definition.treatments)
    reported: dict[str, ReportedOutcome] = {}
    unusable: dict[str, ReportedWithoutData] = {}
    rob2: dict[str, RoB2Judgement] = {}
    for outcome in _prompts.extracted_outcomes(definition):  # definition order, first answer
        raw = next((o for o in raw_outcomes if _get(o, "outcome") == outcome.id), None)
        parsed = None if raw is None else _reported_outcome(raw, treatments)
        if isinstance(parsed, ReportedWithoutData):
            unusable[outcome.id] = parsed
        elif parsed is not None:
            reported[outcome.id] = parsed
            if (judgement := _rob2(_get(raw, "rob2"))) is not None:
                rob2[outcome.id] = judgement
    applied = apply_design_rules(design, reported)
    outcomes = {o: arms for o, arms in applied.outcomes.items() if len(arms) >= 2}
    unusable |= {
        o: ReportedWithoutData("unusable-design", reason) for o, reason in applied.unusable.items()
    }
    label = data.get("study_label")
    unmapped = data.get("unmapped_arms")
    return Extraction(
        study=IncludedStudy(
            id=record.id.replace(":", "-"),
            label=label.strip() if isinstance(label, str) and label.strip() else record.title,
            outcomes=outcomes,
            reported_without_data={
                **_without_numbers(data.get("reported_without_numbers"), definition, outcomes),
                **unusable,
            },
            pmid=record.pmid,
            doi=record.doi,
            registry_ids=record.registry_ids,
            report="registry_result" if record.kind == "registry_result" else "journal_publication",
            design=kind,
            rob2={o: judgement for o, judgement in rob2.items() if o in outcomes},
            extraction=ExtractionProvenance(
                record=record.id,
                source_kind=source.kind,
                source_ref=source.ref,
                extracted_on=today,
                pipeline_version=version.label,
                model=reply.model,
                notes={
                    o: _sentence("; ".join(describe(a) for a in adjustments))
                    for o, adjustments in applied.adjustments.items()
                    if o in outcomes
                },
            ),
        ),
        new_treatments=treatments.used_new(outcomes),
        unmapped_arms=tuple(str(a) for a in unmapped) if isinstance(unmapped, list) else (),
        mismatches=_mismatches(
            data.get("outcome_mismatches"), definition, design, {*outcomes, *unusable}
        ),
    )


def _mismatches(
    raw: object,
    definition: LivingMetaAnalysisDefinition,
    design: StudyDesign,
    reported: Collection[str],
) -> tuple[OutcomeMismatch, ...]:
    """The flagged data, one per Outcome, on Treatments already in the network and after
    the design rules, as it would be pooled. An Outcome the source already reports as
    defined keeps that, and its flag is dropped; so is flagged data that could not be
    pooled anyway."""
    outcome_ids = {o.id for o in _prompts.extracted_outcomes(definition)}
    existing = {t.id for t in definition.treatments}
    found: dict[str, OutcomeMismatch] = {}
    for item in raw if isinstance(raw, list) else ():
        outcome, reported_as, why = (_get(item, k) for k in ("outcome", "reported_as", "why"))
        if outcome not in outcome_ids or outcome in reported or outcome in found:
            continue
        if not (isinstance(reported_as, str) and isinstance(why, str)):
            continue
        raw_arms = _get(item, "arms")
        in_network = (
            [a for a in raw_arms if _get(a, "treatment") in existing]
            if isinstance(raw_arms, list)
            else []
        )
        arms = _reported_arms(in_network, _TreatmentMap(definition.treatments))
        if arms is None or isinstance(arms, ReportedWithoutData):
            continue
        flagged = ReportedOutcome(
            arms=arms,
            first_period_arms=None,
            paired_estimate=False,
            cluster_adjusted_estimate=False,
        )
        pooled = apply_design_rules(design, {str(outcome): flagged}).outcomes.get(str(outcome), ())
        if len(pooled) >= 2:
            found[str(outcome)] = OutcomeMismatch(
                str(outcome), reported_as.strip(), why.strip(), pooled
            )
    return tuple(found.values())


class _TreatmentMap:
    """The model's arm labels -> Treatment ids, creating a Treatment for a new drug."""

    def __init__(self, existing: Sequence[Treatment]) -> None:
        self._ids = {t.id for t in existing}
        self._by_name = {t.name_key: t.id for t in existing}
        self._new: dict[str, Treatment] = {}

    def resolve(self, treatment: object, new_name: object) -> str | None:
        """The Treatment id of one arm, or None when it is outside the network."""
        if treatment in self._ids:
            return str(treatment)
        if treatment != _prompts.NEW_TREATMENT or not isinstance(new_name, str):
            return None
        name = " ".join(new_name.split())
        if not name:
            return None
        if (known := self._by_name.get(treatment_name_key(name))) is not None:
            return known
        new = Treatment(id=self._free_id(name), name=name)
        self._new[new.id] = new
        self._ids.add(new.id)
        self._by_name[new.name_key] = new.id
        return new.id

    def used_new(self, outcomes: Mapping[str, tuple[ArmCount, ...]]) -> tuple[Treatment, ...]:
        """The new Treatments that an arm kept in `outcomes` uses, in order of creation."""
        used = {arm.treatment for arms in outcomes.values() for arm in arms}
        return tuple(t for t in self._new.values() if t.id in used)

    def _free_id(self, name: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") or "treatment"
        candidate, n = base, 1
        while candidate in self._ids:
            n += 1
            candidate = f"{base}-{n}"
        return candidate


def _without_numbers(
    raw: object,
    definition: LivingMetaAnalysisDefinition,
    with_data: Mapping[str, tuple[ArmCount, ...]],
) -> dict[str, ReportedWithoutData]:
    """Outcomes reported without usable numbers. An Outcome that has data is never one."""
    outcome_ids = {o.id for o in _prompts.extracted_outcomes(definition)}
    without: dict[str, ReportedWithoutData] = {}
    for item in raw if isinstance(raw, list) else ():
        outcome, why = _get(item, "outcome"), _get(item, "why")
        if outcome in outcome_ids and outcome not in with_data and outcome not in without:
            detail = why.strip() if isinstance(why, str) and why.strip() else _NO_DETAIL
            without[str(outcome)] = ReportedWithoutData("data-not-extractable", detail)
    return without


_NO_DETAIL = "The source reports it without numbers that can be used."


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


def _reported_outcome(
    raw: object, treatments: _TreatmentMap
) -> ReportedOutcome | ReportedWithoutData | None:
    """One Outcome as the source reports it; "data not extractable" when its numbers
    can't be used; None when it has no list of arms."""
    arms = _reported_arms(_get(raw, "arms"), treatments)
    if arms is None or isinstance(arms, ReportedWithoutData):
        return arms
    first_period = _get(raw, "first_period_arms")
    first_period_arms = None if first_period is None else _reported_arms(first_period, treatments)
    if isinstance(first_period_arms, ReportedWithoutData):
        return first_period_arms
    return ReportedOutcome(
        arms=arms,
        first_period_arms=first_period_arms,
        paired_estimate=_get(raw, "paired_estimate") is True,
        cluster_adjusted_estimate=_get(raw, "cluster_adjusted_estimate") is True,
    )


def _reported_arms(
    raw_arms: object, treatments: _TreatmentMap
) -> tuple[ReportedArm, ...] | ReportedWithoutData | None:
    """Every arm as reported, in the network or not (the design rules combine and drop
    them); "data not extractable" when a count in the network is impossible, rather than
    guessing. An arm outside the network is never analysed, so its counts cost nothing."""
    if not isinstance(raw_arms, Sequence) or isinstance(raw_arms, str):
        return None
    arms: list[ReportedArm] = []
    for raw in raw_arms:
        treatment = treatments.resolve(_get(raw, "treatment"), _get(raw, "new_treatment_name"))
        events, total = _get(raw, "events"), _get(raw, "total")
        try:
            if not (isinstance(events, int) and isinstance(total, int)) or total <= 0:
                raise ValueError("counts are not whole numbers of participants")
            arms.append(
                ReportedArm(_arm_label(raw, treatment), treatment, events=events, total=total)
            )
        except ValueError:
            if treatment is not None:
                return _UNUSABLE_NUMBERS
    return tuple(arms)


def _arm_label(raw: object, treatment: str | None) -> str:
    for name in (_get(raw, "arm"), treatment):
        if isinstance(name, str) and name.strip():
            return name.strip()
    return "unnamed arm"


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _sentence(text: str) -> str:
    return f"{text[:1].upper()}{text[1:]}."


_UNUSABLE_NUMBERS = ReportedWithoutData(
    "data-not-extractable", "The numbers reported for its arms are incomplete or inconsistent."
)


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
