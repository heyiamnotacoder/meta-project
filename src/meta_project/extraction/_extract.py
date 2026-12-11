"""One eligible record's source text -> one Included Study, with its provenance, and a new
Treatment for each eligible drug not yet in the network. The design rules (ADR-0006) turn
the arms the study reports into the arms it is analysed with: counts for a binary Outcome,
means and SDs for a continuous one (ADR-0016)."""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, cast

from meta_project.evidence import (
    AGE_GROUPS,
    ROB2_LEVELS,
    ROB2_PARALLEL_DOMAINS,
    STUDY_DESIGNS,
    AgeGroup,
    ArmCount,
    ArmData,
    ArmMean,
    ContrastData,
    EffectMeasure,
    ExtractionProvenance,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    Outcome,
    OutcomeData,
    OutcomeKind,
    OutcomeMismatch,
    ReportedWithoutData,
    RoB2Judgement,
    RoB2Level,
    ScreenedRecord,
    Treatment,
    study_report,
    treatment_name_key,
    treatments_of,
)
from meta_project.evidence import StudyDesign as DesignKind
from meta_project.extraction._design_rules import (
    DEFAULT_WITHIN_PARTICIPANT_ICC,
    Adjustment,
    ClusterDesign,
    CrossoverDesign,
    EstimateUsed,
    FirstPeriodData,
    ParallelDesign,
    ReportedArm,
    ReportedArms,
    ReportedMeanArm,
    ReportedOutcome,
    StudyDesign,
    WithinParticipantDesign,
    apply_design_rules,
    describe,
)
from meta_project.extraction._estimate import (
    ESTIMATE_MEASURES,
    EstimateMeasure,
    ReportedContrast,
    ReportedEstimate,
    UnusableEstimate,
    on_analysis_scale,
)
from meta_project.extraction._prompt_set import NEW_TREATMENT, PromptSet
from meta_project.extraction._score_type import OtherScore, other_score
from meta_project.extraction._spread import ReportedSpread, SdSource, describe_derived, sd_from
from meta_project.extraction.prompt_sets import PROMPT_SETS
from meta_project.llm import LlmClient, LlmError
from meta_project.retrieval import SourceText

LIVE_PROMPT_SET = PROMPT_SETS.live
EXTRACTION_VERSION = LIVE_PROMPT_SET.version
"""The live set's version: what the daily run's Included Studies name."""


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
    *,
    prompt_set: PromptSet = LIVE_PROMPT_SET,
) -> Extraction:
    """Extract `record`'s arm-level data from `source` with `prompt_set` (the live one
    unless the caller names another, as tuning does), then apply the design rules. The study's
    provenance names the set's version.

    Binary Outcomes get counts and continuous ones means, SDs and participants per arm; an
    SD the source gives only as a standard error or 95% CI is derived, and said so in the
    study's provenance. The study enters only the Outcomes with at least two analysable
    arms; one its design makes unusable is recorded as reported without data, with the
    reason. Outcomes the source reports without usable numbers are recorded as "reported,
    data not extractable". An arm on an eligible drug new to the network gets a new
    Treatment, named by the model at the network's level of detail; one whose name matches a
    Treatment already there maps to it. Data the model flags as defined differently from its
    Outcome is kept apart, on the Network's own Treatments only. Raises `LlmError` when the
    model declines or gives no usable answer, so nothing is included from it.
    """
    version = prompt_set.version
    reply = llm.complete_json(prompt_set.request(record, source, definition))
    data = reply.data
    raw_outcomes = data.get("outcomes")
    if not isinstance(raw_outcomes, list):
        raise LlmError(f"{record.id}: the extraction has no list of outcomes")
    kind, design = _design(data.get("design"), record.id)
    age_group, ages = _age_group(data, record.id)
    treatments = _TreatmentMap(definition.treatments)
    reported: dict[str, ReportedOutcome] = {}
    parsed_outcomes: dict[str, _Parsed] = {}
    unusable: dict[str, ReportedWithoutData] = {}
    rob2: dict[str, RoB2Judgement] = {}
    smd_other_score: dict[str, OtherScore] = {}
    for outcome in definition.outcomes:  # definition order, the first answer for each
        raw = next((o for o in raw_outcomes if _get(o, "outcome") == outcome.id), None)
        parsed = None if raw is None else _reported_outcome(raw, outcome, treatments)
        other = other_score(raw) if outcome.kind == "continuous" else None
        if isinstance(parsed, _Parsed) and other is not None:
            if outcome.effect_measure == "MD":
                parsed = replace(parsed, score_clause=(other.pooled(),))
            else:
                smd_other_score[outcome.id] = other
        if isinstance(parsed, ReportedWithoutData):
            unusable[outcome.id] = parsed
        elif parsed is not None:
            reported[outcome.id] = parsed.outcome
            parsed_outcomes[outcome.id] = parsed
            if (judgement := _rob2(_get(raw, "rob2"))) is not None:
                rob2[outcome.id] = judgement
    applied = apply_design_rules(design, reported)
    analysable = {o: d for o, d in applied.outcomes.items() if len(treatments_of(d)) >= 2}
    notes = {
        o: _note(
            parsed_outcomes[o].derived_for(applied.adjustments.get(o, ())),
            applied.adjustments.get(o, ()),
        )
        for o in analysable
    }
    unusable |= {
        o: ReportedWithoutData("unusable-design", reason) for o, reason in applied.unusable.items()
    }
    # An SMD never pools the other score type: its data goes to the Maintainer instead.
    existing = {t.id for t in definition.treatments}
    other_score_mismatches: list[OutcomeMismatch] = []
    for o, other in smd_other_score.items():
        if o not in analysable:
            continue
        pooled = analysable.pop(o)
        in_network = () if isinstance(pooled, ContrastData) else _arms_on(pooled, existing)
        if len(in_network) >= 2:
            other_score_mismatches.append(
                OutcomeMismatch(o, other.reported_as, other.why, in_network, note=notes[o])
            )
        else:
            unusable[o] = ReportedWithoutData("data-not-extractable", other.why)
    outcomes = analysable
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
            report=study_report(record.kind),
            design=kind,
            age_group=age_group,
            ages=ages,
            rob2={o: judgement for o, judgement in rob2.items() if o in outcomes},
            extraction=ExtractionProvenance(
                record=record.id,
                source_kind=source.kind,
                source_ref=source.ref,
                extracted_on=today,
                pipeline_version=version.label,
                model=reply.model,
                notes={o: note for o, note in notes.items() if note is not None},
            ),
        ),
        new_treatments=treatments.used_new(outcomes),
        unmapped_arms=tuple(str(a) for a in unmapped) if isinstance(unmapped, list) else (),
        mismatches=(
            *other_score_mismatches,
            *_mismatches(
                data.get("outcome_mismatches"),
                definition,
                design,
                {*outcomes, *unusable, *(m.outcome for m in other_score_mismatches)},
            ),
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
    kinds = {o.id: o.kind for o in definition.outcomes}
    existing = {t.id for t in definition.treatments}
    found: dict[str, OutcomeMismatch] = {}
    for item in raw if isinstance(raw, list) else ():
        outcome, reported_as, why = (_get(item, k) for k in ("outcome", "reported_as", "why"))
        if outcome not in kinds or outcome in reported or outcome in found:
            continue
        if not (isinstance(reported_as, str) and isinstance(why, str)):
            continue
        raw_arms = _get(item, "arms")
        in_network = (
            [a for a in raw_arms if _get(a, "treatment") in existing]
            if isinstance(raw_arms, list)
            else []
        )
        parsed = _reported_arms(in_network, kinds[outcome], _TreatmentMap(definition.treatments))
        if parsed is None or isinstance(parsed, ReportedWithoutData):
            continue
        arms, derived = parsed
        applied = apply_design_rules(design, {str(outcome): ReportedOutcome(arms)})
        pooled = applied.outcomes.get(str(outcome), ())
        if not isinstance(pooled, ContrastData) and len(pooled) >= 2:
            found[str(outcome)] = OutcomeMismatch(
                str(outcome),
                reported_as.strip(),
                why.strip(),
                pooled,
                note=_note(_clauses(derived), applied.adjustments.get(str(outcome), ())),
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
        if treatment != NEW_TREATMENT or not isinstance(new_name, str):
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

    def used_new(self, outcomes: Mapping[str, OutcomeData]) -> tuple[Treatment, ...]:
        """The new Treatments that data kept in `outcomes` uses, in order of creation."""
        used = {treatment for data in outcomes.values() for treatment in treatments_of(data)}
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
    with_data: Collection[str],
) -> dict[str, ReportedWithoutData]:
    """Outcomes reported without usable numbers. An Outcome that has data is never one."""
    outcome_ids = {o.id for o in definition.outcomes}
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


def _age_group(data: Mapping[str, Any], record_id: str) -> tuple[AgeGroup | None, str | None]:
    """The trial's age group and its ages as stated: both None from a Prompt Set that
    doesn't ask (extraction-9), and `LlmError` for an age group that isn't one (#121)."""
    group = data.get("age_group")
    if group is None:
        return None, None
    if group not in AGE_GROUPS:
        raise LlmError(
            f"{record_id}: the extraction gives no known age group ({group!r}, not one of "
            f"{', '.join(AGE_GROUPS)})"
        )
    return cast(AgeGroup, group), _text(data.get("ages"))


@dataclass(frozen=True)
class _Parsed:
    outcome: ReportedOutcome
    derived: tuple[str, ...]
    """A clause for each kind of SD derived for `outcome.arms`, for the provenance."""
    first_period_derived: tuple[str, ...] = ()
    """The same for `outcome.first_period_arms`."""
    score_clause: tuple[str, ...] = ()
    """A clause when an MD Outcome pools the other score type than its definition's."""

    def derived_for(self, adjustments: Sequence[Adjustment]) -> tuple[str, ...]:
        """The clauses for the arms the design rules used: none for a reported estimate."""
        if any(isinstance(a, EstimateUsed) for a in adjustments):
            return self.score_clause
        used = self.first_period_derived if FirstPeriodData() in adjustments else self.derived
        return (*self.score_clause, *used)


def _reported_outcome(
    raw: object, outcome: Outcome, treatments: _TreatmentMap
) -> _Parsed | ReportedWithoutData | None:
    """One Outcome as the source reports it; "data not extractable" when its numbers can't
    be used; None when it has neither a list of arms nor an estimate. Arms with impossible
    numbers are left out, rather than the Outcome lost, when a usable-looking estimate
    could stand in for them: the design rules decide whether it does."""
    kind = outcome.kind
    estimate = _estimate(_get(raw, "estimate"), outcome.effect_measure, treatments)
    tolerant = isinstance(estimate, ReportedContrast)
    parsed = _reported_arms(_get(raw, "arms"), kind, treatments)
    parsed_first = _reported_arms(_get(raw, "first_period_arms"), kind, treatments)
    for lists in (parsed, parsed_first):
        if isinstance(lists, ReportedWithoutData) and not tolerant:
            return lists
    if parsed is None and estimate is None:
        return None
    arms, derived = parsed if isinstance(parsed, tuple) else ((), {})
    first_period_arms, first_period_derived = (
        parsed_first if isinstance(parsed_first, tuple) else (None, {})
    )
    return _Parsed(
        ReportedOutcome(arms=arms, first_period_arms=first_period_arms, estimate=estimate),
        _clauses(derived),
        _clauses(first_period_derived),
    )


def _estimate(
    raw: object, measure: EffectMeasure, treatments: _TreatmentMap
) -> ReportedContrast | UnusableEstimate | None:
    """The reported estimate on the Outcome's analysis scale, or why it can't be used;
    None when the source reports none."""
    if raw is None:
        return None
    value, reported_measure = _number(_get(raw, "value")), _get(raw, "measure")
    if value is None or reported_measure not in ESTIMATE_MEASURES:
        return UnusableEstimate("its value or measure is missing")
    estimate = ReportedEstimate(
        treatment=treatments.resolve(_get(raw, "treatment"), _get(raw, "new_treatment_name")),
        versus=treatments.resolve(_get(raw, "versus"), _get(raw, "versus_new_treatment_name")),
        measure=cast(EstimateMeasure, reported_measure),
        value=value,
        ci_lower=_number(_get(raw, "ci_lower")),
        ci_upper=_number(_get(raw, "ci_upper")),
        standard_error=_number(_get(raw, "standard_error")),
    )
    return on_analysis_scale(estimate, measure)


_Derived = dict[SdSource, list[str]]
"""The arms, in the network, whose SD was derived from each kind of spread."""


def _reported_arms(
    raw_arms: object, kind: OutcomeKind, treatments: _TreatmentMap
) -> tuple[ReportedArms, _Derived] | ReportedWithoutData | None:
    """Every arm as reported, in the network or not (the design rules combine and drop
    them), and the arms whose SD was derived; "data not extractable" when an arm in the
    network has impossible numbers, rather than guessing. An arm outside the network is
    never analysed, so its numbers cost nothing."""
    if not isinstance(raw_arms, Sequence) or isinstance(raw_arms, str):
        return None
    counts: list[ReportedArm] = []
    means: list[ReportedMeanArm] = []
    derived: _Derived = {}
    for raw in raw_arms:
        treatment = treatments.resolve(_get(raw, "treatment"), _get(raw, "new_treatment_name"))
        label = _arm_label(raw, treatment)
        try:
            if kind == "binary":
                counts.append(_count_arm(raw, label, treatment))
                continue
            arm, source = _mean_arm(raw, label, treatment)
            means.append(arm)
            if source != "sd" and treatment is not None:
                derived.setdefault(source, []).append(label)
        except ValueError:
            if treatment is not None:
                return _UNUSABLE_NUMBERS
    return (tuple(counts) if kind == "binary" else tuple(means)), derived


def _count_arm(raw: object, label: str, treatment: str | None) -> ReportedArm:
    events, total = _get(raw, "events"), _get(raw, "total")
    if not (isinstance(events, int) and isinstance(total, int)) or total <= 0:
        raise ValueError("counts are not whole numbers of participants")
    return ReportedArm(label, treatment, events=events, total=total)


def _mean_arm(raw: object, label: str, treatment: str | None) -> tuple[ReportedMeanArm, SdSource]:
    mean, total = _number(_get(raw, "mean")), _get(raw, "total")
    if mean is None or not isinstance(total, int) or isinstance(total, bool):
        raise ValueError("no mean or no whole number of participants")
    spread = ReportedSpread(
        sd=_number(_get(raw, "sd")),
        se=_number(_get(raw, "se")),
        ci_lower=_number(_get(raw, "ci_lower")),
        ci_upper=_number(_get(raw, "ci_upper")),
    )
    sd, source = sd_from(spread, mean, total)
    return ReportedMeanArm(label, treatment, mean=mean, sd=sd, total=total), source


def _note(derived: Sequence[str], adjustments: Sequence[Adjustment]) -> str | None:
    """How an Outcome's stored numbers differ from what the source reports, as one
    sentence for the provenance and the Update Note; None when they don't."""
    clauses = [*derived, *map(describe, adjustments)]
    return _sentence("; ".join(clauses)) if clauses else None


def _clauses(derived: _Derived) -> tuple[str, ...]:
    return tuple(describe_derived(source, labels) for source, labels in derived.items())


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


def _arms_on(arms: ArmData, treatments: Collection[str]) -> ArmData:
    """`arms` on `treatments` only: a Treatment new to the network is added only with
    pooled data."""
    if all(isinstance(a, ArmMean) for a in arms):
        return tuple(a for a in arms if isinstance(a, ArmMean) and a.treatment in treatments)
    return tuple(a for a in arms if isinstance(a, ArmCount) and a.treatment in treatments)


def _get(value: object, key: str) -> Any:
    return value.get(key) if isinstance(value, Mapping) else None
