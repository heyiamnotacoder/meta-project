"""`benchmark`: scores the automation against cases with known answers, run by hand for the
paper and never as a CI gate (ADR-0003).

So far: back-tests of screening against a Seed's own included and excluded studies (#22,
ADR-0008). Extraction and RoB agreement, Dummy Studies (#21) and the statistics fixtures
join it later.
"""

from meta_project.benchmark._back_test import BackTestResult, run_back_test
from meta_project.benchmark._back_test_set import (
    BackTestSet,
    BenchmarkError,
    SeedStudy,
    load_back_test_set,
)
from meta_project.benchmark._cli import main
from meta_project.benchmark._report import (
    BENCHMARK_FILE,
    BenchmarkSchemaError,
    build_benchmark_site_data,
    write_back_test_report,
)
from meta_project.benchmark._scoring import (
    Disagreement,
    Rate,
    RecordVerdict,
    ScreeningScore,
    StageRates,
    score_screening,
)

__all__ = [
    "BENCHMARK_FILE",
    "BackTestResult",
    "BackTestSet",
    "BenchmarkError",
    "BenchmarkSchemaError",
    "Disagreement",
    "Rate",
    "RecordVerdict",
    "ScreeningScore",
    "SeedStudy",
    "StageRates",
    "build_benchmark_site_data",
    "load_back_test_set",
    "main",
    "run_back_test",
    "score_screening",
    "write_back_test_report",
]
