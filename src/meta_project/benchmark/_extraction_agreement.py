"""Score the pipeline's arm-level data for Seed-included studies against the Seed's own
data for them (#22, ADR-0008).

Agreement is counted on the Seed's binary Outcomes with data (extraction gives no means
for a continuous Outcome yet, #48): an Outcome agrees when the pipeline
gives the same arms, each with the same Treatment, events and total. It is also counted on
the Seed's arms in those Outcomes. Data the pipeline extracted for an Outcome the Seed has
no data for is listed but not counted. Every Outcome that doesn't agree is listed, with the
pipeline's note on it (why it held or couldn't extract the data, or how a design rule
changed the numbers) and the Seed's, so each difference can be traced.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from meta_project.benchmark._scoring import Rate
from meta_project.evidence import ArmCount, ContrastData, IncludedStudy

OutcomeVerdict = Literal[
    "agreed", "different_numbers", "different_arms", "not_extracted", "not_in_seed"
]


@dataclass(frozen=True)
class ExtractionPair:
    study: str
    """The Seed study's label, as the report names it."""
    record: str
    """The Screening Ledger record the pipeline extracted the study from."""
    seed: IncludedStudy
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
    seed: tuple[ArmCount, ...]
    """Empty when the Seed has no data for the Outcome."""
    pipeline: tuple[ArmCount, ...]
    """Empty when the pipeline extracted none."""
    note: str | None
    """The pipeline's note on the Outcome, where it gave one."""
    seed_note: str | None
    """Why the Seed has no data for it, where the Seed said."""


@dataclass(frozen=True)
class ExtractionAgreementScore:
    studies: int
    """Seed-included studies the pipeline extracted."""
    outcomes: Rate
    arms: Rate
    disagreements: tuple[OutcomeComparison, ...]


def score_extraction(pairs: Sequence[ExtractionPair]) -> ExtractionAgreementScore:
    outcomes_agreed = outcomes_total = arms_agreed = arms_total = 0
    disagreements: list[OutcomeComparison] = []
    for pair in pairs:
        for outcome in pair.seed.outcomes:
            seed_arms, pipeline_arms = _counts(pair.seed, outcome), _counts(pair.pipeline, outcome)
            if not seed_arms:
                continue  # A continuous Outcome: extraction gives no means yet (#48).
            verdict = _verdict(seed_arms, pipeline_arms)
            outcomes_total += 1
            outcomes_agreed += verdict == "agreed"
            arms_total += len(seed_arms)
            arms_agreed += _arms_agreed(seed_arms, pipeline_arms)
            if verdict != "agreed":
                disagreements.append(_comparison(pair, outcome, verdict))
        disagreements += [
            _comparison(pair, outcome, "not_in_seed")
            for outcome in pair.pipeline.outcomes
            if outcome not in pair.seed.outcomes
        ]
    return ExtractionAgreementScore(
        studies=len(pairs),
        outcomes=Rate(outcomes_agreed, outcomes_total),
        arms=Rate(arms_agreed, arms_total),
        disagreements=tuple(disagreements),
    )


def _verdict(
    seed: tuple[ArmCount, ...], pipeline: tuple[ArmCount, ...]
) -> Literal["agreed", "different_numbers", "different_arms", "not_extracted"]:
    if not pipeline:
        return "not_extracted"
    if sorted(_key(a) for a in seed) == sorted(_key(a) for a in pipeline):
        return "agreed"
    if sorted(a.treatment for a in seed) == sorted(a.treatment for a in pipeline):
        return "different_numbers"
    return "different_arms"


def _arms_agreed(seed: tuple[ArmCount, ...], pipeline: tuple[ArmCount, ...]) -> int:
    """Seed arms the pipeline gave exactly, each pipeline arm matching one Seed arm at most."""
    unused = [_key(a) for a in pipeline]
    agreed = 0
    for arm in seed:
        if _key(arm) in unused:
            unused.remove(_key(arm))
            agreed += 1
    return agreed


def _counts(study: IncludedStudy, outcome: str) -> tuple[ArmCount, ...]:
    """The study's event counts for `outcome`; none if it has no data, only means, or only
    contrast-level data."""
    data = study.outcomes.get(outcome, ())
    if isinstance(data, ContrastData):
        return ()
    return tuple(a for a in data if isinstance(a, ArmCount))


def _key(arm: ArmCount) -> tuple[str, int, int]:
    return (arm.treatment, arm.events, arm.total)


def _comparison(pair: ExtractionPair, outcome: str, verdict: OutcomeVerdict) -> OutcomeComparison:
    return OutcomeComparison(
        study=pair.study,
        record=pair.record,
        outcome=outcome,
        verdict=verdict,
        seed=_counts(pair.seed, outcome),
        pipeline=_counts(pair.pipeline, outcome),
        note=_note(pair.pipeline, outcome, pair.held),
        seed_note=_note(pair.seed, outcome, {}),
    )


def _note(study: IncludedStudy, outcome: str, held: Mapping[str, str]) -> str | None:
    if outcome in held:
        return held[outcome]
    if outcome in study.reported_without_data:
        return study.reported_without_data[outcome].detail
    if study.extraction is not None and outcome in study.extraction.notes:
        return study.extraction.notes[outcome]
    return None
