"""Seed Reproduction for a Bayesian Seed (#10): the Bayesian tolerance, SUCRA, and an
Outcome the Seed published no results for."""

import math
from datetime import date
from pathlib import Path

import pytest

from meta_project import stats
from meta_project.evidence import (
    EvidenceError,
    EvidenceStore,
    OutcomeReproduction,
    PublishedEstimate,
    ReproducedEstimate,
    ReproducedRank,
    SeedReproduction,
)
from meta_project.seed import reproduce
from meta_project.seed._drucker_2024 import published_drucker_2024
from meta_project.seed._reproduce import BAYESIAN_TOLERANCE, bayesian_matches, sucra_matches
from meta_project.seed._types import NotPublished, Published

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
SEED_SOURCES = ROOT / "seed-sources"


@pytest.mark.parametrize(
    ("printed", "ours", "mcse", "expected"),
    [
        ("5.3", 5.29, 0.0, True),
        # Printed to one decimal: 5.25 to 5.35, then 0.02 on the log scale either side.
        ("5.3", 5.35 * math.exp(0.019), 0.0, True),
        ("5.3", 5.35 * math.exp(0.03), 0.0, False),
        # A larger Monte Carlo error widens the tolerance to twice it.
        ("5.3", 5.35 * math.exp(0.03), 0.02, True),
        # "0.0" printed for a bound below 0.05: any small positive ratio rounds to it.
        ("0.0", 0.04, 0.0, True),
        ("15.3", 15.39, 0.0, True),
        ("15.3", 15.9, 0.0, False),
    ],
)
def test_a_bayesian_match_allows_the_printed_rounding_plus_0_02_or_twice_the_mcse(
    printed: str, ours: float, mcse: float, expected: bool
) -> None:
    assert bayesian_matches(printed, ours, mcse, "OR") is expected


@pytest.mark.parametrize(
    ("printed", "ours", "mcse", "expected"),
    [
        # Printed to one decimal: -8.55 to -8.45, then twice our Monte Carlo error.
        ("-8.5", -8.54, 0.0, True),
        ("-8.5", -8.56, 0.0, False),
        ("-8.5", -8.56, 0.01, True),
        ("-11.0", -10.92, 0.01, False),
        ("-11.0", -10.92, 0.02, True),
    ],
)
def test_a_mean_difference_matches_within_the_printed_rounding_plus_twice_the_mcse(
    printed: str, ours: float, mcse: float, expected: bool
) -> None:
    assert bayesian_matches(printed, ours, mcse, "MD") is expected


@pytest.mark.parametrize(
    ("printed", "ours", "expected"),
    [("0.79", 0.81, True), ("0.79", 0.825, False), ("0.79", 0.762, True)],
)
def test_sucra_matches_within_3_percentage_points_of_what_was_printed(
    printed: str, ours: float, expected: bool
) -> None:
    assert sucra_matches(printed, ours) is expected


def test_an_unpublished_outcome_has_nothing_to_compare() -> None:
    with pytest.raises(EvidenceError):
        OutcomeReproduction(
            "sae",
            "x",
            estimates=(),
            ranks=(ReproducedRank("a", "0.4", 0.4, True),),
            not_published="n",
        )


def test_a_sucra_mismatch_counts_like_an_estimate_mismatch() -> None:
    outcome = OutcomeReproduction(
        outcome="iga",
        source="x.pdf",
        estimates=(
            ReproducedEstimate(PublishedEstimate("a", "2.0", "1.5", "2.5"), 2.0, 1.5, 2.5, True),
        ),
        ranks=(
            ReproducedRank("a", "0.80", 0.70, False),
            ReproducedRank("placebo", "0.10", 0.1, True),
        ),
    )

    assert (outcome.matched, outcome.total) == (2, 3)
    assert outcome.untraced == ("a",)


def test_rankings_and_unpublished_outcomes_are_kept_in_the_store(tmp_path) -> None:  # type: ignore[no-untyped-def]
    folder = tmp_path / "demo"
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(
        "id: demo\ntitle: Demo\ncondition: C\nframework: bayesian\n"
        "model: {effects: random, random_seed: 1}\nreference_treatment: placebo\n"
        "treatments: [{id: placebo, name: Placebo}, {id: a, name: A}]\n"
        "outcomes: [{id: sae, name: SAE, kind: binary, effect_measure: OR, better: lower},\n"
        "  {id: iga, name: IGA, kind: binary, effect_measure: OR, better: higher}]\n"
    )
    store = EvidenceStore(tmp_path)
    reproduction = SeedReproduction(
        run_on=date(2026, 12, 5),
        tolerance="t",
        outcomes=(
            OutcomeReproduction(
                outcome="sae",
                source="x.pdf",
                estimates=(),
                not_published="Not published; available from the authors on request.",
            ),
            OutcomeReproduction(
                outcome="iga",
                source="x.pdf",
                estimates=(),
                ranks=(ReproducedRank("a", "0.40", 0.4123, True),),
            ),
        ),
    )

    store.write_seed_reproduction("demo", reproduction)

    assert store.load("demo").seed_reproduction == reproduction


def test_the_systemic_seed_is_judged_by_the_bayesian_tolerance() -> None:
    """A fit equal to the Seed's printed IGA table, with our Monte Carlo error, reproduces
    all of it; Outcomes without a fit reproduce nothing; SAE has nothing to reproduce."""
    definition = EvidenceStore(EVIDENCE).load("systemic-ad").definition
    published = published_drucker_2024(Path(), definition)["iga-success"]
    assert isinstance(published, Published)
    effects = tuple(
        stats.RelativeEffect(
            e.treatment,
            math.log(float(e.estimate)),
            0.1,
            math.log(float(e.lower)) - 0.03,  # Outside 0.02, inside twice the MCSE.
            math.log(float(e.upper)),
        )
        for e in published.estimates
    )
    sucra = tuple(stats.RankScore(t, float(p) + 0.02) for t, p in published.sucra.items())
    mcse = tuple(stats.MonteCarloStandardErrors(e.treatment, 0.0, 0.02, 0.0) for e in effects)
    fit = stats.NetworkFit(
        reference="placebo",
        effects=effects,
        league=(),
        ranking=stats.Ranking("SUCRA", sucra),
        node_splits=(),
        tau2=0.0,
        diagnostics=stats.BayesianDiagnostics(1000, stats.SamplerSettings(), 1.0, (), mcse, ()),
        not_pooled=(),
    )
    fits = {o.id: None for o in definition.outcomes} | {
        "iga-success": fit,
        "easi": _fit_on(published_drucker_2024(Path(), definition)["easi"]),
    }

    reproduction = reproduce(definition, fits, SEED_SOURCES, date(2026, 12, 5))

    by_outcome = {o.outcome: o for o in reproduction.outcomes}
    assert (by_outcome["iga-success"].matched, by_outcome["iga-success"].total) == (19, 19)
    assert by_outcome["iga-success"].source.endswith("jamadermatol-e242192-s002.pdf (eTable 12)")
    assert (by_outcome["easi-50"].matched, by_outcome["easi-50"].total) == (0, 19)
    assert (by_outcome["easi"].matched, by_outcome["easi"].total) == (19, 19)
    sae = by_outcome["serious-adverse-events"]
    assert (sae.total, sae.accounted_for) == (0, True)
    assert sae.not_published is not None and "on request" in sae.not_published
    assert reproduction.tolerance == BAYESIAN_TOLERANCE


def _fit_on(published: Published | NotPublished) -> stats.NetworkFit:
    """A fit of mean differences equal to what the Seed printed, a little off at the lower
    bound but within twice the Monte Carlo error."""
    assert isinstance(published, Published)
    effects = tuple(
        stats.RelativeEffect(
            e.treatment, float(e.estimate), 0.5, float(e.lower) - 0.08, float(e.upper)
        )
        for e in published.estimates
    )
    mcse = tuple(stats.MonteCarloStandardErrors(e.treatment, 0.0, 0.02, 0.0) for e in effects)
    sucra = tuple(stats.RankScore(t, float(p)) for t, p in published.sucra.items())
    return stats.NetworkFit(
        reference="placebo",
        effects=effects,
        league=(),
        ranking=stats.Ranking("SUCRA", sucra),
        node_splits=(),
        tau2=0.0,
        diagnostics=stats.BayesianDiagnostics(1000, stats.SamplerSettings(), 1.0, (), mcse, ()),
        not_pooled=(),
    )


def test_the_systemic_seeds_recorded_reproduction_matches_or_traces_every_result() -> None:
    # Recorded by `meta-project seed-reproduce systemic-ad` (Supplement 2, eTables 1, 3, 5,
    # 7 and 9-12).
    reproduction = EvidenceStore(EVIDENCE).load("systemic-ad").seed_reproduction
    assert reproduction is not None
    published = {o.outcome: o for o in reproduction.outcomes if o.not_published is None}

    assert set(published) == {
        "easi-50", "easi-75", "easi-90", "iga-success", "easi", "poem", "dlqi", "pp-nrs"
    }  # fmt: skip
    assert all(o.total > 0 for o in published.values())
    assert reproduction.accounted_for
    assert reproduction.tolerance == BAYESIAN_TOLERANCE
