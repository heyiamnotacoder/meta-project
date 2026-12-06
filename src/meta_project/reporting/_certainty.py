"""Each comparison's certainty rating and each study's risk of bias judgement (RoB 2, or a
Seed's RoB 1), as the site shows them for one Outcome (ADR-0012). The shapes mirror
`schema/snapshot.schema.json`."""

from collections.abc import Mapping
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


class RobDomainJson(TypedDict):
    domain: RoB2Domain | RoB1Domain
    level: RoB2Level | RoB1Level
    support: str | None


class StudyRobJson(TypedDict):
    study: StudyJson
    overall: RoB2Level | RoB1Level | None
    """None until the study has been assessed for this Outcome."""
    overallDerived: bool
    domains: list[RobDomainJson]
    assessedBy: Literal["seed", "pipeline"]
    pipelineVersion: str | None
    tool: Literal["rob2", "rob1"]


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
    judgement: RoB2Judgement | RoB1Judgement | None
    """RoB 2 for the Outcome, or a Seed's RoB 1 for the whole study; None until the study
    has been assessed for this Outcome."""
    pipeline_version: str | None
    """The Pipeline Version that judged it, or None for a Seed study's own judgement."""


def study_rob_json(rob: StudyRob, study: StudyJson) -> StudyRobJson:
    judgement = rob.judgement
    result: StudyRobJson = {
        "study": study,
        "overall": None,
        "overallDerived": False,
        "domains": [],
        "assessedBy": "seed" if rob.pipeline_version is None else "pipeline",
        "pipelineVersion": rob.pipeline_version,
        "tool": "rob2",
    }
    match judgement:
        case None:
            return result
        case RoB1Judgement():
            # A Seed gives RoB 1's domains only; the overall follows the Cochrane rule.
            return result | {
                "overall": judgement.overall,
                "overallDerived": True,
                "domains": _domains(judgement.domains, judgement.support, ROB1_DOMAINS),
                "tool": "rob1",
            }
        case RoB2Judgement():
            return result | {
                "overall": judgement.overall,
                "overallDerived": judgement.overall_derived,
                "domains": _domains(judgement.domains, judgement.support, ROB2_DOMAINS),
            }


def _domains(
    levels: Mapping[str, RoB2Level | RoB1Level],
    support: Mapping[str, str],
    order: tuple[RoB2Domain, ...] | tuple[RoB1Domain, ...],
) -> list[RobDomainJson]:
    """The judged domains, in the tool's order."""
    return [
        {"domain": d, "level": levels[d], "support": support.get(d)} for d in order if d in levels
    ]
