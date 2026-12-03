"""`meta-project-benchmark` command line, run by hand. The real adapters and clock are
chosen here, and only here."""

import argparse
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from meta_project.benchmark._back_test import run_back_test
from meta_project.benchmark._back_test_set import load_back_test_set
from meta_project.benchmark._report import build_benchmark_site_data, write_back_test_report
from meta_project.evidence import EvidenceStore
from meta_project.llm import AnthropicClient
from meta_project.search import PubMedSource


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meta-project-benchmark")
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--results", type=Path, default=Path("benchmark/results"))
    commands = parser.add_subparsers(dest="command", required=True)
    back_test = commands.add_parser(
        "back-test",
        help="Run the pipeline blind over a back-test set's window, with the real models, "
        "and write the scored report.",
    )
    back_test.add_argument("back_test_set", type=Path)
    site = commands.add_parser(
        "build-site", help="Collect every Benchmark report into the site's benchmark.json."
    )
    site.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "build-site":
        print(build_benchmark_site_data(args.results, args.out))
        return
    result = run_back_test(
        EvidenceStore(args.evidence),
        load_back_test_set(args.back_test_set),
        sources={"pubmed": PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)},
        llm=AnthropicClient(),
        ran_on=datetime.now(UTC).date(),
    )
    print(write_back_test_report(result, args.results))
