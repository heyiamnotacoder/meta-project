"""Loading the topical Seed (Cochrane Lax 2024) from its own workbooks (#9).

The checks are against what the Seed itself published: its analysis files for the few
analyses it posted (`pairs_*.xlsx`) and the trial counts in its Summary of findings.
"""

import shutil
from functools import cache
from pathlib import Path

import pytest

from meta_project.evidence import (
    ArmCount,
    ArmMean,
    ContrastData,
    EvidenceError,
    EvidenceStore,
    IncludedStudy,
)
from meta_project.pipeline import load_seed_into
from meta_project.seed import SeedLoad, load_seed

REPO = Path(__file__).resolve().parent.parent
TOPICAL = "topical-ad"

pytestmark = pytest.mark.seed_workbooks


@cache
def seed() -> SeedLoad:
    definition = EvidenceStore(REPO / "evidence").load(TOPICAL).definition
    return load_seed(definition, REPO / "seed-sources")


def study(label: str) -> IncludedStudy:
    return next(s for s in seed().studies if s.label == label)


def arms(label: str, outcome: str) -> dict[str, tuple[int, int]]:
    data = study(label).outcomes[outcome]
    assert not isinstance(data, ContrastData)
    assert all(isinstance(a, ArmCount) for a in data)
    return {a.treatment: (a.events, a.total) for a in data if isinstance(a, ArmCount)}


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


def test_data_that_cannot_be_read_is_recorded_as_reported_without_data() -> None:
    [barba] = [
        s for s in seed().set_aside if s.study_label == "Barba 2003" and s.outcome == "iga-success"
    ]
    assert "percentage without a denominator" in barba.reason
    without = study("Barba 2003").reported_without_data["iga-success"]
    assert without.reason == "data-not-extractable"
    assert "percentage without a denominator" in without.detail


def test_rows_and_arms_are_chosen_as_the_seeds_own_files_show() -> None:
    # The Seed's site-reaction analysis file: NCT01037881 is pimecrolimus 1/25 vs placebo 0/25,
    # from its second block, and its "LEO29102 0.10%" arm never met the node "LEO29102 0.1%".
    assert arms("NCT01037881 2009", "application-site-reactions") == {
        "placebo": (0, 25),
        "pimecrolimus-1pct": (1, 25),
    }
    # Griffiths 2002: cipamfylline in two comparisons on different participants is summed
    # (15/51 and 17/48, divided by 1.5 as a split-body trial).
    assert arms("Griffiths 2002", "patient-symptoms-binary")["cipamfylline-0-15pct"] == (21, 66)


def test_every_study_has_its_design() -> None:
    # "Barba-Rubio 1976 BC" in the Characteristics workbook.
    assert all(s.design is not None for s in seed().studies)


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


def test_seed_risk_of_bias_is_carried_over_and_a_derived_overall_says_so() -> None:
    # Kapp 2002, IGA: the Seed's own overall judgement and domains.
    kapp = study("Kapp 2002").rob2["iga-success"]
    assert (kapp.overall, kapp.overall_derived) == ("high", False)
    assert kapp.domains["missing_outcome_data"] == "high"
    # Barba-Rubio 1976: domains only, so the overall is worked out from them.
    assert study("Barba-Rubio 1976").rob2["iga-success"].overall_derived


def test_every_loaded_arm_is_a_treatment_of_the_definition() -> None:
    definition = EvidenceStore(REPO / "evidence").load(TOPICAL).definition
    treatments = {t.id for t in definition.treatments}
    for s in seed().studies:
        for outcome_arms in s.outcomes.values():
            assert not isinstance(outcome_arms, ContrastData)
            assert all(a.treatment in treatments for a in outcome_arms)


def _sign_off(evidence: Path, signed_off: str | None) -> None:
    """The copied definition signed off as `signed_off`, or not signed off, whatever the
    real one says."""
    definition = evidence / TOPICAL / "living-meta-analysis.yaml"
    lines = [
        line
        for line in definition.read_text().splitlines(keepends=True)
        if not line.startswith("  data_signed_off:")
    ]
    if signed_off is not None:
        at = lines.index("  republish: derived-estimates-only\n") + 1
        lines.insert(at, f"  data_signed_off: {signed_off}\n")
    definition.write_text("".join(lines))


def test_seed_load_writes_every_study_and_refuses_to_leave_stale_files(tmp_path: Path) -> None:
    shutil.copytree(REPO / "evidence" / TOPICAL, tmp_path / TOPICAL, ignore=_studies)
    _sign_off(tmp_path, None)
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


def test_seed_load_never_changes_data_that_was_signed_off(tmp_path: Path) -> None:
    shutil.copytree(REPO / "evidence" / TOPICAL, tmp_path / TOPICAL)
    _sign_off(tmp_path, "{by: M, date: 2026-12-04}")
    asada = tmp_path / TOPICAL / "studies" / "asada-1987.yaml"
    asada.write_text(asada.read_text().replace("events: 27", "events: 26"))

    with pytest.raises(EvidenceError, match="signed off"):
        load_seed_into(EvidenceStore(tmp_path), TOPICAL, REPO / "seed-sources")
    assert "events: 26" in asada.read_text()


def _studies(folder: str, names: list[str]) -> list[str]:
    return ["studies"] if Path(folder).name == TOPICAL else []


def _id(study: IncludedStudy) -> str:
    return study.id


def test_continuous_outcomes_load_end_of_treatment_scores_as_the_seed_counted_them() -> None:
    """Saeki 2019 reports POEM change from baseline (SE) with baseline means and SDs: its
    arms become end-of-treatment scores. The Seed's Summary of findings counts it among
    difamilast's trials against placebo, with the participants analysed (46 + 47 + 53)."""
    data = study("Saeki 2019").outcomes["patient-symptoms-continuous"]
    assert not isinstance(data, ContrastData)
    assert all(isinstance(a, ArmMean) for a in data)
    by_treatment = {a.treatment: a for a in data if isinstance(a, ArmMean)}
    assert {t: a.total for t, a in by_treatment.items()} == {
        "placebo": 46,
        "difamilast-0-3pct": 47,
        "difamilast-1pct": 53,
    }
    assert by_treatment["placebo"].mean == pytest.approx(11.8 - 0.83)
