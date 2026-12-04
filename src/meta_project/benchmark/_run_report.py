"""The JSON form of a Benchmark run (Dummy Studies, rule coverage, statistics fixtures), as
`schema/benchmark.schema.json` defines it under `BenchmarkRun`."""

import math
from typing import TypedDict

from meta_project.benchmark._dummy_studies import DummyStudyResult
from meta_project.benchmark._rules import CoverageStatus, DecisionRule, RuleCoverage, RuleGroup
from meta_project.benchmark._run import BenchmarkRun
from meta_project.benchmark._statistics import Check, SuiteResult, SuiteStatus
from meta_project.benchmark._versions import PipelineVersionJson, pipeline_version_json


class DummyStudyJson(TypedDict):
    id: str
    rule: DecisionRule
    summary: str
    expected: str
    observed: str
    detail: str
    passed: bool


class RuleCoverageJson(TypedDict):
    rule: DecisionRule
    group: RuleGroup
    description: str
    status: CoverageStatus
    dummyStudies: list[str]
    awaiting: str | None


class CheckJson(TypedDict):
    quantity: str
    compared: int
    maxDifference: float | None
    """None when the values could not be compared (one side lacks some)."""
    tolerance: float
    passed: bool


class CaseJson(TypedDict):
    name: str
    passed: bool
    checks: list[CheckJson]


class StatisticsSuiteJson(TypedDict):
    reference: str
    referenceVersion: str | None
    engine: str
    status: SuiteStatus
    awaiting: str | None
    passed: bool
    cases: list[CaseJson]


class BenchmarkRunJson(TypedDict):
    ranOn: str
    pipelineVersion: PipelineVersionJson
    codeVersion: str | None
    dummyStudies: list[DummyStudyJson]
    ruleCoverage: list[RuleCoverageJson]
    statistics: list[StatisticsSuiteJson]


def benchmark_run_json(run: BenchmarkRun) -> BenchmarkRunJson:
    return {
        "ranOn": run.ran_on.isoformat(),
        "pipelineVersion": pipeline_version_json(run.pipeline_version),
        "codeVersion": run.code_version,
        "dummyStudies": [_dummy_study(r) for r in run.dummy_studies],
        "ruleCoverage": [_coverage(c) for c in run.rule_coverage],
        "statistics": [_suite(s) for s in run.statistics],
    }


def _dummy_study(result: DummyStudyResult) -> DummyStudyJson:
    study = result.study
    return {
        "id": study.id,
        "rule": study.rule,
        "summary": study.summary,
        "expected": study.expected.expected,
        "observed": result.observation.observed,
        "detail": result.observation.detail,
        "passed": result.observation.passed,
    }


def _coverage(coverage: RuleCoverage) -> RuleCoverageJson:
    return {
        "rule": coverage.rule,
        "group": coverage.info.group,
        "description": coverage.info.description,
        "status": coverage.status,
        "dummyStudies": list(coverage.dummy_studies),
        "awaiting": coverage.awaiting,
    }


def _suite(suite: SuiteResult) -> StatisticsSuiteJson:
    return {
        "reference": suite.reference,
        "referenceVersion": suite.reference_version,
        "engine": suite.engine,
        "status": suite.status,
        "awaiting": suite.awaiting,
        "passed": suite.passed,
        "cases": [
            {"name": c.name, "passed": c.passed, "checks": [_check(k) for k in c.checks]}
            for c in suite.cases
        ],
    }


def _check(check: Check) -> CheckJson:
    return {
        "quantity": check.quantity,
        "compared": check.compared,
        "maxDifference": check.max_difference if math.isfinite(check.max_difference) else None,
        "tolerance": check.tolerance,
        "passed": check.passed,
    }
