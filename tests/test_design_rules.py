"""The design rules (#16, ADR-0006): what one study's reported arms become before they
enter the evidence store."""

import pytest

from meta_project.evidence import ArmCount
from meta_project.extraction import (
    DEFAULT_ICC,
    ArmsOutsideNetwork,
    ClusterDesign,
    CombinedArms,
    CrossoverDesign,
    DesignEffect,
    FirstPeriodData,
    ParallelDesign,
    ReportedArm,
    ReportedOutcome,
    WithinParticipantDesign,
    apply_design_rules,
)


def arm(label: str, treatment: str | None, events: int, total: int) -> ReportedArm:
    return ReportedArm(label=label, treatment=treatment, events=events, total=total)


def participants(arms: tuple[ArmCount, ...]) -> int:
    return sum(a.total for a in arms)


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


@pytest.mark.parametrize(
    ("paired_estimate", "reason_mentions"),
    [(False, "neither paired nor first-period"), (True, "paired")],
)
def test_crossover_without_first_period_data_is_unusable_for_that_outcome_only(
    paired_estimate: bool, reason_mentions: str
) -> None:
    applied = apply_design_rules(
        CrossoverDesign(),
        {
            "easi75": ReportedOutcome(
                arms=(arm("drug", "a", 30, 60), arm("pbo", "pbo", 12, 60)),
                paired_estimate=paired_estimate,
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
    ("adjusted_estimate", "reason_mentions"),
    [(False, "neither a cluster-adjusted estimate nor"), (True, "cluster-adjusted")],
)
def test_cluster_trial_without_a_cluster_size_is_unusable(
    adjusted_estimate: bool, reason_mentions: str
) -> None:
    applied = apply_design_rules(
        ClusterDesign(mean_cluster_size=None, icc=None),
        {
            "easi75": ReportedOutcome(
                arms=(arm("drug", "a", 30, 300), arm("pbo", "pbo", 15, 300)),
                cluster_adjusted_estimate=adjusted_estimate,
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
