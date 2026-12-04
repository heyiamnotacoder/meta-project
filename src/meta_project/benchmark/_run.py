"""One hand run of the Benchmark's decision rules and statistics (ticket #21): every Dummy
Study through Seam 1, every statistics fixture through Seam 2, tied to the Pipeline Version
and the code they ran under."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from meta_project import screening
from meta_project.benchmark._catalogue import DUMMY_STUDIES
from meta_project.benchmark._dummy_studies import DummyStudy, DummyStudyResult, run_dummy_studies
from meta_project.benchmark._rules import RuleCoverage, rule_coverage
from meta_project.benchmark._statistics import StatisticsSuite, SuiteResult, run_statistics
from meta_project.llm import LlmClient


@dataclass(frozen=True)
class BenchmarkRun:
    ran_on: date
    pipeline_version: screening.PipelineVersion
    code_version: str | None
    """The git commit the run used, when known. Seam 2 results depend on the code, not the
    models."""
    dummy_studies: tuple[DummyStudyResult, ...]
    rule_coverage: tuple[RuleCoverage, ...]
    statistics: tuple[SuiteResult, ...]


def run_benchmark(
    llm: LlmClient,
    ran_on: date,
    code_version: str | None,
    dummy_studies: Sequence[DummyStudy] = DUMMY_STUDIES,
    suites: Iterable[StatisticsSuite] | None = None,
) -> BenchmarkRun:
    """Run with the real models by hand (`meta-project-benchmark run`); tests pass a fake."""
    return BenchmarkRun(
        ran_on=ran_on,
        pipeline_version=screening.PIPELINE_VERSION,
        code_version=code_version,
        dummy_studies=run_dummy_studies(dummy_studies, llm),
        rule_coverage=rule_coverage(dummy_studies),
        statistics=run_statistics(suites),
    )
