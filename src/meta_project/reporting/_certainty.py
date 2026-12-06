"""Each comparison's certainty rating and each study's risk of bias judgement (RoB 2, or a
Seed's RoB 1), as the site shows them for one Outcome (ADR-0012). The shapes mirror
`schema/snapshot.schema.json`."""

from dataclasses import dataclass
from typing import Literal, TypedDict

from meta_project.certainty import CertaintyLevel, ComparisonCertainty, Concern, DomainRating
from meta_project.evidence import (
    ROB1_DOMAINS,
    ROB2_DOMAINS,
    RoB1Domain,
    RoB1Judgement,
    RoB1Level,
    RoB2Domain,
    RoB2Judgement,
    RoB2Level,
    RoBJudgement,
)
from meta_project.reporting._study_json import StudyJson


class DomainRatingJson(TypedDict):
    concern: Concern
    reason: str


class CertaintyDomainsJson(TypedDict):
    withinStudyBias: DomainRatingJson
    reportingBias: DomainRatingJson
    imprecision: DomainRatingJson
    heterogeneity: DomainRatingJson
    incoherence: DomainRatingJson


class CertaintyJson(TypedDict):
    treatment: str
    versus: str
    level: CertaintyLevel | None
    domains: CertaintyDomainsJson


class Rob2DomainJson(TypedDict):
    domain: RoB2Domain
    level: RoB2Level
    support: str | None


class Rob1DomainJson(TypedDict):
    domain: RoB1Domain
    level: RoB1Level
    support: str | None


class StudyRob2Json(TypedDict):
    study: StudyJson
    tool: Literal["rob2"]
    overall: RoB2Level
    overallDerived: bool
    domains: list[Rob2DomainJson]
    assessedBy: Literal["seed", "pipeline"]
    pipelineVersion: str | None


class StudyRob1Json(TypedDict):
    """A Seed's RoB 1 for the whole study; its overall follows the Cochrane rule."""

    study: StudyJson
    tool: Literal["rob1"]
    overall: RoB1Level
    overallDerived: Literal[True]
    domains: list[Rob1DomainJson]
    assessedBy: Literal["seed"]
    pipelineVersion: None


class StudyRobNotAssessedJson(TypedDict):
    study: StudyJson
    tool: None
    overall: None
    overallDerived: Literal[False]
    domains: list[None]
    """Always empty."""
    assessedBy: Literal["seed", "pipeline"]
    pipelineVersion: str | None


StudyRobJson = StudyRob2Json | StudyRob1Json | StudyRobNotAssessedJson


def certainty_json(rated: ComparisonCertainty) -> CertaintyJson:
    return {
        "treatment": rated.treatment,
        "versus": rated.versus,
        "level": rated.level,
        "domains": {
            "withinStudyBias": _domain(rated.within_study_bias),
            "reportingBias": _domain(rated.reporting_bias),
            "imprecision": _domain(rated.imprecision),
            "heterogeneity": _domain(rated.heterogeneity),
            "incoherence": _domain(rated.incoherence),
        },
    }


def _domain(rating: DomainRating) -> DomainRatingJson:
    return {"concern": rating.concern, "reason": rating.reason}


@dataclass(frozen=True)
class StudyRob:
    """One study's risk of bias judgement for one Outcome, and who made it."""

    study_id: str
    judgement: RoBJudgement | None
    """RoB 2 for the Outcome, or a Seed's RoB 1 for the whole study; None until the study
    has been assessed for this Outcome."""
    pipeline_version: str | None
    """The Pipeline Version that judged it, or None for a Seed study's own judgement."""


def study_rob_json(rob: StudyRob, study: StudyJson) -> StudyRobJson:
    judgement = rob.judgement
    assessed_by: Literal["seed", "pipeline"] = (
        "seed" if rob.pipeline_version is None else "pipeline"
    )
    match judgement:
        case None:
            return {
                "study": study,
                "tool": None,
                "overall": None,
                "overallDerived": False,
                "domains": [],
                "assessedBy": assessed_by,
                "pipelineVersion": rob.pipeline_version,
            }
        case RoB1Judgement():
            return {
                "study": study,
                "tool": "rob1",
                "overall": judgement.overall,
                "overallDerived": True,
                "domains": [
                    {
                        "domain": d,
                        "level": judgement.domains[d],
                        "support": judgement.support.get(d),
                    }
                    for d in ROB1_DOMAINS
                    if d in judgement.domains
                ],
                "assessedBy": "seed",
                "pipelineVersion": None,
            }
        case RoB2Judgement():
            return {
                "study": study,
                "tool": "rob2",
                "overall": judgement.overall,
                "overallDerived": judgement.overall_derived,
                "domains": [
                    {
                        "domain": d,
                        "level": judgement.domains[d],
                        "support": judgement.support.get(d),
                    }
                    for d in ROB2_DOMAINS
                    if d in judgement.domains
                ],
                "assessedBy": assessed_by,
                "pipelineVersion": rob.pipeline_version,
            }
