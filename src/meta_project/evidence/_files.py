"""Plain-text (YAML) evidence files (ADR-0001). Nothing outside `evidence` reads them.

Layout of one Living Meta-analysis:

    <root>/<id>/living-meta-analysis.yaml   the definition
    <root>/<id>/studies/<study>.yaml        one file per Included Study
    <root>/<id>/screening-ledger.jsonl      the Screening Ledger (ADR-0005)
    <root>/<id>/escalations/<escalation>.yaml  one file per Escalation (ADR-0009)

A study file holds arm-level data under `outcomes`, and may list Outcomes it reports
without usable data, each with one sentence for the reader:

    not_extractable: {<outcome>: <why>}     reported, but no numbers could be extracted
    unusable_design: {<outcome>: <why>}     e.g. a crossover trial without paired data

and its RoB 2 judgement once it has one (ADR-0012):

    rob:
      by: seed | pipeline                  the Seed's own judgement, or the pipeline's
      overall: low | some-concerns | high
      domains: {randomisation: ..., deviations_from_intervention: ..., missing_outcome_data: ...,
                outcome_measurement: ..., selection_of_reported_result: ...}
                                           all five, or left out if the Seed gave only overall
      pipeline_version: <version>          by: pipeline only, with
      assessed_on: <YYYY-MM-DD>
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Literal, cast

import yaml

from meta_project.evidence._escalations import ESCALATIONS_DIR, read_escalations
from meta_project.evidence._ledger import LEDGER_FILE, read_ledger
from meta_project.evidence._types import (
    PURPOSES,
    ROB_DOMAINS,
    ROB_LEVELS,
    STUDY_REPORTS,
    ArmCount,
    Direction,
    Effects,
    EvidenceError,
    EvidenceState,
    FrequentistStyle,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    Outcome,
    PipelineAssessment,
    Purpose,
    ReportedWithoutData,
    RobJudgement,
    RobLevel,
    SearchStrategy,
    StudyReport,
    Treatment,
    without_superseded_registry_results,
)

DEFINITION_FILE = "living-meta-analysis.yaml"
STUDIES_DIR = "studies"
NO_DATA_KEYS: dict[str, NoDataReason] = {
    "not_extractable": "data-not-extractable",
    "unusable_design": "unusable-design",
}


def list_ids(root: Path) -> tuple[str, ...]:
    return tuple(sorted(p.parent.name for p in root.glob(f"*/{DEFINITION_FILE}")))


def read_state(root: Path, living_meta_analysis_id: str) -> EvidenceState:
    folder = root / living_meta_analysis_id
    with _malformed_as_evidence_error(folder):
        return _read_state(folder, living_meta_analysis_id)


def read_definition(root: Path, living_meta_analysis_id: str) -> LivingMetaAnalysisDefinition:
    folder = root / living_meta_analysis_id
    with _malformed_as_evidence_error(folder):
        return _read_definition(folder, living_meta_analysis_id)


@contextmanager
def _malformed_as_evidence_error(folder: Path) -> Iterator[None]:
    try:
        yield
    except EvidenceError:
        raise
    except (KeyError, TypeError, ValueError) as error:
        raise EvidenceError(f"{folder}: malformed evidence ({error!r})") from error


def _read_definition(folder: Path, living_meta_analysis_id: str) -> LivingMetaAnalysisDefinition:
    definition = _parse_definition(_read_yaml(folder / DEFINITION_FILE))
    if definition.id != living_meta_analysis_id:
        raise EvidenceError(f"{folder}: id {definition.id!r} does not match its folder")
    return definition


def _read_state(folder: Path, living_meta_analysis_id: str) -> EvidenceState:
    definition = _read_definition(folder, living_meta_analysis_id)
    # A Registry Result whose journal publication is also on file is replaced by it
    # (ADR-0007), even if its file has not been removed yet.
    studies = without_superseded_registry_results(
        _parse_study(_read_yaml(path), definition, path)
        for path in sorted((folder / STUDIES_DIR).glob("*.yaml"))
    )
    return EvidenceState(
        definition=definition,
        studies=studies,
        screening_ledger=read_ledger(folder / LEDGER_FILE),
        escalations=read_escalations(folder / ESCALATIONS_DIR),
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EvidenceError(f"missing evidence file: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvidenceError(f"{path}: expected a mapping at the top level")
    return data


def _parse_definition(data: dict[str, Any]) -> LivingMetaAnalysisDefinition:
    framework = _one_of(data["framework"], ("frequentist",), "framework")
    effects = _one_of(data["model"]["effects"], ("common", "random"), "model.effects")
    style = _one_of(data["model"].get("style", "netmeta"), ("netmeta", "stata-reml"), "model.style")
    treatments = tuple(Treatment(id=str(t["id"]), name=str(t["name"])) for t in data["treatments"])
    outcomes = tuple(
        Outcome(
            id=str(o["id"]),
            name=str(o["name"]),
            kind=cast(Literal["binary"], _one_of(o["kind"], ("binary",), "kind")),
            effect_measure=cast(
                Literal["OR"], _one_of(o["effect_measure"], ("OR",), "effect_measure")
            ),
            better=cast(Direction, _one_of(o["better"], ("higher", "lower"), "better")),
        )
        for o in data["outcomes"]
    )
    reference = str(data["reference_treatment"])
    if reference not in {t.id for t in treatments}:
        raise EvidenceError(f"reference treatment {reference!r} is not a Treatment")
    eligibility_rule = data.get("eligibility_rule")
    search = _parse_search(data["search"]) if "search" in data else None
    if search is not None and not eligibility_rule:
        raise EvidenceError(
            "a Living Meta-analysis with a Search Strategy needs an eligibility_rule"
        )
    return LivingMetaAnalysisDefinition(
        id=str(data["id"]),
        title=str(data["title"]),
        condition=str(data["condition"]),
        framework=cast(Literal["frequentist"], framework),
        effects=cast(Effects, effects),
        reference_treatment=reference,
        treatments=treatments,
        outcomes=outcomes,
        eligibility_rule=None if eligibility_rule is None else str(eligibility_rule).strip(),
        search=search,
        style=cast(FrequentistStyle, style),
        purpose=cast(Purpose, _one_of(data.get("purpose", "live"), PURPOSES, "purpose")),
    )


def _parse_search(data: dict[str, Any]) -> SearchStrategy:
    seed_last_search = data["seed_last_search"]
    if not isinstance(seed_last_search, date):
        raise EvidenceError("search.seed_last_search must be a date (YYYY-MM-DD)")
    queries = {str(source): str(query).strip() for source, query in data["queries"].items()}
    if not queries:
        raise EvidenceError("search.queries must name at least one source")
    return SearchStrategy(seed_last_search=seed_last_search, queries=queries)


def _parse_study(
    data: dict[str, Any], definition: LivingMetaAnalysisDefinition, path: Path
) -> IncludedStudy:
    treatment_ids = {t.id for t in definition.treatments}
    outcome_ids = {o.id for o in definition.outcomes}
    outcomes: dict[str, tuple[ArmCount, ...]] = {}
    for outcome_id, arms in (data.get("outcomes") or {}).items():
        if outcome_id not in outcome_ids:
            raise EvidenceError(f"{path}: unknown Outcome {outcome_id!r}")
        counts = tuple(
            ArmCount(treatment=str(a["treatment"]), events=int(a["events"]), total=int(a["total"]))
            for a in arms
        )
        for arm in counts:
            if arm.treatment not in treatment_ids:
                raise EvidenceError(f"{path}: unknown Treatment {arm.treatment!r}")
            if not 0 <= arm.events <= arm.total:
                raise EvidenceError(f"{path}: events must be between 0 and total")
        outcomes[str(outcome_id)] = counts
    pmid = data.get("pmid")
    return IncludedStudy(
        id=str(data["id"]),
        label=str(data["label"]),
        outcomes=outcomes,
        pmid=None if pmid is None else str(pmid),
        registry_ids=_registry_ids(data.get("registry_ids", []), path),
        report=cast(
            StudyReport, _one_of(data.get("report", "journal_publication"), STUDY_REPORTS, "report")
        ),
        reported_without_data=_parse_without_data(data, outcomes, outcome_ids, path),
        rob=_parse_rob(data["rob"], path) if data.get("rob") is not None else None,
    )


def _registry_ids(value: object, path: Path) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise EvidenceError(f"{path}: registry_ids must be a list")
    return tuple(str(i) for i in value)


def _parse_rob(data: dict[str, Any], path: Path) -> RobJudgement:
    by = _one_of(data["by"], ("seed", "pipeline"), f"{path}: rob.by")
    domains = data.get("domains")
    if domains is not None and set(domains) != set(ROB_DOMAINS):
        raise EvidenceError(f"{path}: rob.domains must give all of {ROB_DOMAINS}, or be left out")
    assessed_by: Literal["seed"] | PipelineAssessment = "seed"
    if by == "pipeline":
        version, assessed_on = data.get("pipeline_version"), data.get("assessed_on")
        if not version or not isinstance(assessed_on, date):
            raise EvidenceError(
                f"{path}: a pipeline RoB judgement needs pipeline_version and assessed_on"
            )
        assessed_by = PipelineAssessment(pipeline_version=str(version), assessed_on=assessed_on)
    return RobJudgement(
        overall=_rob_level(data["overall"], path, "overall"),
        domains=None
        if domains is None
        else {d: _rob_level(domains[d], path, d) for d in ROB_DOMAINS},
        assessed_by=assessed_by,
    )


def _rob_level(value: object, path: Path, field: str) -> RobLevel:
    return cast(RobLevel, _one_of(value, ROB_LEVELS, f"{path}: rob {field}"))


def _parse_without_data(
    data: dict[str, Any],
    with_data: dict[str, tuple[ArmCount, ...]],
    outcome_ids: set[str],
    path: Path,
) -> dict[str, ReportedWithoutData]:
    without: dict[str, ReportedWithoutData] = {}
    for key, reason in NO_DATA_KEYS.items():
        for outcome_id, detail in (data.get(key) or {}).items():
            if outcome_id not in outcome_ids:
                raise EvidenceError(f"{path}: unknown Outcome {outcome_id!r} in {key}")
            if outcome_id in with_data or outcome_id in without:
                raise EvidenceError(f"{path}: Outcome {outcome_id!r} is recorded twice")
            if not isinstance(detail, str) or not detail.strip():
                raise EvidenceError(f"{path}: {key}.{outcome_id} needs a sentence for the reader")
            without[str(outcome_id)] = ReportedWithoutData(reason, detail.strip())
    return without


def _one_of(value: object, allowed: tuple[str, ...], field: str) -> str:
    if value not in allowed:
        raise EvidenceError(f"{field} must be one of {allowed}, got {value!r}")
    return str(value)
