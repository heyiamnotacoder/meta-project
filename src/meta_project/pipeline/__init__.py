"""`pipeline`: thin orchestration of the pipeline modules (ADR-0003).

It calls the modules in order for one Living Meta-analysis at a time and owns
nothing else: no I/O of its own beyond choosing the real adapters in the CLI.
"""

from meta_project.pipeline._cli import main
from meta_project.pipeline._daily_run import DailyRun, daily_run
from meta_project.pipeline._daily_search import ScreeningStore, daily_search
from meta_project.pipeline._include import include_eligible
from meta_project.pipeline._run import RunReport, run_daily_update
from meta_project.pipeline._seed import load_seed_into, reproduce_seed
from meta_project.pipeline._site import analyse, build_site_data
from meta_project.pipeline._version import PIPELINE_VERSION, PipelineVersion

__all__ = [
    "PIPELINE_VERSION",
    "DailyRun",
    "PipelineVersion",
    "RunReport",
    "ScreeningStore",
    "analyse",
    "build_site_data",
    "daily_run",
    "daily_search",
    "include_eligible",
    "load_seed_into",
    "main",
    "reproduce_seed",
    "run_daily_update",
]
