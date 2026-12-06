"""How one extraction answer becomes an Included Study under the design rules (#16).

Contained tests of `extraction.extract` with a scripted model answer: the design the
model reports decides which rule applies, a value outside its range counts as not
reported rather than losing the study, and what a rule did is kept with the study.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import pytest

from meta_project.evidence import (
    ArmCount,
    ContrastData,
    FrequentistAnalysis,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    Outcome,
    ScreenedRecord,
    Treatment,
)
from meta_project.extraction import extract
from meta_project.llm import LlmError, LlmReply, LlmRequest
from meta_project.retrieval import SourceText

DEFINITION = LivingMetaAnalysisDefinition(
    id="lma",
    title="Test",
    condition="Test condition",
    analysis=FrequentistAnalysis(effects="common"),
    reference_treatment="vehicle",
    treatments=(Treatment("vehicle", "Vehicle"), Treatment("cream", "Cream 1%")),
    outcomes=(Outcome("clear", "Clear skin", "binary", "OR", "higher"),),
)
RECORD = ScreenedRecord(
    id="pubmed:1",
    source="pubmed",
    title="A trial",
    entry_date=date(2026, 11, 1),
    pmid="1",
    doi=None,
    registry_ids=(),
)


@dataclass
class ScriptedModel:
    answer: Mapping[str, Any]

    def complete_json(self, request: LlmRequest) -> LlmReply:
        return LlmReply(self.answer, request.model)


def _extract(design: Mapping[str, Any], outcome: Mapping[str, Any]) -> IncludedStudy:
    answer = {
        "study_label": "TRIAL-1",
        "design": dict(design),
        "outcomes": [
            {
                "outcome": "clear",
                "first_period_arms": None,
                "estimate": None,
                **outcome,
            }
        ],
        "unmapped_arms": [],
    }
    source = SourceText("abstract", "pubmed:1", "Abstract.")
    return extract(RECORD, source, DEFINITION, ScriptedModel(answer), date(2026, 12, 4)).study


def _arms(*arms: tuple[str, int, int]) -> list[dict[str, Any]]:
    return [{"arm": t, "treatment": t, "events": e, "total": n} for t, e, n in arms]


def _counts(study: IncludedStudy) -> list[tuple[str, int, int]]:
    arms = study.outcomes["clear"]
    assert not isinstance(arms, ContrastData)
    assert all(isinstance(a, ArmCount) for a in arms)
    return [(a.treatment, a.events, a.total) for a in arms if isinstance(a, ArmCount)]


def test_a_split_body_trial_counts_each_participant_once_and_says_how() -> None:
    # 92 sides of 46 participants per arm; the design effect 1 + ICC 0.5 gives 61 each.
    study = _extract(
        {"kind": "within-participant", "mean_cluster_size": None, "icc": None},
        {"arms": _arms(("vehicle", 20, 92), ("cream", 41, 92))},
    )

    assert _counts(study) == [("vehicle", 13, 61), ("cream", 27, 61)]
    assert study.design == "within-participant"
    assert study.extraction is not None
    assert "design effect 1.5" in study.extraction.notes["clear"]


def test_a_cluster_size_or_icc_out_of_range_counts_as_not_reported() -> None:
    # An ICC of 5 (meant as 5%) is not a correlation: the default ICC is used instead.
    study = _extract(
        {"kind": "cluster", "mean_cluster_size": 21, "icc": 5},
        {"arms": _arms(("vehicle", 20, 200), ("cream", 40, 200))},
    )
    assert _counts(study) == [("vehicle", 10, 100), ("cream", 20, 100)]
    assert study.extraction is not None
    assert "assumed ICC 0.05" in study.extraction.notes["clear"]

    # A cluster size below one is no size at all: nothing to adjust with.
    study = _extract(
        {"kind": "cluster", "mean_cluster_size": 0, "icc": None},
        {"arms": _arms(("vehicle", 20, 200), ("cream", 40, 200))},
    )
    assert study.outcomes == {}
    assert study.reported_without_data["clear"].reason == "unusable-design"


def _estimate(measure: str, value: float, ci: tuple[float, float]) -> dict[str, Any]:
    return {
        "treatment": "cream",
        "new_treatment_name": "",
        "versus": "vehicle",
        "versus_new_treatment_name": "",
        "measure": measure,
        "value": value,
        "ci_lower": ci[0],
        "ci_upper": ci[1],
        "standard_error": None,
    }


def _contrast(study: IncludedStudy) -> tuple[str, str, float, float]:
    data = study.outcomes["clear"]
    assert isinstance(data, ContrastData)
    [contrast] = data.contrasts
    return data.baseline.treatment, contrast.treatment, contrast.estimate, contrast.standard_error


def test_a_cluster_trial_with_only_a_cluster_adjusted_estimate_is_pooled() -> None:
    study = _extract(
        {"kind": "cluster", "mean_cluster_size": None, "icc": None},
        {"arms": [], "estimate": _estimate("odds_ratio", 2.0, (1.2, 3.4))},
    )

    log_se = (math.log(3.4) - math.log(1.2)) / 3.92
    assert _contrast(study) == pytest.approx(("vehicle", "cream", math.log(2.0), log_se))
    assert study.extraction is not None
    assert study.extraction.notes["clear"] == (
        "Cluster-adjusted estimate used: odds ratio 2 (95% CI 1.2 to 3.4)."
    )


def test_a_crossover_trial_uses_its_paired_estimate_over_its_first_period_data() -> None:
    study = _extract(
        {"kind": "crossover", "mean_cluster_size": None, "icc": None},
        {
            "arms": _arms(("vehicle", 12, 60), ("cream", 30, 60)),
            "first_period_arms": _arms(("vehicle", 5, 30), ("cream", 14, 30)),
            "estimate": _estimate("odds_ratio", 4.1, (1.9, 8.8)),
        },
    )

    assert _contrast(study)[:3] == pytest.approx(("vehicle", "cream", math.log(4.1)))
    assert study.design == "crossover"


def test_a_usable_paired_estimate_is_not_lost_to_impossible_arm_counts() -> None:
    # A crossover's all-period arms are never pooled; a bad count there must not cost
    # the paired estimate that is.
    study = _extract(
        {"kind": "crossover", "mean_cluster_size": None, "icc": None},
        {
            "arms": _arms(("vehicle", 70, 60), ("cream", 30, 60)),
            "estimate": _estimate("odds_ratio", 4.1, (1.9, 8.8)),
        },
    )

    assert _contrast(study)[:3] == pytest.approx(("vehicle", "cream", math.log(4.1)))


def test_an_estimate_the_outcome_cannot_take_is_listed_not_lost() -> None:
    study = _extract(
        {"kind": "cluster", "mean_cluster_size": 30, "icc": None},
        {"arms": [], "estimate": _estimate("other", 1.8, (1.1, 2.9))},
    )

    assert study.outcomes == {}
    detail = study.reported_without_data["clear"].detail
    assert "cluster-adjusted estimate can't be used" in detail
    assert "not an odds ratio" in detail


def test_an_unknown_design_includes_nothing() -> None:
    with pytest.raises(LlmError, match="design"):
        _extract(
            {"kind": "factorial", "mean_cluster_size": None, "icc": None},
            {"arms": _arms(("vehicle", 20, 100), ("cream", 40, 100))},
        )


def test_a_bad_count_on_an_arm_outside_the_network_does_not_cost_the_outcome() -> None:
    study = _extract(
        {"kind": "parallel", "mean_cluster_size": None, "icc": None},
        {
            "arms": [
                *_arms(("vehicle", 20, 100), ("cream", 40, 100)),
                {"arm": "Other", "treatment": "not_in_network", "events": 5, "total": 0},
            ]
        },
    )

    assert _counts(study) == [("vehicle", 20, 100), ("cream", 40, 100)]
    assert study.design == "parallel"
