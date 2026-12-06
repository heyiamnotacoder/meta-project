"""How one extraction answer becomes an Included Study under the design rules (#16).

Contained tests of `extraction.extract` with a scripted model answer: the design the
model reports decides which rule applies, a value outside its range counts as not
reported rather than losing the study, and what a rule did is kept with the study.
"""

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
                "paired_estimate": False,
                "cluster_adjusted_estimate": False,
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


def test_an_outcome_with_only_a_cluster_adjusted_estimate_is_listed_not_lost() -> None:
    study = _extract(
        {"kind": "cluster", "mean_cluster_size": 30, "icc": None},
        {"arms": [], "cluster_adjusted_estimate": True},
    )

    assert study.outcomes == {}
    assert "cluster-adjusted" in study.reported_without_data["clear"].detail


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
