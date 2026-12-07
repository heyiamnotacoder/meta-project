"""Extraction agreement (#22, #99): the pipeline's data for a study, compared Outcome by
Outcome with a reference's data for it (the Seed's own, or a reference extraction, #98).

Agreement is counted on the reference's Outcomes with data and on the reference's arms (or
contrasts) in them. Counts and totals must match exactly; means, SDs, estimates and standard
errors within the reference's rounding. Every Outcome that doesn't agree is listed, with the
pipeline's own note on it where it gave one.
"""

import json
from collections.abc import Mapping
from pathlib import Path

import jsonschema

from meta_project.benchmark import (
    ExtractionPair,
    Rate,
    agrees,
    extraction_agreement_json,
    score_extraction,
)
from meta_project.evidence import (
    ArmContrast,
    ArmCount,
    ArmMean,
    BaselineArm,
    ContrastData,
    IncludedStudy,
    OutcomeData,
    ReportedWithoutData,
)

SCHEMA = Path(__file__).resolve().parents[1] / "schema" / "benchmark.schema.json"


def _arms(*arms: tuple[str, int, int]) -> tuple[ArmCount, ...]:
    return tuple(ArmCount(t, e, n) for t, e, n in arms)


SEED = IncludedStudy(
    id="smith-2022",
    label="Smith 2022",
    outcomes={
        "iga": _arms(("alfa", 30, 100), ("placebo", 10, 100)),
        "itch": _arms(("alfa", 40, 100), ("placebo", 20, 100)),
        "thinning": _arms(("alfa", 2, 100), ("placebo", 0, 100)),
        "withdrawal": _arms(("alfa", 5, 100), ("placebo", 4, 100)),
    },
    reported_without_data={"burning": ReportedWithoutData("data-not-extractable", "Only %.")},
)
PIPELINE = IncludedStudy(
    id="pubmed-1",
    label="Smith 2022",
    outcomes={
        # Same arms, listed in another order: agrees.
        "iga": _arms(("placebo", 10, 100), ("alfa", 30, 100)),
        # One arm's events differ.
        "itch": _arms(("alfa", 41, 100), ("placebo", 20, 100)),
        # Mapped to another Treatment.
        "thinning": _arms(("beta", 2, 100), ("placebo", 0, 100)),
        # Data the Seed could not use.
        "burning": _arms(("alfa", 9, 100), ("placebo", 3, 100)),
    },
    reported_without_data={
        "withdrawal": ReportedWithoutData("data-not-extractable", "Withdrawals not by arm.")
    },
)


def test_outcomes_and_arms_agree_only_when_treatment_events_and_total_all_match() -> None:
    score = score_extraction([ExtractionPair("Smith 2022", "pubmed:1", SEED, PIPELINE)])

    assert score.studies == 1
    assert score.outcomes == Rate(agreed=1, total=4)
    # iga 2 of 2, itch 1 of 2, thinning 1 of 2 (placebo), withdrawal 0 of 2.
    assert score.arms == Rate(agreed=4, total=8)


def test_every_outcome_that_does_not_agree_is_listed_with_the_pipelines_note() -> None:
    pairs = [ExtractionPair("Smith 2022", "pubmed:1", SEED, PIPELINE, held={})]
    disagreements = score_extraction(pairs).disagreements

    assert [(d.outcome, d.verdict, d.note, d.reference_note) for d in disagreements] == [
        ("itch", "different_numbers", None, None),
        ("thinning", "different_arms", None, None),
        ("withdrawal", "not_extracted", "Withdrawals not by arm.", None),
        ("burning", "not_in_reference", None, "Only %."),
    ]
    itch = disagreements[0]
    assert (itch.study, itch.record) == ("Smith 2022", "pubmed:1")
    assert itch.reference == SEED.outcomes["itch"]
    assert itch.pipeline == PIPELINE.outcomes["itch"]


def test_data_held_for_the_maintainer_counts_as_not_extracted_and_says_why() -> None:
    iga, itch = SEED.outcomes["iga"], SEED.outcomes["itch"]
    seed = IncludedStudy("smith-2022", "Smith 2022", outcomes={"iga": iga, "itch": itch})
    pipeline = IncludedStudy("pubmed-1", "Smith 2022", outcomes={"iga": iga})
    held = {"itch": "Reported as itch NRS at week 2, not week 4."}

    score = score_extraction([ExtractionPair("Smith 2022", "pubmed:1", seed, pipeline, held)])

    assert score.outcomes == Rate(agreed=1, total=2)
    [held_back] = score.disagreements
    assert (held_back.verdict, held_back.note) == ("not_extracted", held["itch"])


def _means(*arms: tuple[str, float, float, int]) -> tuple[ArmMean, ...]:
    return tuple(ArmMean(t, m, sd, n) for t, m, sd, n in arms)


def _contrast(baseline: str, *contrasts: tuple[str, float, float]) -> ContrastData:
    return ContrastData(
        BaselineArm(baseline, standard_error=0.05 if len(contrasts) > 1 else None),
        tuple(ArmContrast(t, est, se) for t, est, se in contrasts),
    )


def _pair(
    reference: Mapping[str, OutcomeData], pipeline: Mapping[str, OutcomeData]
) -> ExtractionPair:
    return ExtractionPair(
        "Lee 2024",
        "pubmed:2",
        IncludedStudy("lee-2024", "Lee 2024", outcomes=reference),
        IncludedStudy("pubmed-2", "Lee 2024", outcomes=pipeline),
    )


def test_continuous_arms_agree_within_the_references_rounding() -> None:
    reference = {
        # Printed to one decimal: anything that rounds to it agrees.
        "easi": _means(("alfa", -12.3, 7.1, 150), ("placebo", -5.0, 6.8, 148)),
        # Totals must match exactly.
        "itch": _means(("alfa", -3.1, 2.2, 150), ("placebo", -1.2, 2.0, 148)),
        # An SD worked out from a CI keeps many decimals: compared to 0.1%.
        "dlqi": _means(("alfa", -6.0, 5.4772256, 150), ("placebo", -2.0, 5.0990195, 148)),
        # A mean off by more than the rounding.
        "poem": _means(("alfa", -8.0, 6.0, 150), ("placebo", -3.0, 6.0, 148)),
    }
    pipeline = {
        "easi": _means(("alfa", -12.34, 7.05, 150), ("placebo", -4.96, 6.8, 148)),
        "itch": _means(("alfa", -3.1, 2.2, 151), ("placebo", -1.2, 2.0, 148)),
        "dlqi": _means(("alfa", -6.0, 5.48, 150), ("placebo", -2.0, 5.099, 148)),
        "poem": _means(("alfa", -8.2, 6.0, 150), ("placebo", -3.0, 6.0, 148)),
    }

    score = score_extraction([_pair(reference, pipeline)])

    assert score.outcomes == Rate(agreed=2, total=4)
    assert score.arms == Rate(agreed=6, total=8)
    assert [(d.outcome, d.verdict) for d in score.disagreements] == [
        ("itch", "different_numbers"),
        ("poem", "different_numbers"),
    ]


def test_contrast_level_data_agree_on_baseline_estimates_and_standard_errors() -> None:
    reference = {
        "easi": _contrast("placebo", ("alfa", -7.3, 1.2)),
        "itch": _contrast("placebo", ("alfa", -0.85, 0.21), ("beta", -0.40, 0.22)),
        "dlqi": _contrast("placebo", ("alfa", -3.1, 0.9)),
        "poem": _contrast("placebo", ("alfa", -2.5, 0.7)),
        "scorad": _contrast("placebo", ("alfa", -9.0, 2.0)),
    }
    pipeline: dict[str, OutcomeData] = {
        "easi": _contrast("placebo", ("alfa", -7.28, 1.2)),
        # One contrast's standard error differs.
        "itch": _contrast("placebo", ("beta", -0.40, 0.22), ("alfa", -0.85, 0.25)),
        # The same single contrast the other way round: the same data.
        "dlqi": _contrast("alfa", ("placebo", 3.1, 0.9)),
        # Arms where the reference has estimates.
        "poem": _means(("alfa", -8.0, 6.0, 150), ("placebo", -5.5, 6.0, 148)),
        # Another Treatment.
        "scorad": _contrast("placebo", ("beta", -9.0, 2.0)),
    }

    score = score_extraction([_pair(reference, pipeline)])

    assert score.outcomes == Rate(agreed=2, total=5)
    # easi 1 of 1, itch 1 of 2, dlqi 1 of 1, poem 0 of 1, scorad 0 of 1.
    assert score.arms == Rate(agreed=3, total=6)
    assert [(d.outcome, d.verdict) for d in score.disagreements] == [
        ("itch", "different_numbers"),
        ("poem", "different_kind"),
        ("scorad", "different_arms"),
    ]
    poem = score.disagreements[1]
    assert (poem.reference, poem.pipeline) == (reference["poem"], pipeline["poem"])


def test_the_report_shows_arms_means_and_contrasts_as_rows_the_schema_accepts() -> None:
    reference: dict[str, OutcomeData] = {
        "iga": _arms(("alfa", 30, 100), ("placebo", 10, 100)),
        "easi": _means(("alfa", -12.3, 7.1, 150), ("placebo", -5.0, 6.8, 148)),
        "itch": _contrast("placebo", ("alfa", -0.85, 0.21)),
    }
    pipeline = {"easi": _means(("alfa", -12.9, 7.1, 150), ("placebo", -5.0, 6.8, 148))}
    score = score_extraction([_pair(reference, pipeline)])

    report = extraction_agreement_json(score, ())

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(report, {"$defs": schema["$defs"], "$ref": "#/$defs/ExtractionAgreement"})
    rows = {d["outcome"]: (d["reference"], d["pipeline"]) for d in report["disagreements"]}
    assert rows["iga"][1] == []
    assert rows["easi"][1][0] == {"treatment": "alfa", "mean": -12.9, "sd": 7.1, "total": 150}
    assert rows["itch"][0] == [
        {
            "treatment": "alfa",
            "versus": "placebo",
            "estimate": -0.85,
            "standardError": 0.21,
            "versusStandardError": None,
        }
    ]


def test_numbers_agree_at_the_precision_of_the_less_precise_of_the_two() -> None:
    # One decimal on either side: 7.14 rounds to 7.1.
    assert agrees(7.1, 7.14) and agrees(7.14, 7.1)
    assert not agrees(7.1, 7.2)
    # Float noise from arithmetic is not taken for precision.
    assert agrees(25.3 - 12.1, 13.2) and agrees(25.3 - 12.1, 13.24)
    # Both worked out (many decimals): within 0.1%.
    assert agrees(5.4772256, 5.4801) and not agrees(5.4772256, 5.49)
    # A whole number is taken as printed to one decimal: a stored number can't say more.
    assert agrees(6.0, 6.04) and not agrees(6.0, 6.2)


def test_multi_arm_contrasts_are_compared_on_the_references_baseline_including_its_se() -> None:
    reference = ContrastData(
        BaselineArm("placebo", standard_error=0.1),
        (ArmContrast("alfa", -0.8, 0.2), ArmContrast("beta", -0.5, 0.3)),
    )
    # The same data against alfa: arm variances placebo 0.01, alfa 0.03, beta 0.08.
    rebased = ContrastData(
        BaselineArm("alfa", standard_error=0.03**0.5),
        (ArmContrast("placebo", 0.8, 0.2), ArmContrast("beta", 0.3, 0.11**0.5)),
    )
    wrong_baseline_se = ContrastData(
        BaselineArm("placebo", standard_error=0.18),
        (ArmContrast("alfa", -0.8, 0.2), ArmContrast("beta", -0.5, 0.3)),
    )

    score = score_extraction(
        [
            _pair(
                {"easi": reference, "itch": reference}, {"easi": rebased, "itch": wrong_baseline_se}
            )
        ]
    )

    assert score.outcomes == Rate(agreed=1, total=2)
    assert [(d.outcome, d.verdict) for d in score.disagreements] == [("itch", "different_numbers")]
