"""`meta-project` command line: the real adapters and clock are chosen here, and only here."""

import argparse
import os
import sys
import traceback
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from meta_project.evidence import EvidenceStore
from meta_project.llm import AnthropicClient
from meta_project.pipeline._daily_search import daily_search
from meta_project.pipeline._site import build_site_data
from meta_project.search import (
    ClinicalTrialsGovSource,
    EuropePmcSource,
    PubMedSource,
    SearchSource,
)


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
    elif failed := _daily_search_all(args.evidence):
        sys.exit(f"daily search failed for: {', '.join(failed)}")


def _daily_search_all(evidence_root: Path) -> list[str]:
    """Search each Living Meta-analysis in turn. One that fails doesn't stop the others;
    returns the ids that failed."""
    store = EvidenceStore(evidence_root)
    today = datetime.now(UTC).date()
    sources: dict[str, SearchSource] = {
        "pubmed": PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None),
        "europepmc": EuropePmcSource(),
        "clinicaltrials.gov": ClinicalTrialsGovSource(),
    }
    llm = AnthropicClient()
    failed = []
    # One at a time, never in parallel (ADR-0003): each writes only its own folder.
    for living_meta_analysis_id in store.living_meta_analysis_ids():
        try:
            screened = daily_search(store, living_meta_analysis_id, today, sources, llm)
        except Exception:
            # Windows it finished are already in its ledger; the next run resumes from there.
            traceback.print_exc()
            failed.append(living_meta_analysis_id)
            continue
        print(f"{living_meta_analysis_id}: {screened} new record(s) screened")
    return failed
