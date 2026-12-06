"""`meta-project-benchmark` command line, run by hand. The real adapters and clock are
chosen here, and only here."""

import argparse
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from meta_project.benchmark._back_test import run_back_test
from meta_project.benchmark._back_test_set import load_back_test_set
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._report import (
    build_benchmark_site_data,
    write_back_test_report,
    write_benchmark_run_report,
)
from meta_project.benchmark._run import run_benchmark
from meta_project.evidence import EvidenceStore
from meta_project.llm import (
    DEFAULT_MONTHLY_CAP_USD,
    SpendCappedClient,
    SpendLog,
    client_for_backend,
)
from meta_project.retrieval import ClinicalTrialsGovResults, PubMedAbstracts, Retriever
from meta_project.search import PubMedSource

CHECKPOINTS = Path("benchmark/checkpoints")
"""Where each back-test keeps what it has screened. It is kept after the report is written:
running the same back-test again re-scores it without screening anything again."""


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meta-project-benchmark")
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--results", type=Path, default=Path("benchmark/results"))
    parser.add_argument(
        "--spend-log",
        type=Path,
        default=Path("llm-spend"),
        help="Folder of monthly LLM spend logs; Benchmark runs count against the same cap.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    back_test = commands.add_parser(
        "back-test",
        help="Run the pipeline blind over a back-test set's window, with the real models, "
        "and write the scored report.",
    )
    back_test.add_argument("back_test_set", type=Path)
    back_test.add_argument(
        "--checkpoint",
        type=Path,
        help="Folder that keeps the records screened, so a stopped run carries on where it "
        "stopped (default: benchmark/checkpoints/<back-test set>/, not committed).",
    )
    commands.add_parser(
        "run",
        help="Run every Dummy Study through the pipeline with the real models and every NMA "
        "engine against its reference fixtures, and write the scored report.",
    )
    site = commands.add_parser(
        "build-site", help="Collect every Benchmark report into the site's benchmark.json."
    )
    site.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "build-site":
        print(build_benchmark_site_data(args.results, args.out))
        return
    if args.command == "run":
        run = run_benchmark(_capped_llm(args.spend_log), datetime.now(UTC).date(), _code_version())
        print(write_benchmark_run_report(run, args.results))
        return
    pubmed = PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)
    result = run_back_test(
        EvidenceStore(args.evidence),
        load_back_test_set(args.back_test_set),
        sources={"pubmed": pubmed},
        llm=_capped_llm(args.spend_log),
        # The daily run's providers, in its order (pipeline/_cli.py).
        retriever=Retriever([ClinicalTrialsGovResults(), PubMedAbstracts(pubmed)]),
        ran_on=datetime.now(UTC).date(),
        checkpoint=Checkpoint(args.checkpoint or CHECKPOINTS / args.back_test_set.stem),
    )
    print(write_back_test_report(result, args.results))


def _capped_llm(spend_log: Path) -> SpendCappedClient:
    return SpendCappedClient(
        client_for_backend(os.environ.get("LLM_BACKEND")),
        SpendLog(spend_log),
        Decimal(os.environ.get("LLM_MONTHLY_CAP_USD") or DEFAULT_MONTHLY_CAP_USD),
        lambda: datetime.now(UTC),
    )


def _code_version() -> str | None:
    """The repository's checked-out commit, marked `-dirty` when anything is uncommitted."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    try:
        commit, dirty = git("rev-parse", "--short", "HEAD"), git("status", "--porcelain")
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{commit}-dirty" if dirty else commit
