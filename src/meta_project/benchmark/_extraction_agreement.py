"""Score the pipeline's data for a study against a reference's data for it: the Seed's own
in a back-test (#22, ADR-0008), or the reference extraction (#98) that the extraction tuning
run (#99) scores against.

Every kind of data extraction gives is compared: event counts for a binary Outcome, means
and SDs for a continuous one, and contrast-level estimates with their standard errors
(ADR-0017). Agreement is counted on the reference's Outcomes with data: an Outcome agrees
when the pipeline gives data of the same kind on the same Treatments with the same numbers.
It is also counted on the reference's arms (or contrasts) in those Outcomes. Counts and
totals must match exactly; means, SDs, estimates and standard errors within the reference's
rounding (`agrees`). Contrast-level data are compared on the reference's baseline arm,
with that arm's standard error (the contrasts' covariance) where the reference gives one:
the same data against another of its arms is re-based first, so it agrees.

Data the pipeline extracted for an Outcome the reference has no data for is listed but not
counted. Every Outcome that doesn't agree is listed, with the pipeline's note on it (why it
held or couldn't extract the data, or how a design rule changed the numbers) and the
reference's, so each difference can be traced.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from meta_project.benchmark._scoring import Rate
from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    ArmMean,
    BaselineArm,
    ContrastData,
    EvidenceError,
    IncludedStudy,
    OutcomeData,
    treatments_of,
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
            compared = _compare(reference, pair.pipeline.outcomes.get(outcome))
            if compared.units == 0:
                continue  # No arms: nothing to agree on.
            outcomes_total += 1
            outcomes_agreed += compared.verdict == "agreed"
            arms_total += compared.units
            arms_agreed += compared.units_agreed
            if compared.verdict != "agreed":
                disagreements.append(_comparison(pair, outcome, compared.verdict))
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


def compare_outcome(reference: OutcomeData, other: OutcomeData) -> OutcomeVerdict:
    """Whether `other` gives the same data as `reference` for one Outcome, by the rule
    `score_extraction` counts agreement with: `agreed`, or how they differ."""
    return _compare(reference, other).verdict


def agrees(reference: float, value: float) -> bool:
    """Whether two numbers for the same thing agree within their rounding: they differ by
    at most half a unit in the last decimal place of the less precise of the two, so each
    rounds to the other there. A stored number doesn't say how it was printed, so a whole
    number counts as printed to one decimal, and float noise from arithmetic (13.2000000001)
    is not taken for precision. Numbers with more than three decimals on both sides were
    worked out, not printed (an SD from a confidence interval, a re-based estimate): they
    are compared to 0.1% of the reference's size, or three decimals if that is wider."""
    decimals = min(_decimals(reference), _decimals(value))
    if decimals > _PRINTED_DECIMALS:
        allowed = max(0.5 * 10.0**-_PRINTED_DECIMALS, 1e-3 * abs(reference))
    else:
        allowed = 0.5 * 10.0**-decimals
    return abs(value - reference) <= allowed + 1e-9


_PRINTED_DECIMALS = 3


def _decimals(value: float) -> int:
    text = f"{value:.12g}"  # Twelve significant digits: drops float noise.
    if "e" in text:
        return _PRINTED_DECIMALS + 1  # Too small or large to have been printed as it is.
    return max(1, len(text.partition(".")[2]))


@dataclass(frozen=True)
class _Unit:
    """One arm, or one contrast against the reference's baseline, as compared: whose it
    is and its numbers."""

    treatment: str
    exact: tuple[int, ...]
    rounded: tuple[float, ...]

    def matches(self, other: "_Unit") -> bool:
        return (
            self.treatment == other.treatment
            and self.exact == other.exact
            and all(agrees(r, v) for r, v in zip(self.rounded, other.rounded, strict=True))
        )


DataKind = Literal["counts", "means", "contrasts"]


@dataclass(frozen=True)
class _Compared:
    verdict: OutcomeVerdict
    units: int
    """The reference's arms (or contrasts)."""
    units_agreed: int


def _compare(reference: OutcomeData, pipeline: OutcomeData | None) -> _Compared:
    ours = _units(reference)
    if pipeline is None:
        return _Compared("not_extracted", len(ours), 0)
    if _kind(reference) != _kind(pipeline):
        return _Compared("different_kind", len(ours), 0)
    if isinstance(reference, ContrastData) and isinstance(pipeline, ContrastData):
        pipeline = _on_baseline(pipeline, reference.baseline.treatment)
    if sorted(treatments_of(reference)) != sorted(treatments_of(pipeline)) or (
        isinstance(pipeline, ContrastData)
        and isinstance(reference, ContrastData)
        and pipeline.baseline.treatment != reference.baseline.treatment
    ):
        return _Compared("different_arms", len(ours), _units_agreed(ours, _units(pipeline)))
    agreed = _units_agreed(ours, _units(pipeline))
    same = agreed == len(ours) and _same_baseline_error(reference, pipeline)
    return _Compared("agreed" if same else "different_numbers", len(ours), agreed)


def _kind(data: OutcomeData) -> DataKind:
    if isinstance(data, ContrastData):
        return "contrasts"
    return "means" if any(isinstance(arm, ArmMean) for arm in data) else "counts"


def _units(data: OutcomeData) -> tuple[_Unit, ...]:
    if isinstance(data, ContrastData):
        return tuple(_Unit(c.treatment, (), (c.estimate, c.standard_error)) for c in data.contrasts)
    return tuple(
        _Unit(arm.treatment, (arm.events, arm.total), ())
        if isinstance(arm, ArmCount)
        else _Unit(arm.treatment, (arm.total,), (arm.mean, arm.sd))
        for arm in data
    )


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


def _same_baseline_error(reference: OutcomeData, pipeline: OutcomeData) -> bool:
    """The baseline arm's standard error (the contrasts' covariance), where the reference
    gives one: a study with two or more contrasts must."""
    if not (isinstance(reference, ContrastData) and isinstance(pipeline, ContrastData)):
        return True
    expected, given = reference.baseline.standard_error, pipeline.baseline.standard_error
    return expected is None or (given is not None and agrees(expected, given))


def _on_baseline(data: ContrastData, baseline: str) -> ContrastData:
    """The same contrast-level data against another of its arms (ADR-0017): as independent
    arms with effects 0 and e_k and variances se_b² and se_k² - se_b², a contrast j vs k is
    e_j - e_k with variance v_j + v_k. A lone contrast without the baseline's standard error
    is turned round (estimate negated). Data that can't be re-based is left as it is."""
    if baseline == data.baseline.treatment or baseline not in data.treatments:
        return data
    shared = data.baseline.standard_error
    if shared is None:
        [only] = data.contrasts
        return ContrastData(
            BaselineArm(only.treatment, total=only.total),
            (
                ArmContrast(
                    data.baseline.treatment,
                    -only.estimate,
                    only.standard_error,
                    data.baseline.total,
                ),
            ),
        )
    arms = {data.baseline.treatment: (0.0, shared**2, data.baseline.total)} | {
        c.treatment: (c.estimate, c.standard_error**2 - shared**2, c.total) for c in data.contrasts
    }
    effect, variance, total = arms[baseline]
    try:
        return ContrastData(
            BaselineArm(baseline, math.sqrt(variance), total),
            tuple(
                ArmContrast(t, e - effect, math.sqrt(v + variance), n)
                for t, (e, v, n) in arms.items()
                if t != baseline
            ),
        )
    except (EvidenceError, ValueError):
        return data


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
