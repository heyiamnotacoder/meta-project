"""Age groups (#121): a Living Meta-analysis that analyses one age group leaves trials of
the other included but not pooled.

The protocol of the systemic pilot analyses trials in adults (including mixed trials of
mostly adults) apart from trials in children, as its Seed does, and the Maintainer chose
to leave trials in children out of its adult network. Checked from the evidence store to
the schema-checked site snapshot, because what the reader sees is the behaviour.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from meta_project import extraction
from meta_project.evidence import (
    EvidenceError,
    EvidenceStore,
    FrequentistAnalysis,
    IncludedStudy,
    LivingMetaAnalysisDefinition,
    Outcome,
    ScreenedRecord,
    Treatment,
)
from meta_project.llm import LlmError, LlmReply, LlmRequest
from meta_project.pipeline import build_site_data
from meta_project.retrieval import SourceText

LMA = "ages"

DEFINITION = f"""\
id: {LMA}
title: Age group test
condition: Test condition
framework: frequentist
model:
  effects: random
reference_treatment: placebo
treatments:
  - {{id: placebo, name: Placebo}}
  - {{id: alfa, name: Alfadrug}}
  - {{id: beta, name: Betadrug}}
outcomes:
  - {{id: response, name: Response, kind: binary, effect_measure: OR, better: higher}}
  - {{id: sae, name: Serious adverse events, kind: binary, effect_measure: OR, better: lower}}
"""

ADULTS = "analysed_age_group: adults\n"

Arms = list[tuple[str, int, int]]
TRIALS: dict[str, Arms] = {
    "seed-1": [("placebo", 10, 100), ("alfa", 25, 100)],
    "seed-2": [("placebo", 12, 90), ("beta", 20, 95)],
    "mixed": [("placebo", 9, 80), ("alfa", 19, 80)],
}
"""Two Seed trials with no recorded age group, and a mixed trial of mostly adults."""
CHILDREN: Arms = [("placebo", 5, 60), ("alfa", 40, 60)]


def _write(root: Path, definition: str, studies: dict[str, dict[str, Any]]) -> Path:
    """An evidence store with one Living Meta-analysis. Each study gives its arms (the same
    for both Outcomes) and, optionally, its `age_group` and `ages`."""
    folder = root / LMA
    (folder / "studies").mkdir(parents=True)
    (folder / "living-meta-analysis.yaml").write_text(definition, encoding="utf-8")
    for study_id, study in studies.items():
        lines = [f"id: {study_id}", f"label: Trial {study_id}"]
        lines += [f"{key}: {study[key]}" for key in ("age_group", "ages") if key in study]
        lines.append("outcomes:")
        for outcome in study.get("outcomes", ("response", "sae")):
            lines.append(f"  {outcome}:")
            lines += [
                f"    - {{treatment: {t}, events: {e}, total: {n}}}" for t, e, n in study["arms"]
            ]
        if "not_extractable" in study:
            lines += ["not_extractable:", f"  sae: {study['not_extractable']}"]
        (folder / "studies" / f"{study_id}.yaml").write_text("\n".join(lines) + "\n")
    return root


def _studies(children: bool) -> dict[str, dict[str, Any]]:
    studies: dict[str, dict[str, Any]] = {k: {"arms": v} for k, v in TRIALS.items()}
    studies["mixed"] |= {"age_group": "adults", "ages": "12 years and older"}
    if children:
        studies["peds"] = {"arms": CHILDREN, "age_group": "children", "ages": "6 to 11 years"}
    return studies


def _outcomes(evidence_root: Path) -> dict[str, dict[str, Any]]:
    """Build the site snapshot (schema-checked on write) and return its Outcomes by id."""
    out = build_site_data(evidence_root, evidence_root.parent / f"{evidence_root.name}-site")
    [analysis] = json.loads(out.read_text())["livingMetaAnalyses"]
    return {o["id"]: o for o in analysis["outcomes"]}


def _estimates(outcome: dict[str, Any]) -> dict[str, tuple[float, float, float]]:
    return {
        e["treatment"]["id"]: (e["estimate"], e["lower"], e["upper"]) for e in outcome["estimates"]
    }


def test_a_trial_in_children_is_listed_but_not_pooled_in_an_adult_network(
    tmp_path: Path,
) -> None:
    without = _outcomes(_write(tmp_path / "without", DEFINITION + ADULTS, _studies(False)))
    with_children = _outcomes(_write(tmp_path / "with", DEFINITION + ADULTS, _studies(True)))

    for outcome_id in ("response", "sae"):
        outcome = with_children[outcome_id]
        assert outcome["notPooled"] == [
            {
                "study": {"id": "peds", "label": "Trial peds"},
                "reason": "other-age-group",
                "reasonLabel": "Not in this network's age group",
                "detail": "A trial in children (6 to 11 years); this network analyses adults.",
            }
        ]
        # The mixed trial of mostly adults and the Seed trials are pooled as before.
        assert outcome["studyCount"] == 3
        assert _estimates(outcome) == _estimates(without[outcome_id])


def test_a_trial_in_children_without_usable_data_is_listed_for_its_age_group(
    tmp_path: Path,
) -> None:
    studies = _studies(True)
    studies["peds"] |= {"outcomes": ("response",), "not_extractable": "Only a p-value."}
    outcomes = _outcomes(_write(tmp_path / "evidence", DEFINITION + ADULTS, studies))

    assert [(e["study"]["id"], e["reason"]) for e in outcomes["sae"]["notPooled"]] == [
        ("peds", "other-age-group")
    ]


def test_every_trial_is_pooled_when_the_definition_names_no_age_group(tmp_path: Path) -> None:
    outcomes = _outcomes(_write(tmp_path / "evidence", DEFINITION, _studies(True)))

    assert outcomes["response"]["studyCount"] == 4
    assert outcomes["response"]["notPooled"] == []


def test_a_network_of_children_leaves_out_the_adult_trials_and_keeps_the_unrecorded_ones(
    tmp_path: Path,
) -> None:
    definition = DEFINITION + "analysed_age_group: children\n"
    outcomes = _outcomes(_write(tmp_path / "evidence", definition, _studies(True)))

    response = outcomes["response"]
    assert [(e["study"]["id"], e["detail"]) for e in response["notPooled"]] == [
        ("mixed", "A trial in adults (12 years and older); this network analyses children.")
    ]
    assert response["studyCount"] == 3


@pytest.mark.parametrize(
    ("definition", "study"),
    [
        pytest.param(DEFINITION + "analysed_age_group: teenagers\n", {}, id="unknown analysed"),
        pytest.param(DEFINITION, {"age_group": "elderly"}, id="unknown study age group"),
        pytest.param(DEFINITION, {"ages": "6 to 11 years"}, id="ages without an age group"),
    ],
)
def test_an_unknown_age_group_is_refused(
    tmp_path: Path, definition: str, study: dict[str, Any]
) -> None:
    _write(tmp_path, definition, {"s": {"arms": TRIALS["seed-1"], **study}})

    with pytest.raises(EvidenceError):
        EvidenceStore(tmp_path).load(LMA)


# Extraction: the model says which age group a trial is in (Seam 1, scripted model)

NETWORK = LivingMetaAnalysisDefinition(
    id="lma",
    title="Test network",
    condition="Test condition",
    analysis=FrequentistAnalysis(effects="common"),
    reference_treatment="placebo",
    treatments=(Treatment("placebo", "Placebo"), Treatment("alfa", "Alfadrug")),
    outcomes=(Outcome("response", "Response", "binary", "OR", "higher"),),
)
RECORD = ScreenedRecord("pubmed:7", "pubmed", "A trial", date(2026, 12, 1), "7", None, ())
SOURCE = SourceText("abstract", "pubmed:7", "Children aged 6 to 11 years were randomised.")


@dataclass
class ScriptedModel:
    answer: Mapping[str, Any]

    def complete_json(self, request: LlmRequest) -> LlmReply:
        return LlmReply(self.answer, request.model)


def _extract(ages: Mapping[str, Any], prompt_set: str = "extraction-10") -> IncludedStudy:
    answer = {
        "study_label": "PEDS-7",
        "design": {"kind": "parallel", "mean_cluster_size": None, "icc": None},
        **ages,
        "outcomes": [],
        "outcome_mismatches": [],
        "reported_without_numbers": [],
        "unmapped_arms": [],
    }
    return extraction.extract(
        RECORD,
        SOURCE,
        NETWORK,
        ScriptedModel(answer),
        date(2026, 12, 11),
        prompt_set=extraction.PROMPT_SETS.get(prompt_set),
    ).study


def test_the_live_extraction_asks_for_the_age_group_and_the_ages_as_stated() -> None:
    request = extraction.LIVE_PROMPT_SET.request(RECORD, SOURCE, NETWORK)

    assert request.output_schema["properties"]["age_group"]["enum"] == ["adults", "children"]
    assert {"age_group", "ages"} <= set(request.output_schema["required"])
    assert 'age_group: who the trial enrolled, by age. "children" when every' in request.system
    study = _extract({"age_group": "children", "ages": "6 to 11 years"})
    assert (study.age_group, study.ages) == ("children", "6 to 11 years")


def test_an_answer_without_an_age_group_records_none() -> None:
    study = _extract({}, prompt_set="extraction-9")

    assert (study.age_group, study.ages) == (None, None)


def test_an_unknown_age_group_from_the_model_is_refused() -> None:
    with pytest.raises(LlmError):
        _extract({"age_group": "teenagers", "ages": None})
