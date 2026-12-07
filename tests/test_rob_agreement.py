"""RoB agreement with a Seed, for the Benchmark (#19 for #21/#22, ADR-0012).

The pipeline's RoB 2 judgement of a study is compared with the Seed's for each Outcome both
judged: raw agreement and Cohen's kappa, overall and per domain, with every disagreement
listed with the pipeline's reason. The kappa here is worked out by hand.
"""

import pytest

from meta_project.benchmark import RobPair, score_rob_agreement
from meta_project.evidence import RoB2Judgement, RoB2Level


def _judged(overall: RoB2Level, randomisation: RoB2Level) -> RoB2Judgement:
    return RoB2Judgement(
        overall=overall,
        domains={"randomisation": randomisation},
        support={"randomisation": f"Pipeline says {randomisation}."},
        overall_support=f"Pipeline says {overall} overall.",
    )


def test_agreement_and_kappa_overall_and_per_domain_with_each_disagreement() -> None:
    # Overall: seed (L, L, S, H) vs pipeline (L, S, S, H): 3 of 4 agree.
    # p_o = 0.75; p_e = (2x1 + 1x2 + 1x1) / 16 = 5/16; kappa = (0.75 - 5/16) / (11/16) = 7/11.
    pairs = [
        RobPair("A", "response", _judged("low", "low"), _judged("low", "low")),
        RobPair("B", "response", _judged("low", "low"), _judged("some-concerns", "low")),
        RobPair("C", "response", _judged("some-concerns", "low"), _judged("some-concerns", "low")),
        RobPair("D", "response", _judged("high", "high"), _judged("high", "high")),
    ]

    score = score_rob_agreement(pairs)

    assert (score.overall.agreed, score.overall.total) == (3, 4)
    assert score.overall.kappa == pytest.approx(7 / 11)
    randomisation = score.domains["randomisation"]
    assert (randomisation.agreed, randomisation.total, randomisation.kappa) == (4, 4, 1.0)
    assert "missing_outcome_data" not in score.domains, "no pair judged it on both sides"
    [disagreement] = score.disagreements
    assert (disagreement.study, disagreement.outcome, disagreement.domain) == (
        "B",
        "response",
        "overall",
    )
    assert (disagreement.reference, disagreement.pipeline) == ("low", "some-concerns")
    assert disagreement.support == "Pipeline says some-concerns overall."


def test_kappa_is_undefined_when_every_judgement_falls_in_one_level() -> None:
    pairs = [RobPair(s, "response", _judged("low", "low"), _judged("low", "low")) for s in "AB"]

    assert score_rob_agreement(pairs).overall.kappa is None
