"""Score the pipeline's data for a study against a reference's data for it: the Seed's own
in a back-test (#22, ADR-0008), or a Reference Extraction in an extraction Tuning Run (#99).

Every kind of data extraction gives is compared: event counts for a binary Outcome, means
and SDs for a continuous one, and contrast-level estimates with their standard errors
(ADR-0017). Agreement is counted on the reference's Outcomes with data: an Outcome agrees
when the pipeline gives data of the same kind on the same Treatments with the same numbers.
It is also counted on the reference's arms (or contrasts) in those Outcomes. Counts and
totals must match exactly; means, SDs, estimates and standard errors within the reference's
rounding (`agrees`). A study with a single contrast entered the other way round (B vs A
instead of A vs B, the estimate negated) gives the same data, so it agrees.

Data the pipeline extracted for an Outcome the reference has no data for is listed but not
counted. Every Outcome that doesn't agree is listed, with the pipeline's note on it (why it
held or couldn't extract the data, or how a design rule changed the numbers) and the
reference's, so each difference can be traced.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from meta_project.benchmark._scoring import Rate
from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    ArmMean,
    ContrastData,
    IncludedStudy,
    OutcomeData,
)

OutcomeVerdict = Literal[
    "agreed",
    "different_numbers",
    "different_arms",
    "different_kind",
    "not_extracted",
    "not_in_reference",
]


@dataclass(frozen=True)
class ExtractionPair:
    study: str
    """The reference study's label, as the report names it."""
    record: str
    """The record the pipeline extracted the study from."""
    reference: IncludedStudy
    pipeline: IncludedStudy
    held: Mapping[str, str] = field(default_factory=dict)
    """Outcomes whose data the pipeline held for the Maintainer because it may not match
    the Outcome's definition, keyed by Outcome id, with why."""


@dataclass(frozen=True)
class OutcomeComparison:
    study: str
    record: str
    outcome: str
    verdict: OutcomeVerdict
    reference: OutcomeData | None
    """None when the reference has no data for the Outcome."""
    pipeline: OutcomeData | None
    """None when the pipeline extracted none."""
    note: str | None
    """The pipeline's note on the Outcome, where it gave one."""
    reference_note: str | None
    """Why the reference has no data for it, where it said."""


@dataclass(frozen=True)
class ExtractionAgreementScore:
    studies: int
    """Reference studies the pipeline extracted."""
    outcomes: Rate
    arms: Rate
    """The reference's arms, or its contrasts for contrast-level data."""
    disagreements: tuple[OutcomeComparison, ...]


def score_extraction(pairs: Sequence[ExtractionPair]) -> ExtractionAgreementScore:
    outcomes_agreed = outcomes_total = arms_agreed = arms_total = 0
    disagreements: list[OutcomeComparison] = []
    for pair in pairs:
        for outcome, reference in pair.reference.outcomes.items():
            pipeline = pair.pipeline.outcomes.get(outcome)
            units = _units(reference)
            agreed_units = 0 if pipeline is None else _units_agreed(units, _units(pipeline))
            verdict = _verdict(reference, pipeline, agreed_units)
            outcomes_total += 1
            outcomes_agreed += verdict == "agreed"
            arms_total += len(units)
            arms_agreed += agreed_units
            if verdict != "agreed":
                disagreements.append(_comparison(pair, outcome, verdict))
        disagreements += [
            _comparison(pair, outcome, "not_in_reference")
            for outcome in pair.pipeline.outcomes
            if outcome not in pair.reference.outcomes
        ]
    return ExtractionAgreementScore(
        studies=len(pairs),
        outcomes=Rate(outcomes_agreed, outcomes_total),
        arms=Rate(arms_agreed, arms_total),
        disagreements=tuple(disagreements),
    )


def agrees(reference: float, value: float) -> bool:
    """Whether `value` is `reference` within the reference's rounding: it differs by at most
    half a unit in the reference's last decimal place, so it rounds to the reference. A
    reference with more than three decimals was worked out (an SD from a confidence
    interval, a log odds ratio), not printed: it is compared to 0.1% of its size, or to three
    decimals if that is wider."""
    decimals = _decimals(reference)
    if decimals > _PRINTED_DECIMALS:
        allowed = max(0.5 * 10.0**-_PRINTED_DECIMALS, 1e-3 * abs(reference))
    else:
        allowed = 0.5 * 10.0**-decimals
    return abs(value - reference) <= allowed + 1e-9


_PRINTED_DECIMALS = 3


def _decimals(value: float) -> int:
    text = repr(float(value))
    if "e" in text or "E" in text:
        return _PRINTED_DECIMALS + 1  # Too small or large to have been printed as it is.
    return len(text.partition(".")[2])  # A whole number shows as "8.0": one decimal.


@dataclass(frozen=True)
class _Unit:
    """One arm, or one contrast, as compared: who it is and its numbers."""

    key: tuple[str, ...]
    exact: tuple[int, ...]
    rounded: tuple[float, ...]

    def matches(self, other: "_Unit") -> bool:
        return (
            self.key == other.key
            and self.exact == other.exact
            and all(agrees(r, v) for r, v in zip(self.rounded, other.rounded, strict=True))
        )


def _units(data: OutcomeData) -> tuple[_Unit, ...]:
    if isinstance(data, ContrastData):
        return tuple(
            _contrast_unit(data.baseline.treatment, c, len(data.contrasts)) for c in data.contrasts
        )
    return tuple(_arm_unit(arm) for arm in data)


def _arm_unit(arm: ArmCount | ArmMean) -> _Unit:
    if isinstance(arm, ArmCount):
        return _Unit((arm.treatment,), (arm.events, arm.total), ())
    return _Unit((arm.treatment,), (arm.total,), (arm.mean, arm.sd))


def _contrast_unit(baseline: str, contrast: ArmContrast, contrasts: int) -> _Unit:
    """A lone contrast is put one fixed way round, so A vs B and B vs A (negated) compare as
    the same data. With several, the baseline is shared and is compared as it is."""
    estimate = contrast.estimate
    if contrasts == 1 and contrast.treatment < baseline:
        baseline, treatment, estimate = contrast.treatment, baseline, -estimate
    else:
        treatment = contrast.treatment
    return _Unit((baseline, treatment), (), (estimate, contrast.standard_error))


def _units_agreed(reference: Sequence[_Unit], pipeline: Sequence[_Unit]) -> int:
    """Reference units the pipeline gave, each pipeline unit matching one at most."""
    unused = list(pipeline)
    agreed = 0
    for unit in reference:
        match = next((u for u in unused if unit.matches(u)), None)
        if match is not None:
            unused.remove(match)
            agreed += 1
    return agreed


def _verdict(
    reference: OutcomeData, pipeline: OutcomeData | None, agreed_units: int
) -> OutcomeVerdict:
    if pipeline is None:
        return "not_extracted"
    if _kind(reference) != _kind(pipeline):
        return "different_kind"
    reference_units, pipeline_units = _units(reference), _units(pipeline)
    if sorted(u.key for u in reference_units) != sorted(u.key for u in pipeline_units):
        return "different_arms"
    if agreed_units == len(reference_units):
        return "agreed"
    return "different_numbers"


def _kind(data: OutcomeData) -> type:
    if isinstance(data, ContrastData):
        return ContrastData
    return type(data[0]) if data else tuple


def _comparison(pair: ExtractionPair, outcome: str, verdict: OutcomeVerdict) -> OutcomeComparison:
    return OutcomeComparison(
        study=pair.study,
        record=pair.record,
        outcome=outcome,
        verdict=verdict,
        reference=pair.reference.outcomes.get(outcome),
        pipeline=pair.pipeline.outcomes.get(outcome),
        note=_note(pair.pipeline, outcome, pair.held),
        reference_note=_note(pair.reference, outcome, {}),
    )


def _note(study: IncludedStudy, outcome: str, held: Mapping[str, str]) -> str | None:
    if outcome in held:
        return held[outcome]
    if outcome in study.reported_without_data:
        return study.reported_without_data[outcome].detail
    if study.extraction is not None and outcome in study.extraction.notes:
        return study.extraction.notes[outcome]
    return None
