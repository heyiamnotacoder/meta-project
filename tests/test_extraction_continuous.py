"""Continuous Outcomes in the daily extraction (#48).

Contained tests of `extraction.extract` with a scripted model answer that must fit the
output schema the request carries: a continuous Outcome enters with mean, SD and n per
arm; an SD the source gives only as a standard error or a 95% confidence interval is
derived by the Cochrane Handbook formulas and said so; numbers that give no usable SD
leave the Outcome "data not extractable"; and continuous data the source may define
differently is kept apart as means, and offered for `/map` only to continuous Outcomes.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from meta_project import escalations
from meta_project.evidence import (
    ArmCount,
    ArmMean,
    ContrastData,
    EvidenceStore,
    IncludedStudy,
    Resolution,
    ScreenedRecord,
)
from meta_project.extraction import Extraction, extract
from meta_project.llm import LlmReply, LlmRequest
from meta_project.retrieval import SourceText

LMA = "lma"
DEFINITION_YAML = f"""\
id: {LMA}
title: Test
condition: Test condition
framework: frequentist
model:
  effects: common
reference_treatment: vehicle
treatments:
  - id: vehicle
    name: Vehicle
  - id: cream
    name: Cream 1%
outcomes:
  - id: clear
    name: Clear skin
    kind: binary
    effect_measure: OR
    better: higher
  - id: itch
    name: Itch NRS, change from baseline at week 16
    kind: continuous
    effect_measure: MD
    better: lower
  - id: qol
    name: Quality of life at week 16, any validated scale
    kind: continuous
    effect_measure: SMD
    better: lower
eligibility_rule: Any topical drug vs vehicle.
search:
  seed_last_search: 2026-10-01
  queries:
    pubmed: test
"""
RECORD = ScreenedRecord(
    id="pubmed:1",
    source="pubmed",
    title="A trial",
    entry_date=date(2026, 11, 1),
    pmid="1",
    doi=None,
    registry_ids=(),
)
PARALLEL = {"kind": "parallel", "mean_cluster_size": None, "icc": None}
ROB2 = {
    "overall": "low",
    "overall_support": "Every domain is low.",
    "domains": {
        d: {"level": "low", "support": "As reported."}
        for d in (
            "randomisation",
            "deviations_from_intended_interventions",
            "missing_outcome_data",
            "measurement_of_the_outcome",
            "selection_of_the_reported_result",
        )
    },
}


@pytest.fixture
def store(tmp_path: Path) -> EvidenceStore:
    folder = tmp_path / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(DEFINITION_YAML, encoding="utf-8")
    return EvidenceStore(tmp_path)


@dataclass
class SchemaCheckedModel:
    """Answers with `answer`, which must fit the request's output schema, as the API's
    structured outputs would guarantee."""

    answer: Mapping[str, Any]

    def complete_json(self, request: LlmRequest) -> LlmReply:
        jsonschema.validate(self.answer, request.output_schema)
        return LlmReply(self.answer, request.model)


def _mean_arm(
    treatment: str,
    mean: float,
    total: int,
    *,
    sd: float | None = None,
    se: float | None = None,
    ci: tuple[float, float] | None = None,
    arm: str | None = None,
) -> dict[str, Any]:
    return {
        "arm": arm or treatment,
        "treatment": treatment,
        "new_treatment_name": "",
        "mean": mean,
        "sd": sd,
        "se": se,
        "ci_lower": None if ci is None else ci[0],
        "ci_upper": None if ci is None else ci[1],
        "total": total,
    }


CONTINUOUS = {"itch", "qol"}


def _outcome(
    outcome: str,
    arms: list[dict[str, Any]],
    score: str = "change_from_baseline",
    score_differs: bool = False,
) -> dict[str, Any]:
    """A scripted Outcome; a continuous one says which score its numbers are, and whether
    the Outcome's definition asks for the other one."""
    return {
        "outcome": outcome,
        "arms": arms,
        "first_period_arms": None,
        "estimate": None,
        "rob2": ROB2,
        **({"score": score, "score_differs": score_differs} if outcome in CONTINUOUS else {}),
    }


def _extract(
    store: EvidenceStore,
    outcomes: list[dict[str, Any]],
    *,
    design: Mapping[str, Any] = PARALLEL,
    mismatches: list[dict[str, Any]] | None = None,
) -> Extraction:
    answer = {
        "study_label": "TRIAL-1",
        "age_group": "adults",
        "ages": None,
        "design": dict(design),
        "outcomes": outcomes,
        "outcome_mismatches": mismatches or [],
        "reported_without_numbers": [],
        "unmapped_arms": [],
    }
    source = SourceText("abstract", "pubmed:1", "Abstract.")
    definition = store.load(LMA).definition
    return extract(RECORD, source, definition, SchemaCheckedModel(answer), date(2026, 12, 5))


def _means(study: IncludedStudy, outcome: str) -> list[ArmMean]:
    arms = study.outcomes[outcome]
    assert not isinstance(arms, ContrastData)
    assert all(isinstance(a, ArmMean) for a in arms)
    return [a for a in arms if isinstance(a, ArmMean)]


def test_a_continuous_outcome_enters_with_mean_sd_and_n_beside_a_binary_one(
    store: EvidenceStore,
) -> None:
    study = _extract(
        store,
        [
            _outcome(
                "clear",
                [
                    {"arm": t, "treatment": t, "new_treatment_name": "", "events": e, "total": n}
                    for t, e, n in (("vehicle", 10, 98), ("cream", 30, 101))
                ],
            ),
            _outcome(
                "itch",
                [_mean_arm("vehicle", -1.2, 98, sd=2.5), _mean_arm("cream", -3.4, 101, sd=2.7)],
            ),
        ],
    ).study

    assert study.outcomes["itch"] == (
        ArmMean("vehicle", -1.2, 2.5, 98),
        ArmMean("cream", -3.4, 2.7, 101),
    )
    clear = study.outcomes["clear"]
    assert not isinstance(clear, ContrastData)
    assert all(isinstance(a, ArmCount) for a in clear)
    assert set(study.rob2) == {"clear", "itch"}
    assert study.extraction is not None and "itch" not in study.extraction.notes

    # It goes through the evidence store as a continuous Outcome's data.
    store.write_study(LMA, study)
    [stored] = store.load(LMA).studies
    assert stored.outcomes == study.outcomes


T_975_24 = 2.0638985616280205
"""The t distribution's 97.5% point with 24 degrees of freedom."""


@pytest.mark.parametrize(
    ("given", "total", "sd", "said"),
    [
        ({"se": 0.25}, 100, 2.5, "SD derived from the standard error for cream"),
        # 60 or more participants: SD = sqrt(n) * width / 3.92.
        ({"ci": (9.02, 10.98)}, 100, 5.0, "SD derived from the 95% CI of the mean for cream"),
        # Fewer: the t distribution's quantile replaces 1.96.
        ({"ci": (10 - T_975_24 * 4 / 5, 10 + T_975_24 * 4 / 5)}, 25, 4.0, "95% CI"),
    ],
)
def test_an_sd_is_derived_from_a_standard_error_or_a_confidence_interval_and_said_so(
    store: EvidenceStore, given: dict[str, Any], total: int, sd: float, said: str
) -> None:
    study = _extract(
        store,
        [
            _outcome(
                "itch",
                [_mean_arm("vehicle", 12, 100, sd=5), _mean_arm("cream", 10, total, **given)],
            )
        ],
    ).study

    vehicle, cream = _means(study, "itch")
    assert vehicle.sd == 5
    assert cream.sd == pytest.approx(sd, rel=1e-6)
    assert study.extraction is not None
    assert said in study.extraction.notes["itch"]
    assert "Cochrane Handbook 6.5.2.2" in study.extraction.notes["itch"]


@pytest.mark.parametrize(
    "bad_arm",
    [
        _mean_arm("cream", 10, 100),  # no SD, SE or interval: a median and IQR, say
        _mean_arm("cream", 10, 100, sd=0),
        _mean_arm("cream", 10, 1, sd=3),
        _mean_arm("cream", 10, 100, ci=(11, 9)),
        _mean_arm("cream", 10, 100, ci=(10.5, 12)),  # an interval that misses its mean
        _mean_arm("cream", math.inf, 100, sd=3),
    ],
)
def test_numbers_that_give_no_usable_sd_leave_the_outcome_not_extractable(
    store: EvidenceStore, bad_arm: dict[str, Any]
) -> None:
    study = _extract(
        store, [_outcome("itch", [_mean_arm("vehicle", 12, 100, sd=5), bad_arm])]
    ).study

    assert "itch" not in study.outcomes
    assert study.reported_without_data["itch"].reason == "data-not-extractable"


def test_continuous_data_defined_differently_is_kept_apart_as_means_for_the_maintainer(
    store: EvidenceStore,
) -> None:
    # Another itch scale than the one the MD Outcome names; two cream arms combine.
    flagged = {
        "outcome": "itch",
        "reported_as": "Itch VAS (0-100 mm), change from baseline at week 16",
        "why": "Another scale than the Itch NRS the Outcome names.",
        "arms": [
            _mean_arm("vehicle", 6.1, 50, sd=2.0),
            _mean_arm("cream", 4.0, 40, sd=2.0, arm="Cream am"),
            _mean_arm("cream", 5.0, 60, sd=2.0, arm="Cream pm"),
        ],
    }

    extraction = _extract(store, [], mismatches=[flagged])

    assert "itch" not in extraction.study.outcomes
    [mismatch] = extraction.mismatches
    vehicle, cream = mismatch.arms
    assert vehicle == ArmMean("vehicle", 6.1, 2.0, 50)
    assert isinstance(cream, ArmMean)
    assert (cream.treatment, cream.total) == ("cream", 100)
    assert cream.mean == pytest.approx(4.6)

    # The Maintainer is offered only the other continuous Outcome to map it to, and sees
    # the means; the Escalation file keeps them as means.
    state = store.load(LMA)
    [raised] = escalations.from_extraction(
        RECORD, extraction.study, extraction.mismatches, state, date(2026, 12, 5)
    )
    assert raised.map_targets == ("qol",)
    assert "Vehicle mean 6.1 (SD 2, n 50)" in raised.evidence_seen
    combined = "on one Treatment combined (means and SDs by the Cochrane Handbook formula)"
    assert combined in raised.evidence_seen, "the issue says the numbers are not as reported"
    store.add_escalations(LMA, [raised])
    [stored] = store.load(LMA).escalations
    assert stored.mismatches == raised.mismatches

    # Mapped to qol, the means go there with that note in the study's provenance.
    decided = replace(
        stored,
        resolution=Resolution(
            decision="map",
            target="qol",
            decided_by="maintainer",
            decided_on=date(2026, 12, 6),
            source="issue comment",
            recorded_on=date(2026, 12, 6),
        ),
    )
    store.update_escalation(LMA, decided)
    placed = escalations.with_maintainer_decisions(extraction.study, store.load(LMA))
    assert placed.outcomes["qol"] == mismatch.arms
    assert placed.extraction is not None
    assert combined in placed.extraction.notes["qol"]


def test_an_md_outcome_pools_the_other_score_type_and_says_so(store: EvidenceStore) -> None:
    # The Outcome is a change from baseline; the trial gives follow-up scores only. An MD
    # may pool both (Cochrane Handbook 10.5.2), as the Maintainer chose.
    study = _extract(
        store,
        [
            _outcome(
                "itch",
                [_mean_arm("vehicle", 6.1, 50, sd=2.0), _mean_arm("cream", 4.2, 50, sd=2.1)],
                score="follow_up",
                score_differs=True,
            )
        ],
    ).study

    assert study.outcomes["itch"] == (
        ArmMean("vehicle", 6.1, 2.0, 50),
        ArmMean("cream", 4.2, 2.1, 50),
    )
    assert study.extraction is not None
    assert study.extraction.notes["itch"] == (
        "Follow-up scores pooled with change-from-baseline scores, as an MD may "
        "(Cochrane Handbook 10.5.2)."
    )


def test_an_smd_outcome_never_mixes_score_types_so_the_maintainer_decides(
    store: EvidenceStore,
) -> None:
    extraction = _extract(
        store,
        [
            _outcome(
                "qol",
                [_mean_arm("vehicle", 6.1, 50, sd=2.0), _mean_arm("cream", 4.2, 50, sd=2.1)],
                score="change_from_baseline",
                score_differs=True,
            )
        ],
    )

    assert "qol" not in extraction.study.outcomes
    [mismatch] = extraction.mismatches
    assert mismatch.outcome == "qol"
    assert mismatch.reported_as == "change-from-baseline scores"
    assert "Cochrane Handbook 10.5.2" in mismatch.why
    assert [a.total for a in mismatch.arms] == [50, 50]


def test_an_smd_outcome_of_the_other_score_type_is_never_lost(store: EvidenceStore) -> None:
    # A crossover's first-period data still reaches the Maintainer ...
    crossover = _outcome(
        "qol",
        [_mean_arm("vehicle", 6.0, 40, sd=2.0), _mean_arm("cream", 4.0, 40, sd=2.0)],
        score="follow_up",
        score_differs=True,
    )
    crossover["first_period_arms"] = [
        _mean_arm("vehicle", 6.2, 20, sd=2.0),
        _mean_arm("cream", 4.1, 20, sd=2.0),
    ]
    extraction = _extract(
        store, [crossover], design={"kind": "crossover", "mean_cluster_size": None, "icc": None}
    )
    [mismatch] = extraction.mismatches
    assert [a.total for a in mismatch.arms] == [20, 20]
    assert mismatch.note == "First-period data used."

    # ... and numbers that can't be used are listed as such, like any other Outcome's.
    unusable = _outcome(
        "qol",
        [_mean_arm("vehicle", 6.0, 40), _mean_arm("cream", 4.0, 40, sd=2.0)],
        score="follow_up",
        score_differs=True,
    )
    extraction = _extract(store, [unusable])
    assert extraction.mismatches == ()
    assert extraction.study.reported_without_data["qol"].reason == "data-not-extractable"
