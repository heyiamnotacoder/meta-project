"""Score the pipeline's RoB 2 judgements against a reference's: a Seed's (#19 for #21/#22,
ADR-0012) or a reference extraction's (#98, #99).

Each pair is one study and Outcome that both the reference and the pipeline judged. Agreement is
counted overall and for each domain both sides judged, with Cohen's kappa (unweighted, over
the three RoB 2 levels) beside the raw rate. Every disagreement is listed with the pipeline's
support (its reason), so it can be analysed.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from meta_project.evidence import ROB2_DOMAINS, RoB2Domain, RoB2Judgement, RoB2Level


@dataclass(frozen=True)
class RobPair:
    study: str
    """The study's label, as the report names it."""
    outcome: str
    reference: RoB2Judgement
    pipeline: RoB2Judgement


@dataclass(frozen=True)
class Agreement:
    agreed: int
    total: int
    kappa: float | None
    """Cohen's kappa; None when chance agreement is already certain (every judgement on
    both sides is the same level) or there is nothing to compare."""


@dataclass(frozen=True)
class RobDisagreement:
    study: str
    outcome: str
    domain: RoB2Domain | Literal["overall"]
    reference: RoB2Level
    pipeline: RoB2Level
    support: str | None
    """The pipeline's reason for its judgement, where it gave one."""


@dataclass(frozen=True)
class RobAgreementScore:
    overall: Agreement
    domains: Mapping[RoB2Domain, Agreement]
    """Only the domains that at least one pair judged on both sides, in the tool's order."""
    disagreements: tuple[RobDisagreement, ...]


def score_rob_agreement(pairs: Sequence[RobPair]) -> RobAgreementScore:
    overall = [(p.reference.overall, p.pipeline.overall) for p in pairs]
    disagreements = [
        RobDisagreement(
            p.study,
            p.outcome,
            "overall",
            p.reference.overall,
            p.pipeline.overall,
            p.pipeline.overall_support,
        )
        for p in pairs
        if p.reference.overall != p.pipeline.overall
    ]
    domains: dict[RoB2Domain, Agreement] = {}
    for domain in ROB2_DOMAINS:
        judged = [
            p for p in pairs if domain in p.reference.domains and domain in p.pipeline.domains
        ]
        if not judged:
            continue
        domains[domain] = _agreement(
            [(p.reference.domains[domain], p.pipeline.domains[domain]) for p in judged]
        )
        disagreements += [
            RobDisagreement(
                p.study,
                p.outcome,
                domain,
                p.reference.domains[domain],
                p.pipeline.domains[domain],
                p.pipeline.support.get(domain),
            )
            for p in judged
            if p.reference.domains[domain] != p.pipeline.domains[domain]
        ]
    return RobAgreementScore(_agreement(overall), domains, tuple(disagreements))


def _agreement(judgements: Sequence[tuple[RoB2Level, RoB2Level]]) -> Agreement:
    total = len(judgements)
    agreed = sum(reference == pipeline for reference, pipeline in judgements)
    if total == 0:
        return Agreement(0, 0, None)
    reference = Counter(r for r, _ in judgements)
    pipeline = Counter(p for _, p in judgements)
    chance = sum(reference[level] * pipeline[level] for level in reference) / total**2
    if chance == 1:
        return Agreement(agreed, total, None)
    return Agreement(agreed, total, (agreed / total - chance) / (1 - chance))
