"""Registry Results in the evidence (#13, ADR-0007): included and labelled on the site, then
replaced by their journal publication, so a trial's patients are never counted twice, and
the source text a replaced Registry Result was extracted from goes with it (#14)."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from meta_project.evidence import (
    ArmCount,
    ContrastData,
    EvidenceError,
    EvidenceStore,
    EvidenceUpdate,
    ExtractionProvenance,
    IncludedStudy,
    UpdateNote,
)
from meta_project.pipeline import analyse
from meta_project.reporting import build_snapshot

LMA = "test-lma"

DEFINITION = f"""\
id: {LMA}
title: Test Living Meta-analysis
condition: Test condition
framework: frequentist
model:
  effects: common
reference_treatment: placebo
treatments:
  - {{id: placebo, name: Placebo}}
  - {{id: alfadrug, name: Alfadrug}}
outcomes:
  - {{id: responder, name: Treatment response, kind: binary, effect_measure: OR, better: higher}}
"""

SEED_STUDY = """\
id: SEED-1
label: Seed trial 1
registry_ids: [NCT00000001]
outcomes:
  responder:
    - {treatment: placebo, events: 10, total: 100}
    - {treatment: alfadrug, events: 30, total: 100}
"""

REGISTRY_RESULT = """\
id: NCT00000002
label: NCT00000002 (ClinicalTrials.gov results)
report: registry_result
registry_ids: [NCT00000002]
outcomes:
  responder:
    - {treatment: placebo, events: 12, total: 110}
    - {treatment: alfadrug, events: 40, total: 112}
"""

PUBLICATION = IncludedStudy(
    id="SMITH-2027",
    label="Smith 2027",
    registry_ids=("NCT00000002",),
    outcomes={
        "responder": (
            ArmCount(treatment="placebo", events=12, total=110),
            ArmCount(treatment="alfadrug", events=41, total=112),
        )
    },
)


def _store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION, encoding="utf-8")
    (folder / "studies" / "seed-1.yaml").write_text(SEED_STUDY, encoding="utf-8")
    (folder / "studies" / "nct00000002.yaml").write_text(REGISTRY_RESULT, encoding="utf-8")
    return EvidenceStore(tmp_path)


def _participants(studies: tuple[IncludedStudy, ...]) -> int:
    data = [study.outcomes["responder"] for study in studies]
    return sum(arm.total for arms in data if not isinstance(arms, ContrastData) for arm in arms)


def test_a_registry_result_is_labelled_and_then_replaced_by_its_journal_publication(
    tmp_path: Path,
) -> None:
    state = _store(tmp_path).load(LMA)

    [before] = build_snapshot((analyse(state),))["livingMetaAnalyses"]
    assert [(s["id"], s["report"]) for s in before["studies"]] == [
        ("NCT00000002", "registry_result"),
        ("SEED-1", "journal_publication"),
    ]
    assert before["outcomes"][0]["studyCount"] == 2

    updated = state.with_studies([PUBLICATION])

    assert [s.id for s in updated.studies] == ["SEED-1", "SMITH-2027"]
    assert _participants(updated.studies) == _participants(state.studies) == 422
    [after] = build_snapshot((analyse(updated),))["livingMetaAnalyses"]
    assert [(s["id"], s["report"]) for s in after["studies"]] == [
        ("SEED-1", "journal_publication"),
        ("SMITH-2027", "journal_publication"),
    ]
    assert after["outcomes"][0]["studyCount"] == 2


def test_a_trial_already_included_is_never_counted_again(tmp_path: Path) -> None:
    state = _store(tmp_path).load(LMA).with_studies([PUBLICATION])
    late_registry_result = IncludedStudy(
        id="NCT00000002",
        label="NCT00000002 (ClinicalTrials.gov results)",
        report="registry_result",
        registry_ids=("NCT00000002",),
        outcomes=PUBLICATION.outcomes,
    )
    secondary_analysis = IncludedStudy(
        id="SMITH-2028",
        label="Smith 2028 (longer follow-up)",
        registry_ids=("NCT00000001",),
        outcomes=PUBLICATION.outcomes,
    )

    with pytest.raises(EvidenceError, match="NCT00000002"):
        state.with_studies([late_registry_result])
    with pytest.raises(EvidenceError, match="NCT00000001"):
        state.with_studies([secondary_analysis])
    with pytest.raises(EvidenceError, match="SEED-1"):
        state.with_studies([IncludedStudy("SEED-1", "Seed trial 1 again", PUBLICATION.outcomes)])


def test_a_registry_result_left_beside_its_journal_publication_is_never_counted(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    publication = REGISTRY_RESULT.replace("id: NCT00000002", "id: SMITH-2027").replace(
        "report: registry_result", "report: journal_publication"
    )
    (tmp_path / LMA / "studies" / "smith-2027.yaml").write_text(publication, encoding="utf-8")

    state = store.load(LMA)

    assert sorted(s.id for s in state.studies) == ["SEED-1", "SMITH-2027"]
    assert _participants(state.studies) == 422


def _update(*studies: IncludedStudy, source_texts: dict[str, str]) -> EvidenceUpdate:
    note = UpdateNote("2027-01-05", date(2027, 1, 5), ("Adds Smith 2027.",), "", "code", "x")
    return EvidenceUpdate(studies=studies, note=note, snapshot={}, source_texts=source_texts)


EXTRACTED = replace(
    PUBLICATION,
    extraction=ExtractionProvenance(
        record="pubmed:2",
        source_kind="pmc_xml",
        source_ref="PMC2",
        extracted_on=date(2027, 1, 5),
        pipeline_version="extraction-2 (claude-opus-5-5)",
        model="claude-opus-5-5",
    ),
)


def test_the_text_an_extraction_read_is_kept_and_goes_when_its_study_is_replaced(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    texts = tmp_path / LMA / "source-texts"
    texts.mkdir()
    (texts / "NCT00000002.md").write_text("Posted results of NCT00000002", encoding="utf-8")

    store.record_update(
        LMA, _update(EXTRACTED, source_texts={"SMITH-2027": "# Smith 2027\n\nFull text"})
    )

    assert store.read_source_text(LMA, "SMITH-2027") == "# Smith 2027\n\nFull text"
    assert sorted(p.name for p in texts.iterdir()) == ["SMITH-2027.md"]


def test_an_extracted_study_is_never_written_without_the_text_it_was_extracted_from(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)

    with pytest.raises(EvidenceError, match="SMITH-2027"):
        store.record_update(LMA, _update(EXTRACTED, source_texts={}))
    with pytest.raises(EvidenceError, match="SEED-1"):
        store.record_update(
            LMA, _update(EXTRACTED, source_texts={"SMITH-2027": "text", "SEED-1": "text"})
        )
    assert not (tmp_path / LMA / "studies" / "SMITH-2027.yaml").exists()


def test_a_registry_result_replaced_in_the_same_update_leaves_no_text_behind(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    late = replace(
        EXTRACTED,
        id="NCT00000003",
        label="NCT00000003 (ClinicalTrials.gov results)",
        report="registry_result",
        registry_ids=("NCT00000003",),
    )
    its_publication = replace(EXTRACTED, id="JONES-2027", registry_ids=("NCT00000003",))

    store.record_update(
        LMA,
        _update(
            late,
            its_publication,
            source_texts={"NCT00000003": "Posted results", "JONES-2027": "Full text"},
        ),
    )

    texts = tmp_path / LMA / "source-texts"
    assert sorted(p.name for p in texts.iterdir()) == ["JONES-2027.md"]
