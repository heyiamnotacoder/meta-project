"""Plain-text (YAML) evidence files (ADR-0001). Nothing outside `evidence` reads them.

Layout of one Living Meta-analysis:

    <root>/<id>/living-meta-analysis.yaml   the definition
    <root>/<id>/added-treatments.yaml       Treatments the pipeline created (ADR-0012)
    <root>/<id>/studies/<study>.yaml        one file per Included Study
    <root>/<id>/source-texts/<study>.md     the text the pipeline extracted that study from
    <root>/<id>/screening-ledger.jsonl      the Screening Ledger (ADR-0005)
    <root>/<id>/escalations/<escalation>.yaml  one file per Escalation (ADR-0009)
    <root>/<id>/update-notes/<version>.yaml  one Update Note per published version (ADR-0011)
    <root>/<id>/versions/<version>.json      the frozen site snapshot of that version

A study file holds each Outcome's data under `outcomes`: arm-level data, one entry per arm,
of the Outcome's kind,

    binary:      {treatment: <id>, events: <int>, total: <int>}
    continuous:  {treatment: <id>, mean: <number>, sd: <number>, total: <int>}

or contrast-level data (ADR-0017), estimates on the analysis scale vs a baseline arm, with
the baseline's `se` required for two or more contrasts and every `total` optional:

    baseline:  {treatment: <id>, se: <number>, total: <int>}
    contrasts: [{treatment: <id>, estimate: <number>, se: <number>, total: <int>}, ...]

It may list Outcomes it reports without usable data, each with one sentence for the reader:

    not_extractable: {<outcome>: <why>}     reported, but no numbers could be extracted
    unusable_design: {<outcome>: <why>}     e.g. a crossover trial without paired data

It may also record its `design`, its `age_group` (adults or children) with its `ages` as
the source states them (ADR-0031), where each Outcome's numbers came from (`sources`),
RoB 2 per Outcome (`rob2`) and, for a Seed that used the original tool, the study's RoB 1
judgement (`rob1`).
"""

import json
import re
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, cast

import yaml

from meta_project.evidence._escalations import ESCALATIONS_DIR, read_escalations
from meta_project.evidence._ledger import LEDGER_FILE, read_ledger
from meta_project.evidence._types import (
    AGE_GROUPS,
    EFFECT_MEASURES,
    PURPOSES,
    REPUBLISH,
    ROB1_DOMAINS,
    ROB1_LEVELS,
    ROB2_DOMAINS,
    ROB2_LEVELS,
    SOURCE_KINDS,
    STUDY_DESIGNS,
    STUDY_REPORTS,
    AgeGroup,
    Analysis,
    ArmContrast,
    ArmCount,
    ArmData,
    ArmMean,
    BaselineArm,
    BayesianAnalysis,
    BayesianPriors,
    ContrastData,
    DataSource,
    Direction,
    EffectMeasure,
    Effects,
    EvidenceError,
    EvidenceState,
    EvidenceUpdate,
    ExtractionProvenance,
    FrequentistAnalysis,
    FrequentistStyle,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    LogNormalVariance,
    NoDataReason,
    Outcome,
    OutcomeData,
    OutcomeKind,
    OutcomeReproduction,
    PublishedEstimate,
    Purpose,
    ReportedWithoutData,
    ReproducedEstimate,
    ReproducedRank,
    Republish,
    RoB1Judgement,
    RoB1Level,
    RoB2Judgement,
    RoB2Level,
    SearchStrategy,
    SeedMetaAnalysis,
    SeedReproduction,
    SignOff,
    SourceKind,
    StudyDesign,
    StudyReport,
    Trace,
    Treatment,
    TreatmentAddition,
    UpdateNote,
    treatments_of,
    without_superseded_registry_results,
)

DEFINITION_FILE = "living-meta-analysis.yaml"
PROSPERO_ID = re.compile(r"CRD\d{11,12}")
"""A PROSPERO registration number: 11 digits on older records, 12 since 2025."""
SEED_REPRODUCTION_FILE = "seed-reproduction.yaml"
STUDIES_DIR = "studies"
NO_DATA_KEYS: dict[str, NoDataReason] = {
    "not_extractable": "data-not-extractable",
    "unusable_design": "unusable-design",
}
ADDED_TREATMENTS_FILE = "added-treatments.yaml"
NOTES_DIR = "update-notes"
VERSIONS_DIR = "versions"
SOURCE_TEXTS_DIR = "source-texts"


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
    """The definition, with the Treatments the pipeline added after the Seed's."""
    definition = _parse_definition(_read_yaml(folder / DEFINITION_FILE))
    if definition.id != living_meta_analysis_id:
        raise EvidenceError(f"{folder}: id {definition.id!r} does not match its folder")
    return definition.with_treatments(read_added_treatments(folder / ADDED_TREATMENTS_FILE))


def read_added_treatments(path: Path) -> tuple[Treatment, ...]:
    """Treatments added to a network, in the `added-treatments.yaml` format, read from
    anywhere: the Reference Extraction keeps the ones its studies use outside the store
    (#98). None when there is no such file."""
    if not path.is_file():
        return ()
    with _malformed_as_evidence_error(path):
        return _read_added_treatments(_read_yaml(path))


def _read_added_treatments(data: dict[str, Any]) -> tuple[Treatment, ...]:
    return tuple(
        Treatment(
            id=str(t["id"]),
            name=str(t["name"]),
            added=TreatmentAddition(version=str(t["version"]), study=str(t["study"])),
        )
        for t in data["treatments"]
    )


def write_added_treatments(path: Path, treatments: Iterable[Treatment]) -> None:
    """Treatments added to a network, written in the `added-treatments.yaml` format
    anywhere (the settled Reference Extraction's, #98)."""
    _write_yaml(path, _serialise_treatments(treatments))


def _serialise_added_treatments(definition: LivingMetaAnalysisDefinition) -> dict[str, Any]:
    return _serialise_treatments(definition.treatments)


def _serialise_treatments(treatments: Iterable[Treatment]) -> dict[str, Any]:
    return {
        "treatments": [
            {"id": t.id, "name": t.name, "version": t.added.version, "study": t.added.study}
            for t in treatments
            if t.added is not None
        ]
    }


def _read_state(folder: Path, living_meta_analysis_id: str) -> EvidenceState:
    definition = _read_definition(folder, living_meta_analysis_id)
    # A Registry Result whose journal publication is also on file is replaced by it
    # (ADR-0007), even if its file has not been removed yet.
    studies = without_superseded_registry_results(
        _parse_study(data, definition, path) for path, data in _study_files(folder)
    )
    notes = sorted(
        (_parse_note(_read_yaml(path)) for path in (folder / NOTES_DIR).glob("*.yaml")),
        key=lambda note: (note.date, _version_order(note.version)),
    )
    return EvidenceState(
        definition=definition,
        studies=studies,
        screening_ledger=read_ledger(folder / LEDGER_FILE),
        update_notes=tuple(notes),
        escalations=read_escalations(folder / ESCALATIONS_DIR),
        seed_reproduction=_read_seed_reproduction(folder / SEED_REPRODUCTION_FILE),
    )


def _read_seed_reproduction(path: Path) -> SeedReproduction | None:
    if not path.is_file():
        return None
    data = _read_yaml(path)

    def number(value: object) -> float | None:
        return None if value is None else float(cast(float, value))

    return SeedReproduction(
        run_on=_date(data["run_on"], "seed reproduction run_on"),
        tolerance=str(data["tolerance"]),
        outcomes=tuple(
            OutcomeReproduction(
                outcome=str(o["outcome"]),
                source=str(o["source"]),
                trace=(
                    Trace(
                        why=str(o["trace"]["why"]),
                        treatments=tuple(str(t) for t in o["trace"]["treatments"]),
                    )
                    if o.get("trace")
                    else None
                ),
                estimates=tuple(
                    ReproducedEstimate(
                        published=PublishedEstimate(
                            str(e["treatment"]),
                            str(e["published"][0]),
                            str(e["published"][1]),
                            str(e["published"][2]),
                        ),
                        estimate=number(e["ours"][0]),
                        lower=number(e["ours"][1]),
                        upper=number(e["ours"][2]),
                        matches=bool(e["matches"]),
                    )
                    for e in o.get("estimates", ())
                ),
                ranks=tuple(
                    ReproducedRank(
                        treatment=str(r["treatment"]),
                        published=str(r["published"]),
                        ours=number(r["ours"]),
                        matches=bool(r["matches"]),
                    )
                    for r in o.get("ranks", ())
                ),
                not_published=(
                    str(o["not_published"]) if o.get("not_published") is not None else None
                ),
            )
            for o in data["outcomes"]
        ),
    )


def write_seed_reproduction(
    root: Path, living_meta_analysis_id: str, reproduction: SeedReproduction
) -> Path:
    """Replace the Living Meta-analysis's Seed Reproduction record."""
    path = root / living_meta_analysis_id / SEED_REPRODUCTION_FILE

    def rounded(value: float | None) -> float | None:
        return None if value is None else round(value, 4)

    _write_yaml(
        path,
        {
            "run_on": reproduction.run_on,
            "tolerance": reproduction.tolerance,
            "outcomes": [
                {"outcome": o.outcome, "source": o.source}
                | (
                    {"trace": {"why": o.trace.why, "treatments": list(o.trace.treatments)}}
                    if o.trace
                    else {}
                )
                | ({"not_published": o.not_published} if o.not_published is not None else {})
                | {
                    "estimates": [
                        {
                            "treatment": e.published.treatment,
                            "published": [
                                e.published.estimate,
                                e.published.lower,
                                e.published.upper,
                            ],
                            "ours": [rounded(e.estimate), rounded(e.lower), rounded(e.upper)],
                            "matches": e.matches,
                        }
                        for e in o.estimates
                    ]
                }
                | (
                    {
                        "ranks": [
                            {
                                "treatment": r.treatment,
                                "published": r.published,
                                "ours": rounded(r.ours),
                                "matches": r.matches,
                            }
                            for r in o.ranks
                        ]
                    }
                    if o.ranks
                    else {}
                )
                for o in reproduction.outcomes
            ],
        },
    )
    return path


def write_update(root: Path, living_meta_analysis_id: str, update: EvidenceUpdate) -> None:
    """Write one update: its studies, Update Note and frozen version, after checking all of
    them, so that a bad update writes nothing (ADR-0011)."""
    folder = root / living_meta_analysis_id
    before = read_state(root, living_meta_analysis_id)
    after = before.with_treatments(update.treatments).with_studies(update.studies)
    version = update.note.version
    if version in {note.version for note in before.update_notes}:
        raise EvidenceError(f"{folder}: version {version} is already published")
    new_ids = {s.id for s in after.studies} - {s.id for s in before.studies}
    new_files = {
        folder / STUDIES_DIR / f"{study.id}.yaml": _serialise_study(study)
        for study in after.studies
        if study.id in new_ids
    }
    for path, data in new_files.items():
        if path.exists():
            raise EvidenceError(f"{path}: a study file with this name already exists")
        _parse_study(data, after.definition, path)
    _check_source_texts(update, new_ids, folder)
    kept_ids = {s.id for s in after.studies}
    removed = [path for path, data in _study_files(folder) if str(data["id"]) not in kept_ids]
    removed += [
        path
        for path in sorted((folder / SOURCE_TEXTS_DIR).glob("*.md"))
        if path.stem not in kept_ids
    ]

    if update.treatments:
        _write_yaml(folder / ADDED_TREATMENTS_FILE, _serialise_added_treatments(after.definition))
    for path, data in new_files.items():
        _write_yaml(path, data)
    for study_id, text in update.source_texts.items():
        if study_id in new_ids:  # not a Registry Result its publication replaced at once
            _write_text(folder / SOURCE_TEXTS_DIR / f"{study_id}.md", text)
    for path in removed:
        path.unlink()
    _write_yaml(folder / NOTES_DIR / f"{version}.yaml", _serialise_note(update.note))
    versions = folder / VERSIONS_DIR
    versions.mkdir(exist_ok=True)
    (versions / f"{version}.json").write_text(
        json.dumps(update.snapshot, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def read_version(root: Path, living_meta_analysis_id: str, version: str) -> dict[str, Any]:
    path = root / living_meta_analysis_id / VERSIONS_DIR / f"{version}.json"
    if not path.is_file():
        raise EvidenceError(f"missing version file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvidenceError(f"{path}: expected a JSON object")
    return data


def read_source_text(root: Path, living_meta_analysis_id: str, study_id: str) -> str:
    path = root / living_meta_analysis_id / SOURCE_TEXTS_DIR / f"{study_id}.md"
    if not path.is_file():
        raise EvidenceError(f"no source text is stored for study {study_id}: {path}")
    with path.open(encoding="utf-8", newline="") as file:
        return file.read()


def _check_source_texts(update: EvidenceUpdate, new_ids: set[str], folder: Path) -> None:
    """Every study the pipeline extracts comes with the text it read (#14), and a text
    belongs to a study of this update (which may be replaced within it, ADR-0007)."""
    if stray := sorted(set(update.source_texts) - {s.id for s in update.studies}):
        raise EvidenceError(f"{folder}: source text for a study not added here: {stray}")
    extracted = {s.id for s in update.studies if s.extraction is not None} & new_ids
    if missing := sorted(extracted - set(update.source_texts)):
        raise EvidenceError(f"{folder}: no source text for extracted study {missing}")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:  # exactly as it was read
        file.write(text)


def _study_files(folder: Path) -> list[tuple[Path, dict[str, Any]]]:
    return [(path, _read_yaml(path)) for path in sorted((folder / STUDIES_DIR).glob("*.yaml"))]


def _write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8"
    )


def _version_order(version: str) -> int:
    """`2026-12-03` is the first update of the day, `2026-12-03-2` the second."""
    suffix = version[len("YYYY-MM-DD") + 1 :]
    return int(suffix) if suffix else 1


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EvidenceError(f"missing evidence file: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvidenceError(f"{path}: expected a mapping at the top level")
    return data


def _parse_definition(data: dict[str, Any]) -> LivingMetaAnalysisDefinition:
    analysis = _parse_analysis(data["framework"], data["model"])
    treatments = tuple(Treatment(id=str(t["id"]), name=str(t["name"])) for t in data["treatments"])
    outcomes = tuple(_parse_outcome(o) for o in data["outcomes"])
    reference = str(data["reference_treatment"])
    if reference not in {t.id for t in treatments}:
        raise EvidenceError(f"reference treatment {reference!r} is not a Treatment")
    eligibility_rule = _rule(data.get("eligibility_rule"))
    search = _parse_search(data["search"]) if "search" in data else None
    seed = _parse_seed(data["seed"]) if "seed" in data else None
    if search is not None and not eligibility_rule:
        raise EvidenceError(
            "a Living Meta-analysis with a Search Strategy needs an eligibility_rule"
        )
    if search is not None and seed is not None and search.seed_last_search != seed.last_search:
        raise EvidenceError(
            f"search.seed_last_search ({search.seed_last_search}) must be the Seed's last "
            f"search ({seed.last_search}): the first window starts there"
        )
    prospero = data.get("prospero")
    if prospero is not None and not PROSPERO_ID.fullmatch(str(prospero)):
        raise EvidenceError(f"prospero: {prospero!r} is not a PROSPERO registration number")
    return LivingMetaAnalysisDefinition(
        id=str(data["id"]),
        title=str(data["title"]),
        condition=str(data["condition"]),
        analysis=analysis,
        reference_treatment=reference,
        treatments=treatments,
        outcomes=outcomes,
        eligibility_rule=eligibility_rule,
        extraction_rule=_rule(data.get("extraction_rule")),
        search=search,
        purpose=cast(Purpose, _one_of(data.get("purpose", "real"), PURPOSES, "purpose")),
        seed=seed,
        prospero=None if prospero is None else str(prospero),
        proof_of_concept=_sign_off(data.get("proof_of_concept"), "proof_of_concept"),
        analysed_age_group=_age_group(data.get("analysed_age_group"), "analysed_age_group"),
    )


def _rule(value: object) -> str | None:
    """A rule's text (eligibility, extraction), or None when the definition has none."""
    text = "" if value is None else str(value).strip()
    return text or None


def _parse_outcome(data: dict[str, Any]) -> Outcome:
    kind = cast(OutcomeKind, _one_of(data["kind"], tuple(EFFECT_MEASURES), "kind"))
    all_measures = tuple(m for measures in EFFECT_MEASURES.values() for m in measures)
    return Outcome(
        id=str(data["id"]),
        name=str(data["name"]),
        kind=kind,
        effect_measure=cast(
            EffectMeasure, _one_of(data["effect_measure"], all_measures, "effect_measure")
        ),
        better=cast(Direction, _one_of(data["better"], ("higher", "lower"), "better")),
    )


def _parse_analysis(framework: Any, model: dict[str, Any]) -> Analysis:
    effects = cast(Effects, _one_of(model["effects"], ("common", "random"), "model.effects"))
    match _one_of(framework, ("frequentist", "bayesian"), "framework"):
        case "bayesian":
            if "style" in model:
                raise EvidenceError("model.style: only a frequentist analysis takes a style")
            random_seed = model.get("random_seed")
            if not isinstance(random_seed, int) or isinstance(random_seed, bool):
                raise EvidenceError(
                    "model.random_seed: a Bayesian analysis needs an integer random seed"
                )
            return BayesianAnalysis(
                effects=effects, random_seed=random_seed, priors=_parse_priors(model)
            )
        case _:
            for key in ("random_seed", "priors"):
                if key in model:
                    raise EvidenceError(f"model.{key}: only a Bayesian analysis takes it")
            style = _one_of(model.get("style", "netmeta"), ("netmeta", "stata-reml"), "model.style")
            return FrequentistAnalysis(effects=effects, style=cast(FrequentistStyle, style))


def _parse_priors(model: dict[str, Any]) -> dict[OutcomeKind, BayesianPriors]:
    """`model.priors`: a Seed's own gemtc priors, by Outcome kind."""
    priors: dict[OutcomeKind, BayesianPriors] = {}
    for kind, data in _mapping(model.get("priors") or {}, "model.priors").items():
        where = f"model.priors.{kind}"
        _one_of(kind, tuple(EFFECT_MEASURES), "model.priors")
        data = _mapping(data, where)
        _only_keys(data, {"om_scale", "heterogeneity"}, where)
        om_scale = data.get("om_scale")
        heterogeneity = data.get("heterogeneity")
        priors[cast(OutcomeKind, kind)] = BayesianPriors(
            om_scale=None if om_scale is None else _positive(om_scale, f"{where}.om_scale"),
            heterogeneity=None
            if heterogeneity is None
            else _parse_heterogeneity(heterogeneity, f"{where}.heterogeneity"),
        )
    return priors


def _parse_heterogeneity(data: Any, where: str) -> LogNormalVariance:
    data = _mapping(data, where)
    _only_keys(data, {"variance", "meanlog", "sdlog"}, where)
    if data.get("variance") != "lognormal" or not {"meanlog", "sdlog"} <= set(data):
        raise EvidenceError(f"{where}: only {{variance: lognormal, meanlog, sdlog}}")
    meanlog = data["meanlog"]
    if not isinstance(meanlog, int | float) or isinstance(meanlog, bool):
        raise EvidenceError(f"{where}.meanlog: a number")
    return LogNormalVariance(float(meanlog), _positive(data["sdlog"], f"{where}.sdlog"))


def _mapping(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EvidenceError(f"{where}: a mapping")
    return value


def _only_keys(data: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(data) - allowed
    if unknown:
        raise EvidenceError(f"{where}: unknown keys {sorted(unknown)}")


def _positive(value: Any, where: str) -> float:
    if not isinstance(value, int | float) or isinstance(value, bool) or value <= 0:
        raise EvidenceError(f"{where}: a positive number")
    return float(value)


def _parse_search(data: dict[str, Any]) -> SearchStrategy:
    seed_last_search = data["seed_last_search"]
    if not isinstance(seed_last_search, date):
        raise EvidenceError("search.seed_last_search must be a date (YYYY-MM-DD)")
    queries = {str(source): str(query).strip() for source, query in data["queries"].items()}
    if not queries:
        raise EvidenceError("search.queries must name at least one source")
    return SearchStrategy(seed_last_search=seed_last_search, queries=queries)


def _parse_seed(data: dict[str, Any]) -> SeedMetaAnalysis:
    return SeedMetaAnalysis(
        citation=str(data["citation"]).strip(),
        doi=str(data["doi"]),
        pmid=str(data["pmid"]),
        data=str(data["data"]),
        last_search=_date(data["last_search"], "seed.last_search"),
        republish=cast(
            Republish,
            _one_of(data["republish"], REPUBLISH, "seed.republish"),
        ),
        data_signed_off=_sign_off(data.get("data_signed_off"), "seed.data_signed_off"),
    )


def _sign_off(data: object, field: str) -> SignOff | None:
    """`{by: <name>, date: YYYY-MM-DD}`, written by the person who did the step."""
    if data is None:
        return None
    if not isinstance(data, dict) or not {"by", "date"} <= data.keys():
        raise EvidenceError(f"{field} must be {{by: <name>, date: YYYY-MM-DD}}")
    return SignOff(by=str(data["by"]), on=_date(data["date"], f"{field}.date"))


def _date(value: object, field: str) -> date:
    if not isinstance(value, date):
        raise EvidenceError(f"{field} must be a date (YYYY-MM-DD)")
    return value


def _parse_study(
    data: dict[str, Any], definition: LivingMetaAnalysisDefinition, path: Path
) -> IncludedStudy:
    treatment_ids = {t.id for t in definition.treatments}
    kinds = {o.id: o.kind for o in definition.outcomes}
    outcomes: dict[str, OutcomeData] = {}
    for outcome_id, outcome_data in (data.get("outcomes") or {}).items():
        if outcome_id not in kinds:
            raise EvidenceError(f"{path}: unknown Outcome {outcome_id!r}")
        try:
            parsed = _parse_outcome_data(kinds[outcome_id], outcome_data)
        except EvidenceError as error:
            raise EvidenceError(f"{path}: Outcome {outcome_id!r}: {error}") from error
        for treatment in treatments_of(parsed):
            if treatment not in treatment_ids:
                raise EvidenceError(f"{path}: unknown Treatment {treatment!r}")
        outcomes[str(outcome_id)] = parsed
    provenance = data.get("extraction")
    age_group, ages = data.get("age_group"), data.get("ages")
    if ages is not None and age_group is None:
        raise EvidenceError(f"{path}: ages without an age_group")
    pmid = data.get("pmid")
    design = data.get("design")
    sources = {str(o): _parse_source(src) for o, src in (data.get("sources") or {}).items()}
    rob2 = {str(o): _parse_rob2(j) for o, j in (data.get("rob2") or {}).items()}
    for key, by_outcome in (("sources", sources), ("rob2", rob2)):
        unknown = set(by_outcome) - set(outcomes)
        if unknown:
            raise EvidenceError(f"{path}: {key} for Outcomes without data: {sorted(unknown)}")
    return IncludedStudy(
        id=str(data["id"]),
        label=str(data["label"]),
        outcomes=outcomes,
        pmid=_optional(pmid),
        registry_ids=_registry_ids(data.get("registry_ids", []), path),
        report=cast(
            StudyReport, _one_of(data.get("report", "journal_publication"), STUDY_REPORTS, "report")
        ),
        reported_without_data=_parse_without_data(data, outcomes, set(kinds), path),
        design=None
        if design is None
        else cast(StudyDesign, _one_of(design, STUDY_DESIGNS, "design")),
        sources=sources,
        rob2=rob2,
        rob1=None if data.get("rob1") is None else _parse_rob1(data["rob1"]),
        doi=_optional(data.get("doi")),
        extraction=None if provenance is None else _parse_provenance(provenance),
        age_group=_age_group(age_group, f"{path}: age_group"),
        ages=_optional(ages),
    )


def _age_group(value: object, where: str) -> AgeGroup | None:
    if value is None:
        return None
    return cast(AgeGroup, _one_of(value, AGE_GROUPS, where))


_ARM_FIELDS: dict[OutcomeKind, set[str]] = {
    "binary": {"treatment", "events", "total"},
    "continuous": {"treatment", "mean", "sd", "total"},
}


def _parse_outcome_data(kind: OutcomeKind, data: object) -> OutcomeData:
    """A list of arms, or a mapping of contrast-level data (ADR-0017)."""
    if isinstance(data, dict):
        return _parse_contrasts(data)
    if not isinstance(data, list):
        raise EvidenceError("expected a list of arms or contrast-level data")
    return _parse_arms(kind, data)


_CONTRAST_FIELDS = {"baseline", "contrasts"}
_BASELINE_FIELDS = {"treatment", "se", "total"}
_ARM_CONTRAST_FIELDS = {"treatment", "estimate", "se", "total"}


def _parse_contrasts(data: dict[str, Any]) -> ContrastData:
    _exact_fields(data, _CONTRAST_FIELDS, _CONTRAST_FIELDS, "contrast-level data")
    baseline = data["baseline"]
    _exact_fields(baseline, {"treatment"}, _BASELINE_FIELDS, "the baseline")
    contrasts = data["contrasts"]
    if not isinstance(contrasts, list):
        raise EvidenceError("contrasts must be a list")
    for contrast in contrasts:
        _exact_fields(contrast, {"treatment", "estimate", "se"}, _ARM_CONTRAST_FIELDS, "a contrast")
    return ContrastData(
        BaselineArm(
            treatment=str(baseline["treatment"]),
            standard_error=_optional_float(baseline.get("se")),
            total=_optional_int(baseline.get("total")),
        ),
        tuple(
            ArmContrast(
                treatment=str(c["treatment"]),
                estimate=float(c["estimate"]),
                standard_error=float(c["se"]),
                total=_optional_int(c.get("total")),
            )
            for c in contrasts
        ),
    )


def _exact_fields(data: object, required: set[str], allowed: set[str], what: str) -> None:
    if not isinstance(data, dict) or not required <= set(data) <= allowed:
        fields = sorted(data) if isinstance(data, dict) else data
        raise EvidenceError(
            f"{what} has exactly {sorted(required)}"
            + (f", and optionally {sorted(allowed - required)}" if allowed - required else "")
            + f", got {fields}"
        )


def _optional_float(value: object) -> float | None:
    return None if value is None else float(cast(float, value))


def _optional_int(value: object) -> int | None:
    return None if value is None else int(cast(int, value))


def _parse_arms(kind: OutcomeKind, arms: list[dict[str, Any]]) -> ArmData:
    for arm in arms:
        if set(arm) != _ARM_FIELDS[kind]:
            raise EvidenceError(
                f"a {kind} Outcome's arms have exactly {sorted(_ARM_FIELDS[kind])}, "
                f"got {sorted(arm)}"
            )
    if kind == "binary":
        return tuple(_arm_count(a) for a in arms)
    return tuple(_arm_mean(a) for a in arms)


def _arm_count(data: dict[str, Any]) -> ArmCount:
    arm = ArmCount(str(data["treatment"]), int(data["events"]), int(data["total"]))
    if not 0 <= arm.events <= arm.total:
        raise EvidenceError("events must be between 0 and total")
    return arm


def _arm_mean(data: dict[str, Any]) -> ArmMean:
    arm = ArmMean(
        str(data["treatment"]), float(data["mean"]), float(data["sd"]), int(data["total"])
    )
    if not arm.sd > 0:
        raise EvidenceError(f"arm {arm.treatment!r}: the SD must be above 0, got {arm.sd}")
    if arm.total < 2:
        raise EvidenceError(f"arm {arm.treatment!r}: total must be at least 2, got {arm.total}")
    return arm


def _registry_ids(value: object, path: Path) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise EvidenceError(f"{path}: registry_ids must be a list")
    return tuple(str(i) for i in value)


def _parse_without_data(
    data: dict[str, Any],
    with_data: dict[str, OutcomeData],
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


def _parse_source(data: dict[str, Any]) -> DataSource:
    return DataSource(
        file=str(data["file"]),
        rows=tuple(int(r) for r in data["rows"]),
        note=None if data.get("note") is None else str(data["note"]).strip(),
    )


def _serialise_source(source: DataSource) -> dict[str, Any]:
    return {"file": source.file, "rows": list(source.rows)} | (
        {"note": source.note} if source.note else {}
    )


def _parse_rob2(data: dict[str, Any]) -> RoB2Judgement:
    def level(value: object, field: str) -> RoB2Level:
        return cast(RoB2Level, _one_of(value, ROB2_LEVELS, field))

    domains = {
        _one_of(d, ROB2_DOMAINS, "rob2 domain"): level(v, f"rob2.{d}")
        for d, v in (data.get("domains") or {}).items()
    }
    overall_support = data.get("overall_support")
    return RoB2Judgement(
        overall=level(data["overall"], "rob2.overall"),
        domains=domains,
        overall_derived=data.get("overall_derived") is True,
        support=_domain_support(data, domains, "rob2"),
        overall_support=None
        if overall_support is None
        else _support(overall_support, "rob2.overall_support"),
    )


def _parse_rob1(data: dict[str, Any]) -> RoB1Judgement:
    domains = {
        _one_of(d, ROB1_DOMAINS, "rob1 domain"): cast(
            RoB1Level, _one_of(v, ROB1_LEVELS, f"rob1.{d}")
        )
        for d, v in (data.get("domains") or {}).items()
    }
    source = data.get("source")
    return RoB1Judgement(
        domains=domains,
        support=_domain_support(data, domains, "rob1"),
        source=None if source is None else _parse_source(source),
    )


def _domain_support(data: dict[str, Any], domains: dict[str, Any], key: str) -> dict[str, str]:
    """A judgement's reasons per domain; every one must be for a judged domain."""
    support = {
        str(d): _support(text, f"{key}.support.{d}")
        for d, text in (data.get("support") or {}).items()
    }
    if unjudged := sorted(set(support) - set(domains)):
        raise EvidenceError(f"{key} support for domains without a judgement: {unjudged}")
    return support


def _support(text: object, field: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise EvidenceError(f"{field} must be a sentence for the reader")
    return text.strip()


def _parse_provenance(data: dict[str, Any]) -> ExtractionProvenance:
    extracted_on = data["extracted_on"]
    if not isinstance(extracted_on, date):
        raise EvidenceError("extraction.extracted_on must be a date (YYYY-MM-DD)")
    return ExtractionProvenance(
        record=str(data["record"]),
        source_kind=cast(SourceKind, _one_of(data["source_kind"], SOURCE_KINDS, "source_kind")),
        source_ref=str(data["source_ref"]),
        extracted_on=extracted_on,
        pipeline_version=str(data["pipeline_version"]),
        model=str(data["model"]),
        notes={str(o): str(note) for o, note in (data.get("notes") or {}).items()},
    )


def read_study(path: Path, definition: LivingMetaAnalysisDefinition) -> IncludedStudy:
    """One study file in the evidence store's format, checked against `definition`, read
    from anywhere: the Benchmark keeps reference studies outside the store (#98)."""
    return parse_study(_read_yaml(path), definition, path)


def read_study_data(path: Path) -> dict[str, Any]:
    """A study file's content as written, not yet checked (`parse_study` checks it)."""
    try:
        return _read_yaml(path)
    except (OSError, yaml.YAMLError) as error:
        raise EvidenceError(f"{path}: not readable ({error})") from error


def write_study_data(path: Path, data: Mapping[str, Any]) -> None:
    """A study file's content, written as the store writes study files. Check it with
    `parse_study` first."""
    _write_yaml(path, dict(data))


def parse_study(
    data: Mapping[str, Any], definition: LivingMetaAnalysisDefinition, path: Path
) -> IncludedStudy:
    """A study file's content, already read, checked against `definition` as `read_study`
    checks it; `path` names it in errors. For a study put together in memory, such as a
    settled Reference Extraction study (#98), before it is written."""
    with _malformed_as_evidence_error(path):
        return _parse_study(dict(data), definition, path)


def write_study(root: Path, living_meta_analysis_id: str, study: IncludedStudy) -> Path:
    """Write one study file, replacing any file of the same study. The result is read back
    and checked against the definition, so a malformed study is never left behind."""
    folder = root / living_meta_analysis_id
    definition = _parse_definition(_read_yaml(folder / DEFINITION_FILE))
    path = folder / STUDIES_DIR / f"{study.id}.yaml"
    data = _serialise_study(study)
    if _parse_study(yaml.safe_load(yaml.safe_dump(data)), definition, path) != study:
        raise EvidenceError(f"{path}: study does not survive a round trip")
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_yaml(path, data)
    return path


def _serialise_study(study: IncludedStudy) -> dict[str, Any]:
    data: dict[str, Any] = {"id": study.id, "label": study.label}
    for key, value in (("pmid", study.pmid), ("doi", study.doi)):
        if value is not None:
            data[key] = value
    if study.registry_ids:
        data["registry_ids"] = list(study.registry_ids)
    if study.report != "journal_publication":
        data["report"] = study.report
    if study.design is not None:
        data["design"] = study.design
    for key, value in (("age_group", study.age_group), ("ages", study.ages)):
        if value is not None:
            data[key] = value
    data["outcomes"] = {
        outcome_id: _serialise_outcome_data(outcome_data)
        for outcome_id, outcome_data in study.outcomes.items()
    }
    for key, reason in NO_DATA_KEYS.items():
        if without := {
            o: r.detail for o, r in study.reported_without_data.items() if r.reason == reason
        }:
            data[key] = without
    if study.sources:
        data["sources"] = {o: _serialise_source(s) for o, s in study.sources.items()}
    if study.rob2:
        data["rob2"] = {
            o: {"overall": j.overall}
            | ({"overall_derived": True} if j.overall_derived else {})
            | {"domains": dict(j.domains)}
            | ({"support": dict(j.support)} if j.support else {})
            | ({"overall_support": j.overall_support} if j.overall_support else {})
            for o, j in study.rob2.items()
        }
    if study.rob1 is not None:
        rob1 = study.rob1
        data["rob1"] = (
            {"domains": dict(rob1.domains)}
            | ({"support": dict(rob1.support)} if rob1.support else {})
            | ({"source": _serialise_source(rob1.source)} if rob1.source else {})
        )
    if (provenance := study.extraction) is not None:
        data["extraction"] = {
            "record": provenance.record,
            "source_kind": provenance.source_kind,
            "source_ref": provenance.source_ref,
            "extracted_on": provenance.extracted_on,
            "pipeline_version": provenance.pipeline_version,
            "model": provenance.model,
        } | ({"notes": dict(provenance.notes)} if provenance.notes else {})
    return data


def _parse_note(data: dict[str, Any]) -> UpdateNote:
    note_date = data["date"]
    if not isinstance(note_date, date):
        raise EvidenceError("an Update Note's date must be a date (YYYY-MM-DD)")
    return UpdateNote(
        version=str(data["version"]),
        date=note_date,
        facts=tuple(str(fact) for fact in data["facts"]),
        prose=str(data["prose"]),
        prose_by=str(data["prose_by"]),
        pipeline_version=str(data["pipeline_version"]),
        pending_human_check=_flag(data.get("pending_human_check", False)),
    )


def _serialise_note(note: UpdateNote) -> dict[str, Any]:
    return {
        "version": note.version,
        "date": note.date,
        "facts": list(note.facts),
        "prose": note.prose,
        "prose_by": note.prose_by,
        "pipeline_version": note.pipeline_version,
        # Written only when set, so notes from before the check read as they always did.
        **({"pending_human_check": True} if note.pending_human_check else {}),
    }


def _flag(value: object) -> bool:
    if not isinstance(value, bool):
        raise EvidenceError(f"expected true or false, got {value!r}")
    return value


def _optional(value: object) -> str | None:
    return None if value is None else str(value)


def _one_of(value: object, allowed: tuple[str, ...], field: str) -> str:
    if value not in allowed:
        raise EvidenceError(f"{field} must be one of {allowed}, got {value!r}")
    return str(value)


def _serialise_outcome_data(data: OutcomeData) -> list[dict[str, Any]] | dict[str, Any]:
    if not isinstance(data, ContrastData):
        return [_serialise_arm(arm) for arm in data]
    baseline = data.baseline
    return {
        "baseline": {"treatment": baseline.treatment}
        | _when("se", baseline.standard_error)
        | _when("total", baseline.total),
        "contrasts": [
            {"treatment": c.treatment, "estimate": c.estimate, "se": c.standard_error}
            | _when("total", c.total)
            for c in data.contrasts
        ],
    }


def _when(key: str, value: object) -> dict[str, Any]:
    return {} if value is None else {key: value}


def _serialise_arm(arm: ArmCount | ArmMean) -> dict[str, Any]:
    match arm:
        case ArmCount():
            return {"treatment": arm.treatment, "events": arm.events, "total": arm.total}
        case ArmMean():
            return {"treatment": arm.treatment, "mean": arm.mean, "sd": arm.sd, "total": arm.total}
