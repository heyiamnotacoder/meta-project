"""The Benchmark's Dummy Studies: each runs through Seam 1 (with scripted models here, the
real ones by hand) and is scored against its known correct outcome (ticket #21)."""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema

from meta_project import screening
from meta_project.benchmark import (
    DECISION_RULES,
    DUMMY_STUDIES,
    DummyStudy,
    HeldForHuman,
    build_benchmark_site_data,
    rule_coverage,
    run_benchmark,
    run_dummy_studies,
    write_benchmark_run_report,
)
from meta_project.llm import LlmRefusalError, LlmReply, LlmRequest

REPO = Path(__file__).resolve().parent.parent
VERSION = screening.PIPELINE_VERSION


@dataclass
class ScriptedLlm:
    """Scripted eligibility answers keyed by record id. Triage always passes. A `refuse`
    answer is the model declining, which screening turns into `uncertain`."""

    eligibility: Mapping[str, str] = field(default_factory=dict)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if self.eligibility.get(request.subject) == "refuse":
            raise LlmRefusalError(f"declined {request.subject}")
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


def test_every_decision_rule_is_listed_with_its_dummy_studies_or_the_ticket_it_awaits() -> None:
    coverage = {c.rule: c for c in rule_coverage(DUMMY_STUDIES)}

    assert set(coverage) == set(DECISION_RULES)
    assert len({s.id for s in DUMMY_STUDIES}) == len(DUMMY_STUDIES)
    for rule, c in coverage.items():
        studies = [s.id for s in DUMMY_STUDIES if s.rule == rule]
        assert c.dummy_studies == tuple(studies)
        assert (c.status == "covered") == bool(studies)
        assert c.status == "covered" or (c.awaiting or "").startswith("#")
    assert coverage["uncertain-eligibility"].status == "covered"
    assert coverage["shared-registry-id"].status == "covered"


def test_the_report_names_its_pipeline_version_and_reaches_the_benchmark_page(
    tmp_path: Path,
) -> None:
    run = run_benchmark(ScriptedLlm(), ran_on=date(2026, 12, 3), code_version="abc1234")
    results, site = tmp_path / "results", tmp_path / "site"

    write_benchmark_run_report(run, results)
    data = json.loads(build_benchmark_site_data(results, site).read_text())

    jsonschema.validate(data, json.loads((REPO / "schema" / "benchmark.schema.json").read_text()))
    [report] = data["benchmarkRuns"]
    assert report["pipelineVersion"]["label"] == VERSION.label
    assert report["pipelineVersion"]["eligibilityModel"] == VERSION.eligibility_model
    assert (report["ranOn"], report["codeVersion"]) == ("2026-12-03", "abc1234")
    # Every catalogued Dummy Study is scored. The scripted model includes everything, so the
    # clearly eligible control passes, the preprint (no model judges it) and the trial sharing
    # an Included Study's registry ID (held whatever the models say); the borderline ones fail.
    assert len(report["dummyStudies"]) == len(DUMMY_STUDIES)
    assert {s["id"] for s in report["dummyStudies"] if s["passed"]} == {
        "uncertain-eligibility-control-clearly-eligible",
        "preprint-eligible-trial",
        "shared-registry-id-follow-up",
    }
    assert {r["rule"] for r in report["ruleCoverage"]} == set(DECISION_RULES)
    assert [s["reference"] for s in report["statistics"]] == [
        "R netmeta",
        "R gemtc",
        "Stata multivariate REML",
    ]
    assert report["statistics"][0]["passed"]
