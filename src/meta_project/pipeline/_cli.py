"""`meta-project` command line: the real adapters and clock are chosen here, and only here."""

import argparse
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from meta_project.evidence import EvidenceStore
from meta_project.llm import AnthropicClient
from meta_project.pipeline._daily_search import daily_search
from meta_project.pipeline._site import build_site_data
from meta_project.search import PubMedSource


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meta-project")
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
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
    else:
        _daily_search_all(args.evidence)


def _daily_search_all(evidence_root: Path) -> None:
    store = EvidenceStore(evidence_root)
    today = datetime.now(UTC).date()
    sources = {"pubmed": PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)}
    llm = AnthropicClient()
    # One at a time, never in parallel (ADR-0003): each writes only its own folder.
    for living_meta_analysis_id in store.living_meta_analysis_ids():
        screened = daily_search(store, living_meta_analysis_id, today, sources, llm)
        print(f"{living_meta_analysis_id}: {screened} new record(s) screened")
