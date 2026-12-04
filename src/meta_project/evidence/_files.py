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

It may also record its `design`, where each Outcome's numbers came from (`sources`) and
RoB 2 per Outcome (`rob2`).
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
    ROB2_LEVELS,
    STUDY_DESIGNS,
    STUDY_REPORTS,
    ArmCount,
    DataSource,
    Direction,
    Effects,
    EvidenceError,
    EvidenceState,
    FrequentistStyle,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    NoDataReason,
    Outcome,
    Purpose,
    ReportedWithoutData,
    Republish,
    RoB2Judgement,
    RoB2Level,
    SearchStrategy,
    SeedMetaAnalysis,
    SignOff,
    StudyDesign,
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
    seed = _parse_seed(data["seed"]) if "seed" in data else None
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
        seed=seed,
    )


def _parse_search(data: dict[str, Any]) -> SearchStrategy:
    seed_last_search = data["seed_last_search"]
    if not isinstance(seed_last_search, date):
        raise EvidenceError("search.seed_last_search must be a date (YYYY-MM-DD)")
    queries = {str(source): str(query).strip() for source, query in data["queries"].items()}
    if not queries:
        raise EvidenceError("search.queries must name at least one source")
    return SearchStrategy(seed_last_search=seed_last_search, queries=queries)


def _parse_seed(data: dict[str, Any]) -> SeedMetaAnalysis:
    signed = data.get("data_signed_off")
    return SeedMetaAnalysis(
        citation=str(data["citation"]).strip(),
        doi=str(data["doi"]),
        pmid=str(data["pmid"]),
        data=str(data["data"]),
        last_search=_date(data["last_search"], "seed.last_search"),
        republish=cast(
            Republish,
            _one_of(data["republish"], ("arm-level", "derived-estimates-only"), "seed.republish"),
        ),
        data_signed_off=None
        if signed is None
        else SignOff(by=str(signed["by"]), on=_date(signed["date"], "seed.data_signed_off.date")),
    )


def _date(value: object, field: str) -> date:
    if not isinstance(value, date):
        raise EvidenceError(f"{field} must be a date (YYYY-MM-DD)")
    return value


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
    design = data.get("design")
    sources = {
        str(o): DataSource(
            file=str(src["file"]),
            rows=tuple(int(r) for r in src["rows"]),
            note=None if src.get("note") is None else str(src["note"]).strip(),
        )
        for o, src in (data.get("sources") or {}).items()
    }
    rob2 = {str(o): _parse_rob2(j) for o, j in (data.get("rob2") or {}).items()}
    for key, by_outcome in (("sources", sources), ("rob2", rob2)):
        unknown = set(by_outcome) - set(outcomes)
        if unknown:
            raise EvidenceError(f"{path}: {key} for Outcomes without data: {sorted(unknown)}")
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
        design=None
        if design is None
        else cast(StudyDesign, _one_of(design, STUDY_DESIGNS, "design")),
        sources=sources,
        rob2=rob2,
    )


def _registry_ids(value: object, path: Path) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise EvidenceError(f"{path}: registry_ids must be a list")
    return tuple(str(i) for i in value)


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


def _parse_rob2(data: dict[str, Any]) -> RoB2Judgement:
    def level(value: object, field: str) -> RoB2Level:
        return cast(RoB2Level, _one_of(value, ROB2_LEVELS, field))

    return RoB2Judgement(
        overall=level(data["overall"], "rob2.overall"),
        domains={str(d): level(v, f"rob2.{d}") for d, v in (data.get("domains") or {}).items()},
    )


def write_study(root: Path, living_meta_analysis_id: str, study: IncludedStudy) -> Path:
    """Write one study file, replacing any file of the same study. The result is read back
    and checked against the definition, so a malformed study is never left behind."""
    folder = root / living_meta_analysis_id
    definition = _parse_definition(_read_yaml(folder / DEFINITION_FILE))
    path = folder / STUDIES_DIR / f"{study.id}.yaml"
    text = yaml.safe_dump(_study_data(study), sort_keys=False, allow_unicode=True, width=100)
    if _parse_study(yaml.safe_load(text), definition, path) != study:
        raise EvidenceError(f"{path}: study does not survive a round trip")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _study_data(study: IncludedStudy) -> dict[str, Any]:
    data: dict[str, Any] = {"id": study.id, "label": study.label}
    if study.pmid is not None:
        data["pmid"] = study.pmid
    if study.registry_ids:
        data["registry_ids"] = list(study.registry_ids)
    if study.report != "journal_publication":
        data["report"] = study.report
    if study.design is not None:
        data["design"] = study.design
    data["outcomes"] = {
        o: [{"treatment": a.treatment, "events": a.events, "total": a.total} for a in arms]
        for o, arms in study.outcomes.items()
    }
    for key, reason in NO_DATA_KEYS.items():
        without = {
            o: w.detail for o, w in study.reported_without_data.items() if w.reason == reason
        }
        if without:
            data[key] = without
    if study.sources:
        data["sources"] = {
            o: {"file": s.file, "rows": list(s.rows)} | ({"note": s.note} if s.note else {})
            for o, s in study.sources.items()
        }
    if study.rob2:
        data["rob2"] = {
            o: {"overall": j.overall, "domains": dict(j.domains)} for o, j in study.rob2.items()
        }
    return data


def _one_of(value: object, allowed: tuple[str, ...], field: str) -> str:
    if value not in allowed:
        raise EvidenceError(f"{field} must be one of {allowed}, got {value!r}")
    return str(value)
