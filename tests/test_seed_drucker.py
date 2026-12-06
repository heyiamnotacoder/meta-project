"""Loading the systemic Seed (Drucker 2024, JAMA Dermatol Supplement 1) from its own
workbook, by the rules of the Seed's own R code (#10).

The checks are against the workbook's rows and the Seed's `gemtc` code
(`AD-NMA-Nov-2023-statistical-code.docx`): adults, up to 16 weeks, whole populations,
counts rounded as R's `round` does, changes from baseline worked out as its code does.
"""

import json
import math
from functools import cache
from pathlib import Path

import pytest

from meta_project.evidence import (
    ArmCount,
    ArmMean,
    ContrastData,
    EvidenceStore,
    IncludedStudy,
    OutcomeData,
    treatments_of,
)
from meta_project.pipeline import load_seed_into
from meta_project.seed import SeedLoad, load_seed
from meta_project.seed._ids import slug

REPO = Path(__file__).resolve().parent.parent
SYSTEMIC = "systemic-ad"
WORKBOOK = (
    "seed-sources/drucker-living-nma/jama-dermatol-2024-supplement/jamadermatol-e242192-s001.xlsx"
)


@cache
def seed() -> SeedLoad:
    definition = EvidenceStore(REPO / "evidence").load(SYSTEMIC).definition
    return load_seed(definition, REPO / "seed-sources")


def study(label: str) -> IncludedStudy:
    return next(s for s in seed().studies if s.label == label)


def arms(label: str, outcome: str) -> dict[str, tuple[int, int]]:
    data = study(label).outcomes[outcome]
    assert not isinstance(data, ContrastData)
    assert all(isinstance(a, ArmCount) for a in data)
    return {a.treatment: (a.events, a.total) for a in data if isinstance(a, ArmCount)}


def test_counts_come_from_the_short_term_rows_rounded_as_r_rounds_them() -> None:
    # Rows 872-873 (week 16): 35.62 of 137 and 56.442 of 138. Rows 874-875 are week 26.
    assert arms("Gutermuth Belgium 2021 (ECZTRA7)", "iga-success") == {
        "placebo": (36, 137),
        "tralokinumab-600mg-300mg-q2w": (56, 138),
    }
    # Python's round, like R's, rounds half to even: 0.5 -> 0, 2.5 -> 2.
    source = study("Gutermuth Belgium 2021 (ECZTRA7)").sources["iga-success"]
    assert source.file == WORKBOOK
    assert source.rows == (872, 873)
    assert source.note is not None and "rounded" in source.note


def test_the_time_code_is_read_as_the_seed_reads_it_whatever_its_case() -> None:
    # Weidinger 2023's rows say "S", not "s"; the Seed's code lowers the case.
    assert arms("Weidinger 2023 (Amlitelimab)", "iga-success") == {
        "amlitelimab-200mg-100mg-q4w": (12, 27),
        "amlitelimab-500mg-250mg-q4w": (10, 27),
        "placebo": (2, 24),
    }


def test_only_the_adult_network_is_loaded() -> None:
    labels = {s.label for s in seed().studies}
    # Children's trials (include C) and adolescent ones (BC) are the Seed's other networks.
    assert "Bemanian Iran 2005" not in labels
    assert "Eichenfield USA 2021 (JADE TEEN) (NCT03796676)" not in labels


def test_whole_population_rows_are_used_not_a_subgroups() -> None:
    # ADvocate2, IGA: rows 1699-1700 are everyone; rows 1703-1704 the "adults" subgroup.
    advocate2 = "Silverberg 2023 NCT04178967 (ADvocate2)"
    assert arms(advocate2, "iga-success") == {
        "placebo": (16, 146),
        "lebrikizumab-500mg-250mg-q2w": (93, 281),
    }
    assert study(advocate2).sources["iga-success"].rows == (1699, 1700)


def test_studies_carry_their_registry_ids_and_pmid() -> None:
    beck = study("Beck USA 2014")
    # The workbook stores NCT01548404 as the number 1548404.
    assert beck.registry_ids == ("NCT01548404",)
    assert beck.pmid == "25006719"
    # Other registries' ids as the registry writes them.
    assert study("Schram Holland 2011").registry_ids == ("NTR1916",)
    assert study("Kabashima Japan 2020").registry_ids == ("JapicCTI-173740",)
    # A label with a trailing space in the workbook is the same study.
    assert study("Simpson USA 2016 SOLO1").registry_ids


def test_the_seeds_risk_of_bias_is_carried_over_per_study() -> None:
    hanifin = study("Hanifin USA 1993").rob1
    assert hanifin is not None
    assert hanifin.domains["random_sequence_generation"] == "low"
    assert hanifin.domains["incomplete_outcome_data"] == "high"
    # The Seed wrote "low" in lower case here; levels are read whatever their case.
    assert hanifin.domains["blinding_of_participants_and_personnel"] == "low"
    # Support text from the ROB sheet, both of the study's rows joined.
    assert "Placebo injections" in hanifin.support["blinding_of_participants_and_personnel"]
    assert hanifin.source is not None
    assert hanifin.source.file == WORKBOOK
    assert hanifin.source.note is not None and "ROB sheet rows 7, 8" in hanifin.source.note


def test_treatments_are_named_as_the_seed_describes_its_arms() -> None:
    definition = EvidenceStore(REPO / "evidence").load(SYSTEMIC).definition
    # Node Nemolizumab_01mg_q4w is 0.1 mg/kg; the ARMS sheet says so.
    assert definition.treatment("nemolizumab-01mg-q4w").name == "Nemolizumab 0.1 mg/kg SC q4weeks"


def test_every_loaded_arm_is_a_treatment_of_the_definition() -> None:
    definition = EvidenceStore(REPO / "evidence").load(SYSTEMIC).definition
    treatments = {t.id for t in definition.treatments}
    for s in seed().studies:
        for data in s.outcomes.values():
            assert set(treatments_of(data)) <= treatments, s.label


def test_the_seed_load_is_what_the_evidence_store_holds() -> None:
    stored = EvidenceStore(REPO / "evidence").load(SYSTEMIC).studies
    assert stored == seed().studies


@pytest.mark.parametrize(
    "outcome",
    [
        "iga-success",
        "easi-50",
        "easi-75",
        "easi-90",
        "serious-adverse-events",
        "withdrawals-adverse-events",
        "easi",
        "poem",
        "dlqi",
        "pp-nrs",
    ],
)
def test_every_outcome_of_the_seed_is_loaded(outcome: str) -> None:
    assert sum(outcome in s.outcomes for s in seed().studies) > 20


def test_seed_load_writes_every_study(tmp_path: Path) -> None:
    # The definition as it stood before the sign-off: a signed-off Seed is not reloaded.
    folder = tmp_path / SYSTEMIC
    folder.mkdir()
    definition = (REPO / "evidence" / SYSTEMIC / "living-meta-analysis.yaml").read_text()
    (folder / "living-meta-analysis.yaml").write_text(
        "".join(
            line
            for line in definition.splitlines(keepends=True)
            if not line.startswith("  data_signed_off:")
        )
    )
    store = EvidenceStore(tmp_path)

    loaded = load_seed_into(store, SYSTEMIC, REPO / "seed-sources")

    assert store.load(SYSTEMIC).studies == loaded.studies


ANALYSES = {
    "iga-success": "iga",
    "easi-50": "easi50",
    "easi-75": "easi75",
    "easi-90": "easi90",
    "serious-adverse-events": "sae",
    "withdrawals-adverse-events": "wdr",
}


@pytest.mark.parametrize(("outcome", "analysis"), ANALYSES.items())
def test_each_outcome_holds_exactly_the_arms_the_seeds_own_code_prepares(
    outcome: str, analysis: str
) -> None:
    # tests/fixtures/drucker/seed-data.R runs the Seed's data preparation (fpd) on the
    # workbook; its output is what the Seed's gemtc network was built from.
    expected = json.loads((REPO / "tests/fixtures/drucker/seed-data.json").read_text())[analysis]
    seeds_arms = sorted(
        (" ".join(r["study"].split()), slug(r["treatment"]), r["responders"], r["sampleSize"])
        for r in expected
    )
    loaded = sorted(
        (s.label, a.treatment, a.events, a.total)
        for s in seed().studies
        for a in _arms(s.outcomes.get(outcome, ()))
        if isinstance(a, ArmCount)
    )
    assert loaded == seeds_arms


CONTINUOUS = {"easi": "easi", "poem": "poem", "dlqi": "qol", "pp-nrs": "itch"}


@pytest.mark.parametrize(("outcome", "analysis"), CONTINUOUS.items())
def test_each_continuous_outcome_holds_the_changes_the_seeds_own_code_works_out(
    outcome: str, analysis: str
) -> None:
    # The Seed's code works out each arm's change from baseline and its SE from whatever
    # the row gives (SDs, CIs, percentage changes, differences against the reference
    # arm, baseline and follow-up). Studies with arms on one Treatment are not loaded:
    # gemtc drops them too (Vyas 2023, one apremilast arm).
    rows = json.loads((REPO / "tests/fixtures/drucker/seed-data.json").read_text())[analysis]
    by_study: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        by_study.setdefault(" ".join(str(row["study"]).split()), []).append(row)
    seeds_arms = sorted(
        (label, slug(str(r["treatment"])), r["mean"], r["std.err"], r["n"])
        for label, study_rows in by_study.items()
        if len(study_rows) > 1
        for r in study_rows
    )
    loaded = sorted(
        (s.label, a.treatment, a.mean, a.sd / math.sqrt(a.total), a.total)
        for s in seed().studies
        for a in _arms(s.outcomes.get(outcome, ()))
        if isinstance(a, ArmMean)
    )
    assert [a[:2] for a in loaded] == [a[:2] for a in seeds_arms]
    assert [a[2:] for a in loaded] == [pytest.approx(a[2:]) for a in seeds_arms]


def _arms(data: OutcomeData) -> tuple[object, ...]:
    """Arm-level data as it is; contrast-level data has no arms."""
    return () if isinstance(data, ContrastData) else data
