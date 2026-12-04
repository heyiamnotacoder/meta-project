"""Each comparison's certainty rating and each study's RoB 2 judgement, as the site shows
them (ADR-0012). The shapes mirror `schema/snapshot.schema.json`."""

from typing import Literal, TypedDict

from meta_project.certainty import CertaintyLevel, ComparisonCertainty, Concern, DomainRating
from meta_project.evidence import RobJudgement, RobLevel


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


class RobDomainsJson(TypedDict):
    randomisation: RobLevel
    deviationsFromIntervention: RobLevel
    missingOutcomeData: RobLevel
    outcomeMeasurement: RobLevel
    selectionOfReportedResult: RobLevel


class RobJson(TypedDict):
    overall: RobLevel
    domains: RobDomainsJson | None
    assessedBy: Literal["seed", "pipeline"]
    pipelineVersion: str | None
    assessedOn: str | None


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


def rob_json(rob: RobJudgement) -> RobJson:
    by = rob.assessed_by
    domains = rob.domains
    return {
        "overall": rob.overall,
        "domains": None
        if domains is None
        else {
            "randomisation": domains["randomisation"],
            "deviationsFromIntervention": domains["deviations_from_intervention"],
            "missingOutcomeData": domains["missing_outcome_data"],
            "outcomeMeasurement": domains["outcome_measurement"],
            "selectionOfReportedResult": domains["selection_of_reported_result"],
        },
        "assessedBy": "seed" if by == "seed" else "pipeline",
        "pipelineVersion": None if by == "seed" else by.pipeline_version,
        "assessedOn": None if by == "seed" else by.assessed_on.isoformat(),
    }
