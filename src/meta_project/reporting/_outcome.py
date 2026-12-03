"""One Outcome's part of the site snapshot: forest plot, network diagram, league table and
rankings. The shapes mirror `schema/snapshot.schema.json`; all ratios are exp(log)."""

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations
from typing import Literal, TypedDict

from meta_project.evidence import Outcome
from meta_project.stats import BinaryNetwork, Effects, FrequentistDiagnostics, NetworkFit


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


class OutcomeJson(TypedDict):
    id: str
    name: str
    effectMeasure: Literal["OR"]
    interval: Literal["confidence", "credible"]
    model: ModelJson
    studyCount: int
    reference: TreatmentJson
    estimates: list[EstimateJson]
    network: NetworkJson
    league: list[ComparisonJson]
    ranking: RankingJson


@dataclass(frozen=True)
class OutcomeAnalysis:
    """One Outcome's network, as given to `stats`, and its fit."""

    outcome: Outcome
    network: BinaryNetwork
    fit: NetworkFit


TreatmentLookup = Callable[[str], TreatmentJson]


def outcome_json(
    analysis: OutcomeAnalysis,
    effects: Effects,
    interval: Literal["confidence", "credible"],
    treatment: TreatmentLookup,
) -> OutcomeJson:
    fit = analysis.fit
    return {
        "id": analysis.outcome.id,
        "name": analysis.outcome.name,
        "effectMeasure": analysis.outcome.effect_measure,
        "interval": interval,
        "model": {"effects": effects, "tau2": fit.tau2, "i2": _i2(fit)},
        "studyCount": len(analysis.network.studies) - len(fit.not_pooled),
        "reference": treatment(fit.reference),
        "estimates": [
            {"treatment": treatment(e.treatment), **_ratios(e.log_estimate, e.lower, e.upper)}
            for e in fit.effects
        ],
        "network": _network(analysis.network, fit, treatment),
        "league": [
            {
                "treatment": c.treatment,
                "versus": c.versus,
                **_ratios(c.log_estimate, c.lower, c.upper),
            }
            for c in fit.league
        ],
        "ranking": {
            "method": fit.ranking.method,
            "scores": [{"treatment": s.treatment, "score": s.score} for s in fit.ranking.scores],
        },
    }


class RatiosJson(TypedDict):
    estimate: float
    lower: float
    upper: float


def _ratios(log_estimate: float, lower: float, upper: float) -> RatiosJson:
    """Back from the log scale to the ratio scale the site shows."""
    return {"estimate": math.exp(log_estimate), "lower": math.exp(lower), "upper": math.exp(upper)}


def _i2(fit: NetworkFit) -> float | None:
    return fit.diagnostics.i2 if isinstance(fit.diagnostics, FrequentistDiagnostics) else None


def _network(network: BinaryNetwork, fit: NetworkFit, treatment: TreatmentLookup) -> NetworkJson:
    """Every Treatment and head-to-head comparison in the data, pooled or not, so that
    the diagram also shows trials that are included but not (yet) pooled."""
    pooled = {fit.reference} | {e.treatment for e in fit.effects}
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
