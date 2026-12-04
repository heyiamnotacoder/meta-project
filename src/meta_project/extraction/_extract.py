"""One eligible record's source text -> one Included Study, with its provenance, and a new
Treatment for each eligible drug not yet in the network."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from meta_project.evidence import (
    ArmCount,
    ExtractionProvenance,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    OutcomeMismatch,
    ReportedWithoutData,
    ScreenedRecord,
    Treatment,
    treatment_name_key,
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
    """Extract `record`'s arm-level data from `source`.

    The study enters only the Outcomes with at least two usable arms. Outcomes the source
    reports without usable numbers are recorded as "reported, data not extractable". An
    arm on an eligible drug new to the network gets a new Treatment, named by the model at
    the network's level of detail; one whose name matches a Treatment already there maps
    to it. Data the model flags as defined differently from its Outcome is kept apart, on
    the Network's own Treatments only. Raises `LlmError` when the model declines or gives
    no usable answer, so nothing is included from it.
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
    treatments = _TreatmentMap(definition.treatments)
    outcomes: dict[str, tuple[ArmCount, ...]] = {}
    unusable: dict[str, ReportedWithoutData] = {}
    for outcome in definition.outcomes:  # definition order, the first answer for each
        raw = next((o for o in raw_outcomes if _get(o, "outcome") == outcome.id), None)
        arms = None if raw is None else _arm_counts(_get(raw, "arms"), treatments)
        if isinstance(arms, ReportedWithoutData):
            unusable[outcome.id] = arms
        elif arms is not None:
            outcomes[outcome.id] = arms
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
            extraction=ExtractionProvenance(
                record=record.id,
                source_kind=source.kind,
                source_ref=source.ref,
                extracted_on=today,
                pipeline_version=version.label,
                model=reply.model,
            ),
        ),
        new_treatments=treatments.used_new(outcomes),
        unmapped_arms=tuple(str(a) for a in unmapped) if isinstance(unmapped, list) else (),
        mismatches=_mismatches(data.get("outcome_mismatches"), definition, outcomes),
    )


def _mismatches(
    raw: object,
    definition: LivingMetaAnalysisDefinition,
    with_data: Mapping[str, tuple[ArmCount, ...]],
) -> tuple[OutcomeMismatch, ...]:
    """The analysable flagged data, one per Outcome, on Treatments already in the network.

    An Outcome that already has data as defined keeps it, and its flag is dropped."""
    outcome_ids = {o.id for o in definition.outcomes}
    existing = {t.id for t in definition.treatments}
    found: dict[str, OutcomeMismatch] = {}
    for item in raw if isinstance(raw, list) else ():
        outcome, reported_as, why = (_get(item, k) for k in ("outcome", "reported_as", "why"))
        if outcome not in outcome_ids or outcome in with_data or outcome in found:
            continue
        raw_arms = _get(item, "arms")
        in_network = [a for a in raw_arms if _get(a, "treatment") in existing] if isinstance(
            raw_arms, list
        ) else []
        arms = _arm_counts(in_network, _TreatmentMap(definition.treatments))
        if arms is None or not isinstance(reported_as, str) or not isinstance(why, str):
            continue
        found[str(outcome)] = OutcomeMismatch(str(outcome), reported_as.strip(), why.strip(), arms)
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
    outcome_ids = {o.id for o in definition.outcomes}
    without: dict[str, ReportedWithoutData] = {}
    for item in raw if isinstance(raw, list) else ():
        outcome, why = _get(item, "outcome"), _get(item, "why")
        if outcome in outcome_ids and outcome not in with_data and outcome not in without:
            detail = why.strip() if isinstance(why, str) and why.strip() else _NO_DETAIL
            without[str(outcome)] = ReportedWithoutData("data-not-extractable", detail)
    return without


_NO_DETAIL = "The source reports it without numbers that can be used."


def _arm_counts(
    raw_arms: object, treatments: _TreatmentMap
) -> tuple[ArmCount, ...] | ReportedWithoutData | None:
    """The analysable arms of one Outcome; "data not extractable" when the numbers given
    can't be used; None when fewer than two arms are in the network (no comparison).

    Arms outside the network are dropped. Two arms on the same Treatment, or a count that
    is impossible, make the data unusable rather than guessing; the design rules (#16)
    will combine arms properly.
    """
    if not isinstance(raw_arms, Sequence):
        return None
    arms: list[ArmCount] = []
    for raw in raw_arms:
        treatment = treatments.resolve(_get(raw, "treatment"), _get(raw, "new_treatment_name"))
        events, total = _get(raw, "events"), _get(raw, "total")
        if treatment is None:
            continue
        if not (isinstance(events, int) and isinstance(total, int) and 0 <= events <= total):
            return _UNUSABLE_NUMBERS
        if total == 0 or any(arm.treatment == treatment for arm in arms):
            return _UNUSABLE_NUMBERS
        arms.append(ArmCount(treatment=str(treatment), events=events, total=total))
    return tuple(arms) if len(arms) >= 2 else None


_UNUSABLE_NUMBERS = ReportedWithoutData(
    "data-not-extractable", "The numbers reported for its arms are incomplete or inconsistent."
)


def _get(value: object, key: str) -> Any:
    return value.get(key) if isinstance(value, Mapping) else None
