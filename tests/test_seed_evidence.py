"""The evidence store keeps what Seed loading needs: where each number came from, the
study's design, the Seed's RoB 2 judgements and the Seed itself (#9)."""

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from meta_project.evidence import (
    ROB1_DOMAINS,
    ArmCount,
    DataSource,
    EvidenceError,
    EvidenceStore,
    IncludedStudy,
    RoB1Judgement,
    RoB1Level,
    RoB2Judgement,
    SignOff,
)
from meta_project.pipeline import build_site_data

REPO = Path(__file__).resolve().parent.parent

DEFINITION = """\
id: topical-demo
title: Topical demo
condition: Atopic eczema
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - {id: placebo, name: placebo/vehicle}
  - {id: tcs-moderate, name: TCS moderate}
outcomes:
  - {id: iga, name: IGA success, kind: binary, effect_measure: OR, better: higher}
seed:
  citation: Lax SJ et al. Cochrane Database Syst Rev 2024;CD015064.
  doi: 10.1002/14651858.CD015064.pub2
  pmid: "39105474"
  data: https://doi.org/10.17605/OSF.IO/6UJGA
  last_search: 2023-06-29
  republish: derived-estimates-only
"""


@pytest.fixture
def store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / "topical-demo"
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION)
    return EvidenceStore(tmp_path)


def test_a_seed_study_round_trips_with_its_design_sources_and_risk_of_bias(
    store: EvidenceStore,
) -> None:
    study = IncludedStudy(
        id="asada-1987",
        label="Asada 1987",
        outcomes={"iga": (ArmCount("tcs-moderate", 27, 61), ArmCount("placebo", 23, 61))},
        design="within-participant",
        sources={
            "iga": DataSource(
                file="seed-sources/x/20230724_IGA_bin.xlsx",
                rows=(313,),
                note="41/92 and 35/92 sides, divided by 1 + ICC (0.5)",
            )
        },
        rob2={
            "iga": RoB2Judgement(
                overall="high",
                domains={"randomisation": "some-concerns", "missing_outcome_data": "low"},
            )
        },
    )

    store.write_study("topical-demo", study)

    assert store.load("topical-demo").studies == (study,)


def test_a_seeds_study_level_rob_1_judgement_round_trips(store: EvidenceStore) -> None:
    study = IncludedStudy(
        id="hanifin-1993",
        label="Hanifin USA 1993",
        outcomes={"iga": (ArmCount("tcs-moderate", 10, 40), ArmCount("placebo", 4, 38))},
        rob1=RoB1Judgement(
            domains={"random_sequence_generation": "low", "incomplete_outcome_data": "high"},
            support={"incomplete_outcome_data": "No intention to treat."},
        ),
    )

    store.write_study("topical-demo", study)

    assert store.load("topical-demo").studies == (study,)


def test_a_rob_1_domain_the_tool_does_not_have_is_rejected(
    store: EvidenceStore, tmp_path: Path
) -> None:
    (tmp_path / "topical-demo" / "studies" / "x.yaml").write_text(
        "id: x\nlabel: X\noutcomes: {}\nrob1:\n  domains: {randomisation: low}\n"
    )

    with pytest.raises(EvidenceError, match="randomisation"):
        store.load("topical-demo")


def test_the_definition_names_its_seed_and_whether_the_seed_data_was_signed_off(
    store: EvidenceStore,
    tmp_path: Path,
) -> None:
    seed = store.load("topical-demo").definition.seed

    assert seed is not None
    assert seed.republish == "derived-estimates-only"
    assert seed.last_search == date(2023, 6, 29)
    assert seed.data_signed_off is None

    signed = DEFINITION + "  data_signed_off: {by: Dhruvik, date: 2026-12-04}\n"
    (tmp_path / "topical-demo" / "living-meta-analysis.yaml").write_text(signed)
    seed = store.load("topical-demo").definition.seed
    assert seed is not None
    assert seed.data_signed_off == SignOff(by="Dhruvik", on=date(2026, 12, 4))


def test_a_source_for_an_outcome_the_study_has_no_data_for_is_rejected(
    store: EvidenceStore,
    tmp_path: Path,
) -> None:
    (tmp_path / "topical-demo" / "studies" / "x.yaml").write_text(
        "id: x\nlabel: X\noutcomes: {}\nsources:\n  iga: {file: a.xlsx, rows: [2]}\n"
    )

    with pytest.raises(EvidenceError, match="iga"):
        store.load("topical-demo")


def test_a_seeded_living_meta_analysis_is_not_published_before_its_seed_data_is_signed_off(
    store: EvidenceStore, tmp_path: Path
) -> None:
    shutil.copytree(REPO / "evidence" / "skeleton-demo", tmp_path / "skeleton-demo")
    out = tmp_path / "site"

    build_site_data(tmp_path, out)

    published = json.loads((out / "snapshot.json").read_text())["livingMetaAnalyses"]
    assert [a["id"] for a in published] == ["skeleton-demo"]


@pytest.mark.parametrize(
    ("levels", "overall"),
    [
        (["low"] * 7, "low"),
        (["low"] * 6 + ["unclear"], "unclear"),
        (["unclear"] * 6 + ["high"], "high"),
        # A domain the Seed did not judge cannot be called low.
        (["low"] * 6, "unclear"),
    ],
)
def test_a_rob_1_overall_follows_the_cochrane_rule(
    levels: list[RoB1Level], overall: RoB1Level
) -> None:
    judgement = RoB1Judgement(dict(zip(ROB1_DOMAINS, levels, strict=False)))

    assert judgement.overall == overall
