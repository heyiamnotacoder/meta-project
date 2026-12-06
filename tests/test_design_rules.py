"""The design rules (#16, ADR-0006): what one study's reported arms become before they
enter the evidence store."""

import statistics

import pytest

from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    ArmData,
    ArmMean,
    BaselineArm,
    ContrastData,
    OutcomeData,
)
from meta_project.extraction import (
    DEFAULT_ICC,
    ArmsOutsideNetwork,
    ClusterDesign,
    CombinedArms,
    CrossoverDesign,
    DesignEffect,
    EstimateNotUsed,
    EstimateUsed,
    FirstPeriodData,
    ParallelDesign,
    ReportedArm,
    ReportedContrast,
    ReportedMeanArm,
    ReportedOutcome,
    UnusableEstimate,
    WithinParticipantDesign,
    apply_design_rules,
    describe,
)


def arm(label: str, treatment: str | None, events: int, total: int) -> ReportedArm:
    return ReportedArm(label=label, treatment=treatment, events=events, total=total)


def participants(data: OutcomeData) -> int:
    return sum(a.total for a in arms_of(data))


def arms_of(data: OutcomeData) -> ArmData:
    assert not isinstance(data, ContrastData)
    return data


def test_a_parallel_two_arm_trial_passes_through_unchanged() -> None:
    applied = apply_design_rules(
        ParallelDesign(),
        {"easi75": ReportedOutcome(arms=(arm("drug", "a", 30, 100), arm("pbo", "pbo", 10, 98)))},
    )

    assert applied.outcomes == {"easi75": (ArmCount("a", 30, 100), ArmCount("pbo", 10, 98))}
    assert applied.unusable == {}
    assert applied.adjustments == {}


def test_multi_arm_combines_arms_on_one_treatment_and_drops_ineligible_arms() -> None:
    # Two doses that the Seed pools into one Treatment, an arm on a drug outside the
    # network, and one shared placebo arm.
    reported = (
        arm("drug 100 mg", "a", 20, 100),
        arm("drug 200 mg", "a", 30, 100),
        arm("other drug", None, 25, 100),
        arm("placebo", "pbo", 10, 100),
    )

    applied = apply_design_rules(ParallelDesign(), {"easi75": ReportedOutcome(arms=reported)})

    assert applied.outcomes == {"easi75": (ArmCount("a", 50, 200), ArmCount("pbo", 10, 100))}
    assert participants(applied.outcomes["easi75"]) == 300  # each eligible patient once
    assert applied.adjustments == {"easi75": (ArmsOutsideNetwork(("other drug",)), CombinedArms())}


def test_multi_arm_keeps_arms_on_different_treatments_without_splitting_the_control() -> None:
    # The engines model the correlation between a multi-arm trial's comparisons, as both
    # Seeds do, so the shared control is entered once, whole.
    reported = (arm("a", "a", 20, 100), arm("b", "b", 25, 100), arm("pbo", "pbo", 10, 100))

    applied = apply_design_rules(ParallelDesign(), {"easi75": ReportedOutcome(arms=reported)})

    assert applied.outcomes["easi75"] == (
        ArmCount("a", 20, 100),
        ArmCount("b", 25, 100),
        ArmCount("pbo", 10, 100),
    )


def test_an_outcome_left_with_one_treatment_is_kept_so_it_can_be_listed() -> None:
    # It adds no comparison, but stats lists it as not pooled rather than it vanishing.
    reported = (arm("drug", "a", 20, 100), arm("other drug", None, 25, 100))

    applied = apply_design_rules(ParallelDesign(), {"easi75": ReportedOutcome(arms=reported)})

    assert applied.outcomes == {"easi75": (ArmCount("a", 20, 100),)}
    assert applied.adjustments == {"easi75": (ArmsOutsideNetwork(("other drug",)),)}


def test_crossover_uses_first_period_data_and_never_the_pooled_periods() -> None:
    # 60 patients, each treated with both drug and placebo: the all-period counts hold
    # every patient twice.
    applied = apply_design_rules(
        CrossoverDesign(),
        {
            "easi75": ReportedOutcome(
                arms=(arm("drug", "a", 30, 60), arm("pbo", "pbo", 12, 60)),
                first_period_arms=(arm("drug", "a", 14, 30), arm("pbo", "pbo", 5, 30)),
            )
        },
    )

    assert applied.outcomes == {"easi75": (ArmCount("a", 14, 30), ArmCount("pbo", 5, 30))}
    assert participants(applied.outcomes["easi75"]) == 60
    assert applied.adjustments == {"easi75": (FirstPeriodData(),)}


PAIRED = ReportedContrast("a", "pbo", "OR", 1.41, 0.39, "odds ratio 4.1 (95% CI 1.9 to 8.8)")


def test_crossover_prefers_its_paired_estimate_to_first_period_data() -> None:
    applied = apply_design_rules(
        CrossoverDesign(),
        {
            "easi75": ReportedOutcome(
                arms=(arm("drug", "a", 30, 60), arm("pbo", "pbo", 12, 60)),
                first_period_arms=(arm("drug", "a", 14, 30), arm("pbo", "pbo", 5, 30)),
                estimate=PAIRED,
            )
        },
    )

    assert applied.outcomes == {
        "easi75": ContrastData(BaselineArm("pbo"), (ArmContrast("a", 1.41, 0.39),))
    }
    (used,) = applied.adjustments["easi75"]
    assert used == EstimateUsed("paired", "odds ratio 4.1 (95% CI 1.9 to 8.8)")
    assert describe(used) == "paired estimate used: odds ratio 4.1 (95% CI 1.9 to 8.8)"


def test_a_cluster_trial_with_only_a_cluster_adjusted_estimate_is_pooled() -> None:
    adjusted = ReportedContrast("a", "pbo", "MD", -1.2, 0.4, "mean difference -1.2 (SE 0.4)")

    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=None, icc=None),
        {"itch": ReportedOutcome(arms=(), estimate=adjusted)},
    )

    assert applied.outcomes == {
        "itch": ContrastData(BaselineArm("pbo"), (ArmContrast("a", -1.2, 0.4),))
    }
    assert applied.adjustments == {
        "itch": (EstimateUsed("cluster-adjusted", "mean difference -1.2 (SE 0.4)"),)
    }


@pytest.mark.parametrize(
    ("estimate", "reason"),
    [
        (ReportedContrast(None, "pbo", "OR", 1.41, 0.39, "odds ratio 4.1"), "outside the network"),
        # A paired SMD is standardised by the SD of within-participant differences.
        (ReportedContrast("a", "pbo", "SMD", 0.8, 0.2, "SMD 0.8"), "standardised"),
        (UnusableEstimate("it is a risk ratio"), "it is a risk ratio"),
    ],
)
def test_an_estimate_that_cannot_be_used_falls_back_to_the_arms(
    estimate: ReportedContrast | UnusableEstimate, reason: str
) -> None:
    first_period = (arm("drug", "a", 14, 30), arm("pbo", "pbo", 5, 30))
    fallback = apply_design_rules(
        CrossoverDesign(),
        {"easi75": ReportedOutcome(arms=(), first_period_arms=first_period, estimate=estimate)},
    )
    nothing = apply_design_rules(
        CrossoverDesign(), {"easi75": ReportedOutcome(arms=(), estimate=estimate)}
    )

    skipped, first = fallback.adjustments["easi75"]
    assert first == FirstPeriodData()
    # The provenance says why the preferred estimate was passed over.
    assert isinstance(skipped, EstimateNotUsed)
    assert describe(skipped).startswith("paired estimate not used (")
    assert reason in describe(skipped)
    assert nothing.outcomes == {}
    assert reason in nothing.unusable["easi75"]
    assert "paired estimate" in nothing.unusable["easi75"]


def test_an_estimate_that_leaves_out_one_of_the_trials_treatments_is_not_used() -> None:
    # A three-period crossover of a, b and placebo reporting only a vs placebo paired:
    # pooling that alone would drop b's data, so its first-period arms are used.
    first_period = (arm("a", "a", 10, 20), arm("b", "b", 8, 20), arm("pbo", "pbo", 4, 20))

    applied = apply_design_rules(
        CrossoverDesign(),
        {"easi75": ReportedOutcome(arms=(), first_period_arms=first_period, estimate=PAIRED)},
    )

    assert applied.outcomes["easi75"] == (
        ArmCount("a", 10, 20),
        ArmCount("b", 8, 20),
        ArmCount("pbo", 4, 20),
    )
    skipped, _ = applied.adjustments["easi75"]
    assert "leaves out the trial's other Treatments (b)" in describe(skipped)


@pytest.mark.parametrize(
    ("estimate", "reason_mentions"),
    [(None, "neither a paired estimate nor first-period"), (UnusableEstimate("why"), "why")],
)
def test_crossover_without_first_period_data_is_unusable_for_that_outcome_only(
    estimate: UnusableEstimate | None, reason_mentions: str
) -> None:
    applied = apply_design_rules(
        CrossoverDesign(),
        {
            "easi75": ReportedOutcome(
                arms=(arm("drug", "a", 30, 60), arm("pbo", "pbo", 12, 60)),
                estimate=estimate,
            ),
            "sae": ReportedOutcome(
                arms=(arm("drug", "a", 2, 60), arm("pbo", "pbo", 1, 60)),
                first_period_arms=(arm("drug", "a", 1, 30), arm("pbo", "pbo", 1, 30)),
            ),
        },
    )

    assert set(applied.outcomes) == {"sae"}
    assert set(applied.unusable) == {"easi75"}
    assert reason_mentions in applied.unusable["easi75"]


def test_cluster_trial_is_shrunk_by_the_design_effect_with_the_default_icc() -> None:
    # Design effect = 1 + (m - 1) * ICC = 1 + 20 * 0.05 = 2.
    assert DEFAULT_ICC == 0.05
    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=21, icc=None),
        {"easi75": ReportedOutcome(arms=(arm("drug", "a", 31, 200), arm("pbo", "pbo", 9, 180)))},
    )

    # Rounded to whole numbers, halves up: 15.5 -> 16 and 4.5 -> 5.
    assert applied.outcomes == {"easi75": (ArmCount("a", 16, 100), ArmCount("pbo", 5, 90))}
    assert applied.adjustments == {
        "easi75": (DesignEffect(value=2, mean_cluster_size=21, icc=0.05, icc_reported=False),)
    }


def test_cluster_trial_uses_its_own_reported_icc_over_the_default() -> None:
    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=11, icc=0.2),  # design effect 3
        {"easi75": ReportedOutcome(arms=(arm("drug", "a", 30, 300), arm("pbo", "pbo", 15, 300)))},
    )

    assert applied.outcomes == {"easi75": (ArmCount("a", 10, 100), ArmCount("pbo", 5, 100))}
    (effect,) = applied.adjustments["easi75"]
    assert isinstance(effect, DesignEffect)
    assert effect.value == pytest.approx(3.0)
    assert (effect.icc, effect.icc_reported) == (0.2, True)


@pytest.mark.parametrize(
    ("estimate", "reason_mentions"),
    [
        (None, "neither a cluster-adjusted estimate nor"),
        (UnusableEstimate("it is a hazard ratio"), "cluster-adjusted estimate can't be used"),
    ],
)
def test_cluster_trial_without_a_cluster_size_is_unusable(
    estimate: UnusableEstimate | None, reason_mentions: str
) -> None:
    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=None, icc=None),
        {
            "easi75": ReportedOutcome(
                arms=(arm("drug", "a", 30, 300), arm("pbo", "pbo", 15, 300)),
                estimate=estimate,
            )
        },
    )

    assert applied.outcomes == {}
    assert reason_mentions in applied.unusable["easi75"]


def test_a_design_effect_that_leaves_an_arm_empty_makes_the_outcome_unusable() -> None:
    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=100, icc=None),  # design effect 5.95
        {"easi75": ReportedOutcome(arms=(arm("drug", "a", 1, 2), arm("pbo", "pbo", 9, 180)))},
    )

    assert applied.outcomes == {}
    assert "design effect" in applied.unusable["easi75"]


def test_the_default_icc_must_be_a_correlation() -> None:
    with pytest.raises(ValueError, match="default_icc"):
        apply_design_rules(ParallelDesign(), {}, default_icc=-3)


def test_an_arm_cannot_report_more_events_than_participants() -> None:
    with pytest.raises(ValueError, match="events"):
        arm("drug", "a", 11, 10)


def test_within_participant_trial_is_shrunk_by_the_design_effect_of_a_pair() -> None:
    # Split-body: each participant gives two sides, so m = 2 and the design effect is
    # 1 + ICC. Cochrane Lax 2024 (ICC 0.5): Asada 1987's 41/92 and 35/92 sides are
    # 27/61 and 23/61 in its own analysis file.
    applied = apply_design_rules(
        WithinParticipantDesign(icc=0.5),
        {
            "signs": ReportedOutcome(
                arms=(arm("suprofen", "s", 41, 92), arm("ufenamate", "u", 35, 92))
            )
        },
    )

    assert applied.outcomes == {"signs": (ArmCount("s", 27, 61), ArmCount("u", 23, 61))}
    assert applied.adjustments["signs"] == (
        DesignEffect(value=1.5, mean_cluster_size=2, icc=0.5, icc_reported=False),
    )


# Continuous Outcomes (#48): the same rules on mean, SD and n per arm.


def mean_arm(label: str, treatment: str | None, scores: list[float]) -> ReportedMeanArm:
    """An arm summarised from its participants' scores, so a rule can be checked against
    the summary of the scores it stands for."""
    return ReportedMeanArm(
        label=label,
        treatment=treatment,
        mean=statistics.mean(scores),
        sd=statistics.stdev(scores),
        total=len(scores),
    )


LOW = [1.0, 2.0, 4.0, 7.0]
MID = [3.0, 5.0, 6.0, 9.0, 12.0]
HIGH = [10.0, 14.0, 15.0]


def test_continuous_arms_on_one_treatment_combine_into_the_summary_of_all_their_scores() -> None:
    # Cochrane Handbook 6.5.2.10, applied in turn to three doses the network pools.
    reported = (
        mean_arm("drug 10 mg", "a", LOW),
        mean_arm("placebo", "pbo", [2.0, 3.0, 5.0]),
        mean_arm("drug 20 mg", "a", MID),
        mean_arm("drug 40 mg", "a", HIGH),
    )

    applied = apply_design_rules(ParallelDesign(), {"itch": ReportedOutcome(arms=reported)})

    drug, placebo = arms_of(applied.outcomes["itch"])
    assert isinstance(drug, ArmMean) and isinstance(placebo, ArmMean)
    everyone = LOW + MID + HIGH
    assert (drug.treatment, drug.total) == ("a", len(everyone))
    assert drug.mean == pytest.approx(statistics.mean(everyone))
    assert drug.sd == pytest.approx(statistics.stdev(everyone))
    assert placebo == ArmMean("pbo", statistics.mean([2.0, 3.0, 5.0]), 1.5275252316519468, 3)
    (combined,) = applied.adjustments["itch"]
    assert describe(combined) == (
        "arms on one Treatment combined (means and SDs by the Cochrane Handbook formula)"
    )


def test_a_cluster_trials_continuous_arms_divide_participants_and_keep_means_and_sds() -> None:
    # Design effect 1 + 20 * 0.05 = 2; 201 / 2 = 100.5 rounds up.
    reported = (
        ReportedMeanArm("drug", "a", mean=-4.5, sd=3.2, total=201),
        ReportedMeanArm("placebo", "pbo", mean=-1.25, sd=2.9, total=180),
    )

    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=21, icc=None), {"itch": ReportedOutcome(arms=reported)}
    )

    assert applied.outcomes == {
        "itch": (ArmMean("a", -4.5, 3.2, 101), ArmMean("pbo", -1.25, 2.9, 90))
    }
    (effect,) = applied.adjustments["itch"]
    assert describe(effect) == (
        "participants divided by the design effect 2 (assumed ICC 0.05); means and SDs unchanged"
    )


def test_a_design_effect_that_leaves_one_participant_makes_a_continuous_outcome_unusable() -> None:
    # An SD needs two participants: 5 / 2.5 = 2 is kept, 3 / 2.5 = 1.2 is not.
    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=4, icc=0.5),  # design effect 2.5
        {
            "kept": ReportedOutcome(
                arms=(ReportedMeanArm("d", "a", 1, 1, 5), ReportedMeanArm("p", "pbo", 2, 1, 5))
            ),
            "lost": ReportedOutcome(
                arms=(ReportedMeanArm("d", "a", 1, 1, 5), ReportedMeanArm("p", "pbo", 2, 1, 3))
            ),
        },
    )

    assert set(applied.outcomes) == {"kept"}
    assert "fewer than two participants" in applied.unusable["lost"]


def test_a_crossover_trials_continuous_outcome_uses_first_period_means() -> None:
    first = (mean_arm("drug", "a", LOW), mean_arm("placebo", "pbo", MID))
    applied = apply_design_rules(
        CrossoverDesign(),
        {
            "itch": ReportedOutcome(
                arms=(mean_arm("drug", "a", LOW + MID), mean_arm("placebo", "pbo", LOW + MID)),
                first_period_arms=first,
            )
        },
    )

    assert [(a.treatment, a.total) for a in arms_of(applied.outcomes["itch"])] == [
        ("a", 4),
        ("pbo", 5),
    ]


@pytest.mark.parametrize(
    ("sd", "total"), [(0.0, 10), (-1.0, 10), (float("nan"), 10), (1.0, 1), (1.0, 0)]
)
def test_a_continuous_arm_needs_a_positive_sd_and_two_participants(sd: float, total: int) -> None:
    with pytest.raises(ValueError, match="arm 'drug'"):
        ReportedMeanArm("drug", "a", mean=1.0, sd=sd, total=total)


def test_one_outcomes_arms_are_all_counts_or_all_means() -> None:
    with pytest.raises(ValueError, match="one kind"):
        ReportedOutcome(
            arms=(arm("drug", "a", 3, 10), ReportedMeanArm("pbo", "pbo", 1, 1, 10)),  # type: ignore[arg-type]
        )
