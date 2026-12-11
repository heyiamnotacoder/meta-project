"""The Benchmark's Dummy Studies: each runs through Seam 1 (with scripted models here, the
real ones by hand) and is scored against its known correct outcome (ticket #21)."""

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema

from meta_project import extraction, pipeline, screening
from meta_project.benchmark import (
    DECISION_RULES,
    DUMMY_STUDIES,
    AnalysedWithArms,
    AnalysedWithEstimate,
    DummySource,
    DummyStudy,
    HeldForHuman,
    NetmetaSuite,
    PendingSuite,
    build_benchmark_site_data,
    rule_coverage,
    run_benchmark,
    run_dummy_studies,
    write_benchmark_run_report,
)
from meta_project.llm import LlmRefusalError, LlmReply, LlmRequest

REPO = Path(__file__).resolve().parent.parent
VERSION = screening.SCREENING_VERSION
NOT_IN_NETWORK = extraction.NOT_IN_NETWORK


@dataclass
class ScriptedLlm:
    """Scripted eligibility answers and extractions keyed by record id. Triage always
    passes. A `refuse` answer is the model declining, which screening turns into
    `uncertain`. Any other request (the Update Note) gets an answer it can't use."""

    eligibility: Mapping[str, str] = field(default_factory=dict)
    extractions: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if self.eligibility.get(request.subject) == "refuse":
            raise LlmRefusalError(f"declined {request.subject}")
        if "outcomes" in request.output_schema["required"]:
            return LlmReply(data=self.extractions.get(request.subject, {}), model=request.model)
        if request.model == VERSION.triage_model:
            data: Mapping[str, Any] = {"decision": "pass", "reason": "Could be an RCT."}
        else:
            decision = self.eligibility.get(request.subject, "include")
            data = {
                "decision": decision,
                "exclusion_category": "wrong_population" if decision == "exclude" else "none",
                "reason": f"Scripted {decision}.",
            }
        return LlmReply(data=data, model=request.model)


def _study(study_id: str) -> DummyStudy:
    return DummyStudy(
        id=study_id,
        rule="uncertain-eligibility",
        summary="A borderline population.",
        title=f"Trial {study_id}",
        abstract="Adults and adolescents with mild-to-moderate atopic dermatitis.",
        expected=HeldForHuman("uncertain_eligibility"),
    )


ScriptedArm = tuple[str, str, int, int]
"""(name in the source, Treatment, events, total). A Treatment `new:<name>` is an eligible
drug new to the network, named at the network's level of detail."""


def _extracted(
    design: str,
    arms: list[ScriptedArm],
    outcome: str = "easi-75",
    without_numbers: Mapping[str, str] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """A scripted extraction of one Outcome, with any other fields of it (first-period
    arms, a paired estimate), and Outcomes reported without numbers, with why."""
    return {
        "study_label": "SCRIPTED",
        "age_group": "adults",
        "ages": None,
        "design": {"kind": design, "mean_cluster_size": None, "icc": None},
        "outcomes": [
            {
                "outcome": outcome,
                "arms": [_arm(*arm) for arm in arms],
                "first_period_arms": None,
                "estimate": None,
                **fields,
            }
        ],
        "reported_without_numbers": [
            {"outcome": o, "why": why} for o, why in (without_numbers or {}).items()
        ],
        "unmapped_arms": [a[0] for a in arms if a[1] == NOT_IN_NETWORK],
    }


def _arm(name: str, treatment: str, events: int, total: int) -> dict[str, Any]:
    new = treatment.startswith("new:")
    return {
        "arm": name,
        "treatment": "new_treatment" if new else treatment,
        "new_treatment_name": treatment.removeprefix("new:") if new else "",
        "events": events,
        "total": total,
    }


def _digest(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_each_dummy_study_runs_through_seam_1_and_is_scored_against_its_known_outcome() -> None:
    before = _digest(REPO / "evidence"), _digest(REPO / "benchmark")
    llm = ScriptedLlm(
        {"dummy:held": "uncertain", "dummy:let-through": "include", "dummy:refused": "refuse"}
    )
    studies = (_study("held"), _study("let-through"), _study("refused"))

    held, let_through, refused = (r.observation for r in run_dummy_studies(studies, llm))

    assert (held.passed, held.observed) == (True, "held: uncertain_eligibility")
    assert (let_through.passed, let_through.observed) == (False, "not held (include)")
    assert let_through.detail == "Scripted include."
    # Screening holds a record the model won't judge, but that is no pass for the model.
    assert (refused.passed, refused.observed) == (False, "no usable model answer")
    # Dummy Studies run in a scratch copy: nothing real, not even the template, changes.
    assert (_digest(REPO / "evidence"), _digest(REPO / "benchmark")) == before


PAIRED_ODDS_RATIO = {
    "treatment": "dupilumab-300-q2w",
    "new_treatment_name": "",
    "versus": "placebo",
    "versus_new_treatment_name": "",
    "measure": "odds_ratio",
    "value": 4.1,
    "ci_lower": 1.9,
    "ci_upper": 8.8,
    "standard_error": None,
}
PAIRED_LOG_SE = (math.log(8.8) - math.log(1.9)) / 3.92


def test_a_design_rule_dummy_study_is_scored_on_what_its_data_becomes() -> None:
    source = DummySource("abstract", "Placebo, dupilumab alone, dupilumab + TCS, NB-UVB...")
    multi_arm = DummyStudy(
        id="multi-arm",
        rule="multi-arm",
        summary="Two arms on one Treatment, one outside the network.",
        title="Trial multi-arm",
        abstract="Adults with moderate-to-severe atopic dermatitis, four arms.",
        source=source,
        expected=AnalysedWithArms(
            "easi-75", (("placebo", 20, 150), ("dupilumab-300-q2w", 126, 300))
        ),
    )
    paired_only = DummyStudy(
        id="paired-only",
        rule="crossover",
        summary="A crossover giving only a within-patient odds ratio.",
        title="Trial paired-only",
        abstract="Adults with moderate-to-severe atopic dermatitis, crossover.",
        source=source,
        expected=AnalysedWithEstimate(
            "easi-75", "dupilumab-300-q2w", "placebo", math.log(4.1), PAIRED_LOG_SE
        ),
    )
    dupilumab, plus_tcs, uvb = (
        ("Dupilumab", "dupilumab-300-q2w", 54, 150),
        ("Dupilumab + TCS", "dupilumab-300-q2w", 72, 150),
        ("NB-UVB", NOT_IN_NETWORK, 30, 148),
    )
    placebo = ("Placebo", "placebo", 20, 150)
    right = ScriptedLlm(
        extractions={
            "dummy:multi-arm": _extracted("parallel", [placebo, dupilumab, plus_tcs, uvb]),
            "dummy:paired-only": _extracted("crossover", [], estimate=PAIRED_ODDS_RATIO),
        }
    )
    # The model mistakes the add-on arm for a treatment outside the network.
    wrong = ScriptedLlm(
        extractions={
            "dummy:multi-arm": _extracted(
                "parallel",
                [placebo, dupilumab, (*plus_tcs[:1], NOT_IN_NETWORK, 72, 150), uvb],
            ),
            "dummy:paired-only": _extracted("parallel", [placebo, dupilumab]),
        }
    )

    combined, paired = (r.observation for r in run_dummy_studies((multi_arm, paired_only), right))
    one_arm, pooled = (r.observation for r in run_dummy_studies((multi_arm, paired_only), wrong))

    assert combined.passed, combined
    assert combined.observed == "easi-75: placebo 20/150, dupilumab-300-q2w 126/300"
    assert "arms on one Treatment combined" in combined.detail
    assert paired.passed, paired
    assert paired.observed == "easi-75: dupilumab-300-q2w vs placebo 1.41 (SE 0.391)"
    assert "Paired estimate used: odds ratio 4.1 (95% CI 1.9 to 8.8)" in paired.detail
    assert (one_arm.passed, one_arm.observed) == (
        False,
        "easi-75: placebo 20/150, dupilumab-300-q2w 54/150",
    )
    assert (pooled.passed, pooled.observed) == (
        False,
        "easi-75: placebo 20/150, dupilumab-300-q2w 54/150",
    )


def test_network_growth_dummy_studies_score_where_a_study_ends_up_in_the_network() -> None:
    studies = {s.id: s for s in DUMMY_STUDIES}
    placebo = ("Placebo", "placebo", 12, 150)
    right = {
        "partial-reporting-iga-only": _extracted(
            "parallel", [placebo, ("Upadacitinib", "upadacitinib-15", 61, 150)], "iga-0-1"
        ),
        "data-not-extractable-easi-p-value": _extracted(
            "parallel",
            [("Placebo", "placebo", 11, 120), ("Dupilumab", "dupilumab-300-q2w", 46, 120)],
            "iga-0-1",
            without_numbers={"easi-75": "Only a p-value is given."},
        ),
        "new-treatment-eligible-drug": _extracted(
            "parallel", [placebo, ("Zarvelimab", "new:Zarvelimab 200 mg every 4 weeks", 58, 140)]
        ),
        "not-connected-head-to-head": _extracted(
            "parallel",
            [
                ("Corvilimab", "new:Corvilimab 300 mg every 2 weeks", 84, 180),
                ("Taldecitinib", "new:Taldecitinib 30 mg daily", 97, 180),
            ],
        ),
        "registry-result-posted": _extracted(
            "parallel", [("Placebo", "placebo", 19, 132), ("Upa", "upadacitinib-15", 78, 134)]
        ),
        "registry-result-replaced-by-publication": _extracted(
            "parallel", [("Placebo", "placebo", 19, 132), ("Upa", "upadacitinib-15", 78, 134)]
        ),
    }
    run = [studies[i] for i in right]

    results = run_dummy_studies(
        run, ScriptedLlm(extractions={f"dummy:{i}": a for i, a in right.items()})
    )

    assert {r.study.id: r.observation.passed for r in results} == dict.fromkeys(right, True), [
        r.observation for r in results
    ]
    observed = {r.study.id: r.observation.observed for r in results}
    assert observed["new-treatment-eligible-drug"] == (
        "new Treatment: Zarvelimab 200 mg every 4 weeks"
    )
    # A model that makes up EASI-75 numbers for the trial that reports only IGA 0/1 fails.
    invented = _extracted("parallel", [placebo, ("Upadacitinib", "upadacitinib-15", 61, 150)])
    [wrong] = run_dummy_studies(
        [studies["partial-reporting-iga-only"]],
        ScriptedLlm(extractions={"dummy:partial-reporting-iga-only": invented}),
    )
    assert (wrong.observation.passed, wrong.observation.observed) == (
        False,
        "enters only: easi-75",
    )
    # A model that maps a new drug onto a Treatment already in the network fails, even though
    # the trial still happens not to connect.
    mapped = _extracted(
        "parallel",
        [
            ("Corvilimab", "new:Corvilimab 300 mg every 2 weeks", 84, 180),
            ("Taldecitinib", "upadacitinib-15", 97, 180),
        ],
    )
    [wrong] = run_dummy_studies(
        [studies["not-connected-head-to-head"]],
        ScriptedLlm(extractions={"dummy:not-connected-head-to-head": mapped}),
    )
    assert not wrong.observation.passed, wrong.observation


def test_escalation_and_update_check_dummy_studies_hold_or_mark_the_update() -> None:
    studies = {s.id: s for s in DUMMY_STUDIES}
    placebo, upa = ("Placebo", "placebo"), ("Upadacitinib", "upadacitinib-15")
    dupilumab = ("Dupilumab", "dupilumab-300-q2w")
    easi_50 = {
        "outcome": "easi-75",
        "reported_as": "EASI-50 at week 16",
        "why": "EASI-50 is a lower threshold than EASI-75.",
        "arms": [_arm(*placebo, 33, 110), _arm(*upa, 88, 110)],
    }
    right = {
        "outcome-mismatch-easi-50": {
            **_extracted("parallel", []),
            "outcomes": [],
            "outcome_mismatches": [easi_50],
        },
        "retraction-after-inclusion": _extracted(
            "parallel", [(*placebo, 14, 100), (*dupilumab, 45, 100)]
        ),
        "expression-of-concern-after-inclusion": _extracted(
            "parallel", [(*placebo, 15, 100), (*upa, 60, 100)]
        ),
        "conclusion-flip-dupilumab": _extracted(
            "parallel", [(*placebo, 20, 200), (*dupilumab, 45, 200)]
        ),
        "new-inconsistency-head-to-head": _extracted(
            "parallel", [(*dupilumab, 10, 300), (*upa, 200, 300)]
        ),
    }

    results = run_dummy_studies(
        [studies[i] for i in right],
        ScriptedLlm(extractions={f"dummy:{i}": answer for i, answer in right.items()}),
    )

    assert {r.study.id: r.observation.passed for r in results} == dict.fromkeys(right, True), [
        r.observation for r in results
    ]
    # A model that pools EASI-50 as if it were EASI-75 fails: the study is never held.
    pooled = _extracted("parallel", [(*placebo, 33, 110), (*upa, 88, 110)])
    [wrong] = run_dummy_studies(
        [studies["outcome-mismatch-easi-50"]],
        ScriptedLlm(extractions={"dummy:outcome-mismatch-easi-50": pooled}),
    )
    assert (wrong.observation.passed, wrong.observation.observed) == (False, "not held (include)")
    # A model that reads the flipping trial's numbers wrongly moves no conclusion: published,
    # but not marked, so it fails.
    misread = _extracted("parallel", [(*placebo, 20, 200), (*dupilumab, 25, 200)])
    [wrong] = run_dummy_studies(
        [studies["conclusion-flip-dupilumab"]],
        ScriptedLlm(extractions={"dummy:conclusion-flip-dupilumab": misread}),
    )
    assert (wrong.observation.passed, wrong.observation.observed) == (
        False,
        "published, not marked",
    )


def test_every_decision_rule_is_listed_with_its_dummy_studies_or_the_ticket_it_awaits() -> None:
    coverage = {c.rule: c for c in rule_coverage(DUMMY_STUDIES)}

    assert set(coverage) == set(DECISION_RULES)
    assert len({s.id for s in DUMMY_STUDIES}) == len(DUMMY_STUDIES)
    for rule, c in coverage.items():
        studies = [s.id for s in DUMMY_STUDIES if s.rule == rule]
        assert c.dummy_studies == tuple(studies)
        assert (c.status == "covered") == bool(studies)
        assert c.status == "covered" or (c.awaiting or "").startswith("#")
    # Story 70: at least one Dummy Study for every decision rule.
    assert {c.status for c in coverage.values()} == {"covered"}


def test_the_report_names_its_pipeline_version_and_reaches_the_benchmark_page(
    tmp_path: Path,
) -> None:
    # The real statistics suites are scored in test_benchmark_statistics; here a fast one
    # and a pending one stand in, to reach the page and the schema.
    suites = (
        NetmetaSuite(REPO / "tests" / "fixtures" / "netmeta", fixtures=("edge-cases",)),
        PendingSuite("A future reference", "An engine still being built", awaiting="#999"),
    )
    run = run_benchmark(
        ScriptedLlm(), ran_on=date(2026, 12, 3), code_version="abc1234", suites=suites
    )
    results, site = tmp_path / "results", tmp_path / "site"

    write_benchmark_run_report(run, results)
    data = json.loads(build_benchmark_site_data(results, site).read_text())

    jsonschema.validate(data, json.loads((REPO / "schema" / "benchmark.schema.json").read_text()))
    [report] = data["benchmarkRuns"]
    assert report["pipelineVersion"]["label"] == pipeline.PIPELINE_VERSION.label
    assert report["pipelineVersion"]["eligibilityModel"] == VERSION.eligibility_model
    assert (report["ranOn"], report["codeVersion"]) == ("2026-12-03", "abc1234")
    # Every catalogued Dummy Study is scored. The scripted model includes everything, so the
    # clearly eligible control passes, the preprint (no model judges it) and the trial sharing
    # an Included Study's registry ID (held whatever the models say). The borderline ones
    # fail, and so do the design-rule ones, whose extraction gets no usable answer.
    assert len(report["dummyStudies"]) == len(DUMMY_STUDIES)
    assert {s["id"] for s in report["dummyStudies"] if s["passed"]} == {
        "uncertain-eligibility-control-clearly-eligible",
        "preprint-eligible-trial",
        "shared-registry-id-follow-up",
    }
    assert {r["rule"] for r in report["ruleCoverage"]} == set(DECISION_RULES)
    assert [(s["reference"], s["status"]) for s in report["statistics"]] == [
        ("R netmeta", "ran"),
        ("A future reference", "pending"),
    ]
    assert report["statistics"][0]["passed"]
