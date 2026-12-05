"""Extraction agreement for the back-test (#22, ADR-0008): the pipeline's arm-level data for a
Seed-included study, compared Outcome by Outcome with the Seed's own data for it.

Agreement is counted on the Seed's Outcomes with data (an Outcome agrees when every arm has
the same Treatment, events and total) and on the Seed's arms in them. Every Outcome that
doesn't agree is listed, with the pipeline's own note on it where it gave one.
"""

from meta_project.benchmark import ExtractionPair, Rate, score_extraction
from meta_project.evidence import ArmCount, IncludedStudy, ReportedWithoutData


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

    assert [(d.outcome, d.verdict, d.note, d.seed_note) for d in disagreements] == [
        ("itch", "different_numbers", None, None),
        ("thinning", "different_arms", None, None),
        ("withdrawal", "not_extracted", "Withdrawals not by arm.", None),
        ("burning", "not_in_seed", None, "Only %."),
    ]
    itch = disagreements[0]
    assert (itch.study, itch.record) == ("Smith 2022", "pubmed:1")
    assert itch.seed == SEED.outcomes["itch"]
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
