"""One Outcome's part of the site snapshot: forest plot, network diagram, league table,
rankings and the Included Studies it could not pool. The shapes mirror
`schema/snapshot.schema.json`.

Estimates are shown on the effect measure's own scale: odds ratios back from the log scale
`stats` works on (no effect at 1), mean and standardised mean differences as they are (no
effect at 0)."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations
from typing import Literal, TypedDict

from meta_project.certainty import ComparisonCertainty
from meta_project.evidence import EffectMeasure, NoDataReason, Outcome
from meta_project.reporting._certainty import (
    CertaintyJson,
    StudyRob,
    StudyRobJson,
    certainty_json,
    study_rob_json,
)
from meta_project.reporting._scale import shown
from meta_project.reporting._study_json import StudyJson
from meta_project.stats import (
    Effects,
    FrequentistDiagnostics,
    Network,
    NetworkFit,
    NotPooledReason,
)

EscalationReason = Literal["held-for-maintainer", "excluded-by-maintainer"]
AgeGroupReason = Literal["other-age-group"]
UnpooledReason = NotPooledReason | NoDataReason | EscalationReason | AgeGroupReason
"""Why an Included Study adds nothing to an Outcome's estimates: a reason from `stats`
(it has data the engine can't pool), from the evidence (it has no usable data), an
Escalation (held for the Maintainer, or excluded by them), or its age group (a trial of
an age group the Living Meta-analysis doesn't analyse, #121)."""

UNPOOLED_LABELS: dict[UnpooledReason, str] = {
    "not-connected": "Not connected to the network",
    "data-not-extractable": "Reported, data not extractable",
    "unusable-design": "Unusable design",
    "fewer-than-two-arms": "Fewer than two arms with data",
    "no-events-in-any-arm": "No events (or only events) in every arm",
    "no-events-in-two-arms": "Two arms with no events (or only events)",
    "held-for-maintainer": "Held for the Maintainer's decision",
    "excluded-by-maintainer": "Excluded by the Maintainer",
    "other-age-group": "Not in this network's age group",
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


class NotPooledJson(TypedDict):
    study: StudyJson
    reason: UnpooledReason
    reasonLabel: str
    detail: str | None


class OutcomeJson(TypedDict):
    id: str
    name: str
    effectMeasure: EffectMeasure
    interval: Literal["confidence", "credible"]
    model: ModelJson | None
    studyCount: int
    reference: TreatmentJson
    estimates: list[EstimateJson]
    network: NetworkJson
    league: list[ComparisonJson]
    ranking: RankingJson | None
    notPooled: list[NotPooledJson]
    certainty: list[CertaintyJson]
    riskOfBias: list[StudyRobJson]


@dataclass(frozen=True)
class UnpooledStudy:
    """An Included Study that reports an Outcome but adds nothing to its estimates."""

    study_id: str
    reason: UnpooledReason
    detail: str | None = None
    """One sentence on this study's case, when there is more to say than the reason."""


@dataclass(frozen=True)
class OutcomeAnalysis:
    """One Outcome's network, as given to `stats`, its fit, and the studies left out."""

    outcome: Outcome
    network: Network
    fit: NetworkFit | None
    """None when no poolable study includes the reference, so nothing is estimated yet."""
    unpooled: tuple[UnpooledStudy, ...]
    """Every Included Study that reports the Outcome but is not in the estimates: the
    ones `stats` could not pool, then the ones without usable data."""
    certainty: tuple[ComparisonCertainty, ...] = ()
    """Each comparison of the fitted network once, rated by the certainty rules."""
    risk_of_bias: tuple[StudyRob, ...] = ()
    """RoB 2 of each study with data for the Outcome, in the network's order."""


TreatmentLookup = Callable[[str], TreatmentJson]
StudyLookup = Callable[[str], StudyJson]


def outcome_json(
    analysis: OutcomeAnalysis,
    effects: Effects,
    interval: Literal["confidence", "credible"],
    treatment: TreatmentLookup,
    study: StudyLookup,
) -> OutcomeJson:
    fit = analysis.fit
    measure = analysis.outcome.effect_measure
    return {
        "id": analysis.outcome.id,
        "name": analysis.outcome.name,
        "effectMeasure": analysis.outcome.effect_measure,
        "interval": interval,
        "model": None if fit is None else {"effects": effects, "tau2": fit.tau2, "i2": _i2(fit)},
        "studyCount": 0 if fit is None else len(analysis.network.studies) - len(fit.not_pooled),
        "reference": treatment(analysis.network.reference),
        "estimates": [
            {"treatment": treatment(e.treatment), **_shown(measure, e.estimate, e.lower, e.upper)}
            for e in (fit.effects if fit else ())
        ],
        "network": _network(analysis.network, fit, treatment),
        "league": [
            {
                "treatment": c.treatment,
                "versus": c.versus,
                **_shown(measure, c.estimate, c.lower, c.upper),
            }
            for c in (fit.league if fit else ())
        ],
        "ranking": None if fit is None else _ranking(fit),
        "notPooled": [
            {
                "study": study(u.study_id),
                "reason": u.reason,
                "reasonLabel": UNPOOLED_LABELS[u.reason],
                "detail": u.detail,
            }
            for u in analysis.unpooled
        ],
        "certainty": [certainty_json(c) for c in analysis.certainty],
        "riskOfBias": [study_rob_json(r, study(r.study_id)) for r in analysis.risk_of_bias],
    }


def _ranking(fit: NetworkFit) -> RankingJson:
    return {
        "method": fit.ranking.method,
        "scores": [{"treatment": s.treatment, "score": s.score} for s in fit.ranking.scores],
    }


class ShownJson(TypedDict):
    estimate: float
    lower: float
    upper: float


def _shown(measure: EffectMeasure, estimate: float, lower: float, upper: float) -> ShownJson:
    return {
        "estimate": shown(measure, estimate),
        "lower": shown(measure, lower),
        "upper": shown(measure, upper),
    }


def _i2(fit: NetworkFit) -> float | None:
    return fit.diagnostics.i2 if isinstance(fit.diagnostics, FrequentistDiagnostics) else None


def _network(network: Network, fit: NetworkFit | None, treatment: TreatmentLookup) -> NetworkJson:
    """Every Treatment and head-to-head comparison in the data, pooled or not, so that
    the diagram also shows trials that are included but not (yet) pooled."""
    pooled = set() if fit is None else {fit.reference} | {e.treatment for e in fit.effects}
    study_count: Counter[str] = Counter()
    participants: Counter[str] = Counter()
    edges: Counter[tuple[str, str]] = Counter()
    for study in network.studies:
        for name, total in study.participants:
            study_count[name] += 1
            participants[name] += total or 0
        names = sorted(set(study.treatments))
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
