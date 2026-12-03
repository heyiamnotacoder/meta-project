"""`meta-project` command line: the real adapters and clock are chosen here, and only here."""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from meta_project.evidence import EvidenceStore
from meta_project.issues import GitHubIssues
from meta_project.llm import AnthropicClient, SpendCappedClient, SpendLog
from meta_project.pipeline._run import run_daily_search
from meta_project.pipeline._site import build_site_data
from meta_project.search import PubMedSource

DEFAULT_MONTHLY_CAP_USD = "50"
"""Spec #1: the monthly LLM spending cap starts at $50. Override with LLM_MONTHLY_CAP_USD."""


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meta-project")
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument(
        "--spend-log",
        type=Path,
        default=Path("llm-spend"),
        help="Folder of monthly LLM spend logs, checked against the cap (ADR-0006).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    site = commands.add_parser(
        "build-site", help="Build the site snapshot from the evidence store."
    )
    site.add_argument("--out", type=Path, required=True)
    commands.add_parser(
        "daily-search",
        help="Search and screen each Living Meta-analysis with a Search Strategy, one at a time.",
    )
    args = parser.parse_args(argv)

    if args.command == "build-site":
        print(build_site_data(args.evidence, args.out))
    elif not _daily_search_all(args.evidence, args.spend_log):
        sys.exit(1)


def _daily_search_all(evidence_root: Path, spend_log: Path) -> bool:
    """Run the daily search with the real adapters. Returns whether it finished."""
    store = EvidenceStore(evidence_root)
    sources = {"pubmed": PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)}
    cap = Decimal(os.environ.get("LLM_MONTHLY_CAP_USD") or DEFAULT_MONTHLY_CAP_USD)
    llm = SpendCappedClient(AnthropicClient(), SpendLog(spend_log), cap, now)
    report = run_daily_search(store, now().date(), sources, llm, _issue_tracker(), _run_url())
    for living_meta_analysis_id, screened in report.screened.items():
        print(f"{living_meta_analysis_id}: {screened} new record(s) screened")
    if report.issue is not None:
        print(f"the run did not finish; see {report.issue.url}", file=sys.stderr)
    return report.issue is None


def now() -> datetime:
    return datetime.now(UTC)


def _issue_tracker() -> GitHubIssues:
    """In Actions, the workflow token and repository; elsewhere, set them yourself."""
    repository, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repository or not token:
        sys.exit("daily-search needs GITHUB_REPOSITORY and GITHUB_TOKEN to report problems")
    return GitHubIssues(repository, token)


def _run_url() -> str | None:
    server, repository, run = (
        os.environ.get(name) for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")
    )
    return f"{server}/{repository}/actions/runs/{run}" if server and repository and run else None
