"""One Outcome's part of the site snapshot: forest plot, network diagram, league table,
rankings and the Included Studies it could not pool. The shapes mirror
`schema/snapshot.schema.json`; all ratios are exp(log)."""

import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Literal, TypedDict

from meta_project.evidence import IncludedStudy, NoDataReason, Outcome
from meta_project.stats import (
    BinaryNetwork,
    Effects,
    FrequentistDiagnostics,
    NetworkFit,
    NotPooled,
    NotPooledReason,
)

NotPooledStudyReason = NotPooledReason | NoDataReason

NOT_POOLED_LABELS: dict[NotPooledStudyReason, str] = {
    "not-connected": "Not connected to the network",
    "data-not-extractable": "Reported, data not extractable",
    "unusable-design": "Unusable design",
    "fewer-than-two-arms": "Fewer than two arms with data",
    "no-events-in-any-arm": "No events (or only events) in every arm",
    "no-events-in-two-arms": "Two arms with no events (or only events)",
}


class TreatmentJson(TypedDict):
    id: str
    name: str


class EstimateJson(TypedDict):
    treatment: TreatmentJson
    estimate: float
    lower: float
    upper: float


class ModelJson(TypedDict):
    effects: Effects
    tau2: float
    i2: float | None


class NetworkTreatmentJson(TypedDict):
    treatment: TreatmentJson
    studyCount: int
    participants: int
    pooled: bool


class DirectComparisonJson(TypedDict):
    treatments: list[str]
    studyCount: int


class NetworkJson(TypedDict):
    treatments: list[NetworkTreatmentJson]
    comparisons: list[DirectComparisonJson]


class ComparisonJson(TypedDict):
    treatment: str
    versus: str
    estimate: float
    lower: float
    upper: float


class RankScoreJson(TypedDict):
    treatment: str
    score: float


class RankingJson(TypedDict):
    method: Literal["P-score", "SUCRA"]
    scores: list[RankScoreJson]


class StudyJson(TypedDict):
    id: str
    label: str


class NotPooledJson(TypedDict):
    study: StudyJson
    reason: NotPooledStudyReason
    reasonLabel: str
    detail: str | None


class OutcomeJson(TypedDict):
    id: str
    name: str
    effectMeasure: Literal["OR"]
    interval: Literal["confidence", "credible"]
    model: ModelJson | None
    studyCount: int
    reference: TreatmentJson
    estimates: list[EstimateJson]
    network: NetworkJson
    league: list[ComparisonJson]
    ranking: RankingJson | None
    notPooled: list[NotPooledJson]


@dataclass(frozen=True)
class OutcomeAnalysis:
    """One Outcome's network, as given to `stats`, and its fit."""

    outcome: Outcome
    network: BinaryNetwork
    fit: NetworkFit | None
    """None when no poolable study includes the reference, so nothing is estimated yet."""
    not_pooled: tuple[NotPooled, ...]
    """Studies in `network` that contribute nothing to the estimates, and why."""

    @classmethod
    def fitted(cls, outcome: Outcome, network: BinaryNetwork, fit: NetworkFit) -> "OutcomeAnalysis":
        return cls(outcome, network, fit, fit.not_pooled)


TreatmentLookup = Callable[[str], TreatmentJson]


def outcome_json(
    analysis: OutcomeAnalysis,
    studies: Sequence[IncludedStudy],
    effects: Effects,
    interval: Literal["confidence", "credible"],
    treatment: TreatmentLookup,
) -> OutcomeJson:
    """`studies` are every Included Study of the Living Meta-analysis, in display order."""
    fit = analysis.fit
    return {
        "id": analysis.outcome.id,
        "name": analysis.outcome.name,
        "effectMeasure": analysis.outcome.effect_measure,
        "interval": interval,
        "model": None if fit is None else {"effects": effects, "tau2": fit.tau2, "i2": _i2(fit)},
        "studyCount": len(analysis.network.studies) - len(analysis.not_pooled),
        "reference": treatment(analysis.network.reference),
        "estimates": [
            {"treatment": treatment(e.treatment), **_ratios(e.log_estimate, e.lower, e.upper)}
            for e in (fit.effects if fit else ())
        ],
        "network": _network(analysis.network, fit, treatment),
        "league": [
            {
                "treatment": c.treatment,
                "versus": c.versus,
                **_ratios(c.log_estimate, c.lower, c.upper),
            }
            for c in (fit.league if fit else ())
        ],
        "ranking": None if fit is None else _ranking(fit),
        "notPooled": _not_pooled(analysis, studies),
    }


def _ranking(fit: NetworkFit) -> RankingJson:
    return {
        "method": fit.ranking.method,
        "scores": [{"treatment": s.treatment, "score": s.score} for s in fit.ranking.scores],
    }


def _not_pooled(analysis: OutcomeAnalysis, studies: Sequence[IncludedStudy]) -> list[NotPooledJson]:
    """Included Studies that report this Outcome but add nothing to its estimates: those
    `stats` could not pool, and those whose data for it could not be used."""
    from_stats = {n.study_id: n.reason for n in analysis.not_pooled}
    listed: list[NotPooledJson] = []
    for study in studies:
        without_data = study.reported_without_data.get(analysis.outcome.id)
        reason: NotPooledStudyReason | None = (
            without_data.reason if without_data else from_stats.get(study.id)
        )
        if reason is not None:
            listed.append(
                {
                    "study": {"id": study.id, "label": study.label},
                    "reason": reason,
                    "reasonLabel": NOT_POOLED_LABELS[reason],
                    "detail": without_data.detail if without_data else None,
                }
            )
    return listed


class RatiosJson(TypedDict):
    estimate: float
    lower: float
    upper: float


def _ratios(log_estimate: float, lower: float, upper: float) -> RatiosJson:
    """Back from the log scale to the ratio scale the site shows."""
    return {"estimate": math.exp(log_estimate), "lower": math.exp(lower), "upper": math.exp(upper)}


def _i2(fit: NetworkFit) -> float | None:
    return fit.diagnostics.i2 if isinstance(fit.diagnostics, FrequentistDiagnostics) else None


def _network(
    network: BinaryNetwork, fit: NetworkFit | None, treatment: TreatmentLookup
) -> NetworkJson:
    """Every Treatment and head-to-head comparison in the data, pooled or not, so that
    the diagram also shows trials that are included but not (yet) pooled."""
    pooled = set() if fit is None else {fit.reference} | {e.treatment for e in fit.effects}
    study_count: Counter[str] = Counter()
    participants: Counter[str] = Counter()
    edges: Counter[tuple[str, str]] = Counter()
    for study in network.studies:
        for arm in study.arms:
            study_count[arm.treatment] += 1
            participants[arm.treatment] += arm.total
        names = sorted({arm.treatment for arm in study.arms})
        edges.update(combinations(names, 2))
    return {
        "treatments": [
            {
                "treatment": treatment(t),
                "studyCount": study_count[t],
                "participants": participants[t],
                "pooled": t in pooled,
            }
            for t in network.treatments
        ],
        "comparisons": [
            {"treatments": [a, b], "studyCount": count} for (a, b), count in sorted(edges.items())
        ],
    }
