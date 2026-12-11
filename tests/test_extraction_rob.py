"""RoB 2 from the extraction call (#19, ADR-0012): a judgement the model gets wrong is left
out, so the Outcome counts as not yet assessed, and the study's data still enters."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from meta_project import extraction
from meta_project.evidence import EvidenceStore, ScreenedRecord
from meta_project.llm import LlmReply, LlmRequest
from meta_project.retrieval import SourceText

DEFINITION = """\
id: lma
title: Test
condition: Test condition
framework: frequentist
model: {effects: common}
reference_treatment: placebo
treatments:
  - {id: placebo, name: Placebo}
  - {id: alfa, name: Alfadrug}
outcomes:
  - {id: response, name: Response, kind: binary, effect_measure: OR, better: higher}
  - {id: sae, name: Serious adverse events, kind: binary, effect_measure: OR, better: lower}
"""
DOMAINS = {
    "randomisation": {"level": "low", "support": "Computer randomisation."},
    "deviations_from_intended_interventions": {"level": "low", "support": "Double blind."},
    "missing_outcome_data": {"level": "high", "support": "40% lost to follow-up."},
    "measurement_of_the_outcome": {"level": "low", "support": "Blinded assessors."},
    "selection_of_the_reported_result": {"level": "low", "support": "As registered."},
}
GOOD = {"overall": "high", "overall_support": "Missing outcome data.", "domains": DOMAINS}
ARMS = [
    {"arm": "Placebo", "treatment": "placebo", "events": 5, "total": 50},
    {"arm": "Alfadrug", "treatment": "alfa", "events": 9, "total": 50},
]


class OneReply:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def complete_json(self, request: LlmRequest) -> LlmReply:
        return LlmReply(self.data, request.model)


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(None, id="missing"),
        pytest.param({**GOOD, "overall": "unclear"}, id="not-a-rob-2-level"),
        pytest.param(
            {**GOOD, "domains": {"randomisation": DOMAINS["randomisation"]}}, id="partial"
        ),
        pytest.param({**GOOD, "overall": "low"}, id="low-overall-with-a-high-domain"),
    ],
)
def test_an_unusable_rob_2_answer_leaves_only_that_outcome_unassessed(
    tmp_path: Path, bad: dict[str, Any] | None
) -> None:
    (tmp_path / "lma").mkdir()
    (tmp_path / "lma" / "living-meta-analysis.yaml").write_text(DEFINITION)
    definition = EvidenceStore(tmp_path).load("lma").definition
    as_reported = {"first_period_arms": None, "estimate": None}
    response = {"outcome": "response", "arms": ARMS, "rob2": GOOD} | as_reported
    sae = {"outcome": "sae", "arms": ARMS} | as_reported | ({} if bad is None else {"rob2": bad})
    parallel = {"kind": "parallel", "mean_cluster_size": None, "icc": None}
    record = ScreenedRecord("pubmed:1", "pubmed", "A trial", date(2026, 12, 1), "1", None, ())

    study = extraction.extract(
        record,
        SourceText("abstract", "pubmed:1", "Abstract."),
        definition,
        OneReply(
            {
                "study_label": "T1",
                "age_group": "adults",
                "ages": None,
                "design": parallel,
                "outcomes": [response, sae],
                "reported_without_numbers": [],
                "unmapped_arms": [],
            }
        ),
        date(2026, 12, 4),
    ).study

    assert set(study.outcomes) == {"response", "sae"}
    assert set(study.rob2) == {"response"}
    assert study.rob2["response"].domains["missing_outcome_data"] == "high"
