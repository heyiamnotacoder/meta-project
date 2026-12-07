"""A back-test set: the Seed's own verdict on the studies of one past window (ADR-0008)."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast

from meta_project.benchmark._identifiers import identifier_keys
from meta_project.benchmark._reference_standard import ReferenceDecision, ReferenceStudy

SeedDecision = ReferenceDecision


class BenchmarkError(ValueError):
    """A Benchmark input is malformed, or a back-test cannot run as asked."""


@dataclass(frozen=True)
class SeedStudy:
    """One study the Seed judged, with every identifier its reports are known by."""

    label: str
    seed_decision: SeedDecision
    seed_reason: str | None
    """The Seed's reason for an exclusion; None for an included study."""
    pmids: tuple[str, ...] = ()
    dois: tuple[str, ...] = ()
    registry_ids: tuple[str, ...] = ()
    evidence_study: str | None = None
    """The id of the Seed's own data for this included study in the Living Meta-analysis's
    evidence store, which the pipeline's extraction is scored against. None when the Seed's
    data for it was not loaded, so only its screening is scored."""


@dataclass(frozen=True)
class BackTestSet:
    living_meta_analysis_id: str
    seed: str
    """The Seed Meta-analysis whose verdicts are the reference standard, as cited."""
    as_of: date
    """The pipeline runs blind from this date..."""
    through: date
    """...to this one, the Seed's last search."""
    studies: tuple[SeedStudy, ...]
    """The Seed's studies whose reports entered PubMed between `as_of` and `through`."""
    queries: Mapping[str, str] | None = None
    """Search queries (source name -> query) for a Living Meta-analysis that has no Search
    Strategy yet; one that has is always back-tested with its own."""

    @property
    def reference_studies(self) -> tuple[ReferenceStudy, ...]:
        """The Seed's studies as the reference standard a back-test is scored against."""
        return tuple(
            ReferenceStudy(s.label, s.seed_decision, s.seed_reason, study_identifiers(s))
            for s in self.studies
        )


def load_back_test_set(path: Path) -> BackTestSet:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        back_test = BackTestSet(
            living_meta_analysis_id=str(data["livingMetaAnalysis"]),
            seed=str(data["seed"]),
            as_of=date.fromisoformat(data["asOf"]),
            through=date.fromisoformat(data["through"]),
            studies=tuple(_study(s) for s in data["studies"]),
            queries=(
                None
                if data.get("queries") is None
                else {str(k): str(v) for k, v in data["queries"].items()}
            ),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        if isinstance(error, BenchmarkError):
            raise BenchmarkError(f"{path}: {error}") from error
        raise BenchmarkError(f"{path}: malformed back-test set ({error!r})") from error
    if back_test.as_of >= back_test.through:
        raise BenchmarkError(f"{path}: asOf must be before through")
    _check_studies_are_distinct(back_test, path)
    return back_test


def _study(data: dict[str, Any]) -> SeedStudy:
    label = str(data["label"])
    decision = data["seedDecision"]
    if decision not in ("include", "exclude"):
        raise BenchmarkError(f"{label}: seedDecision must be include or exclude")
    reason = data.get("seedReason")
    if decision == "exclude" and not reason:
        raise BenchmarkError(f"{label}: an excluded study needs the Seed's reason (seedReason)")
    if decision == "include" and reason is not None:
        raise BenchmarkError(f"{label}: the Seed gives no reason (seedReason) for an inclusion")
    study = SeedStudy(
        label=label,
        seed_decision=cast(SeedDecision, decision),
        seed_reason=None if reason is None else str(reason),
        pmids=tuple(str(i) for i in data.get("pmids", ())),
        dois=tuple(str(i) for i in data.get("dois", ())),
        registry_ids=tuple(str(i) for i in data.get("registryIds", ())),
        evidence_study=None if data.get("evidenceStudy") is None else str(data["evidenceStudy"]),
    )
    if decision == "exclude" and study.evidence_study is not None:
        raise BenchmarkError(f"{label}: only an included study has the Seed's data (evidenceStudy)")
    if not (study.pmids or study.dois or study.registry_ids):
        raise BenchmarkError(f"{label}: a study needs at least one identifier")
    return study


def study_identifiers(study: SeedStudy) -> frozenset[str]:
    """The study's identifiers, normalised so a search hit's can be compared with them."""
    return frozenset(identifier_keys(study.pmids, study.dois, study.registry_ids))


def _check_studies_are_distinct(back_test: BackTestSet, path: Path) -> None:
    """Labels name studies in the report, and a registration names one trial. A report's
    PMID or DOI may be shared: one paper can publish several trials, and it is then a
    record of each (ADR-0008)."""
    labels = [s.label for s in back_test.studies]
    if duplicates := sorted({label for label in labels if labels.count(label) > 1}):
        raise BenchmarkError(f"{path}: study labels must be unique: {', '.join(duplicates)}")
    owner: dict[str, str] = {}
    for study in back_test.studies:
        for registration in identifier_keys((), (), study.registry_ids):
            if registration in owner:
                raise BenchmarkError(
                    f"{path}: {registration} belongs to both {owner[registration]!r} "
                    f"and {study.label!r}"
                )
            owner[registration] = study.label
