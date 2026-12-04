"""Loading the topical Seed (Cochrane Lax 2024) from its own workbooks (#9).

The checks are against what the Seed itself published: its analysis files for the few
analyses it posted (`pairs_*.xlsx`) and the trial counts in its Summary of findings.
"""

import shutil
from functools import cache
from pathlib import Path

import pytest

from meta_project.evidence import ArmCount, EvidenceError, EvidenceStore, IncludedStudy
from meta_project.pipeline import load_seed_into
from meta_project.seed import SeedLoad, load_seed

REPO = Path(__file__).resolve().parent.parent
TOPICAL = "topical-ad"


@cache
def seed() -> SeedLoad:
    definition = EvidenceStore(REPO / "evidence").load(TOPICAL).definition
    return load_seed(definition, REPO / "seed-sources")


def study(label: str) -> IncludedStudy:
    return next(s for s in seed().studies if s.label == label)


def arms(label: str, outcome: str) -> dict[str, tuple[int, int]]:
    return {a.treatment: (a.events, a.total) for a in study(label).outcomes[outcome]}


def test_within_participant_studies_carry_the_seeds_variance_adjusted_counts() -> None:
    # Workbook: 41/92 and 35/92 sides. The Seed's pairs_primary_clin_rep_bin.xlsx: 27/61, 23/61.
    assert arms("Asada 1987", "clinician-signs-binary") == {
        "suprofen-1pct": (27, 61),
        "ufenamate-5pct": (23, 61),
    }
    assert study("Asada 1987").design == "within-participant"


def test_each_loaded_outcome_records_its_workbook_rows_and_how_numbers_were_derived() -> None:
    source = study("Sears 1997").sources["application-site-reactions"]

    assert source.file.endswith("20230724_Local AE.xlsx")
    assert source.file.startswith("seed-sources/cochrane-lax-2024/")
    assert 77 in source.rows
    # "2 (%)" of 121 and "4 (%)" of 73: the Seed's pairs file has 2/121 and 3/73.
    assert arms("Sears 1997", "application-site-reactions") == {
        "tcs-moderate": (2, 121),
        "placebo": (3, 73),
    }
    assert source.note is not None and "4% of 73" in source.note


def test_multi_arm_and_subgroup_rows_become_one_set_of_arms_per_study() -> None:
    # Raoof 2020: two ruxolitinib 1.5% arms (once and twice daily) combined; week 8 used.
    assert arms("Raoof 2020", "iga-success")["ruxolitinib-1-5pct"] == (16 + 24, 52 + 50)
    # Paller 2019 reports only by dosing schedule: the subgroups are summed.
    assert arms("Paller 2019", "iga-success") == {
        "tapinarof-1pct": (21 + 19, 36 + 37),
        "placebo": (10 + 11, 28 + 25),
    }
    # NCT03745651: "51.3 (%)" of 228; ruxolitinib 0.75% is not a node of the NMA.
    assert set(arms("NCT03745651 2018", "iga-success")) == {"ruxolitinib-1-5pct", "placebo"}
    assert arms("NCT03745651 2018", "iga-success")["ruxolitinib-1-5pct"] == (117, 228)


def test_data_the_seed_could_not_analyse_is_set_aside_with_a_reason() -> None:
    [barba] = [
        s for s in seed().set_aside if s.study == "Barba 2003" and s.outcome == "iga-success"
    ]
    assert "percentage without a denominator" in barba.reason


@pytest.mark.parametrize(
    ("outcome", "trials"),
    [
        # The Seed's Summary of findings ("all evidence") for each binary short-term NMA.
        ("pigmentation-changes", 8),
        ("withdrawals-adverse-events", 11),
    ],
)
def test_networks_have_as_many_trials_as_the_seeds_analysis(outcome: str, trials: int) -> None:
    reporting = [s for s in seed().studies if outcome in s.outcomes]
    assert len(reporting) == trials


def test_seed_risk_of_bias_is_carried_over() -> None:
    judgement = study("Kapp 2002").rob2.get("iga-success")
    assert judgement is None or judgement.overall in ("low", "some-concerns", "high")
    assert any(s.rob2 for s in seed().studies)


def test_every_loaded_arm_is_a_treatment_of_the_definition() -> None:
    definition = EvidenceStore(REPO / "evidence").load(TOPICAL).definition
    treatments = {t.id for t in definition.treatments}
    for s in seed().studies:
        for outcome_arms in s.outcomes.values():
            assert all(isinstance(a, ArmCount) and a.treatment in treatments for a in outcome_arms)


def test_seed_load_writes_every_study_and_refuses_to_leave_stale_files(tmp_path: Path) -> None:
    shutil.copytree(REPO / "evidence" / TOPICAL, tmp_path / TOPICAL, ignore=_studies)
    store = EvidenceStore(tmp_path)
    stale = tmp_path / TOPICAL / "studies" / "not-in-the-seed.yaml"

    loaded = load_seed_into(store, TOPICAL, REPO / "seed-sources")

    assert sorted(store.load(TOPICAL).studies, key=_id) == sorted(loaded.studies, key=_id)
    stale.write_text(
        (tmp_path / TOPICAL / "studies" / "asada-1987.yaml")
        .read_text()
        .replace("asada-1987", "not-in-the-seed")
    )
    with pytest.raises(EvidenceError, match="not-in-the-seed"):
        load_seed_into(store, TOPICAL, REPO / "seed-sources")


def _studies(folder: str, names: list[str]) -> list[str]:
    return ["studies"] if Path(folder).name == TOPICAL else []


def _id(study: IncludedStudy) -> str:
    return study.id
