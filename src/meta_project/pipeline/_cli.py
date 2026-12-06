"""`meta-project` command line: the real adapters and clock are chosen here, and only here."""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from meta_project.evidence import EvidenceStore
from meta_project.issues import GitHubIssues, Issue, IssueComment, IssueRef, IssueTracker
from meta_project.llm import (
    DEFAULT_MONTHLY_CAP_USD,
    LlmClient,
    SpendCappedClient,
    SpendLog,
    client_for_backend,
)
from meta_project.pipeline._run import run_daily_update
from meta_project.pipeline._seed import load_seed_into, reproduce_seed
from meta_project.pipeline._site import build_site_data
from meta_project.retrieval import (
    ClinicalTrialsGovResults,
    DoclingConverter,
    EuropePmcArticles,
    OpenAccessPdf,
    PmcFullText,
    PubMedAbstracts,
    Retriever,
)
from meta_project.search import (
    ClinicalTrialsGovSource,
    EuropePmcSource,
    PubMedSource,
    SearchSource,
)
from meta_project.seed import fetch_seed, http_download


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
        "daily-update",
        help=(
            "Search and screen each live Living Meta-analysis, then include its eligible "
            "records as a new dated version, one Living Meta-analysis at a time."
        ),
    )
    fetch = commands.add_parser(
        "seed-fetch",
        help=(
            "Download the Seed source files that are not in the repository (ADR-0018), "
            "checked against their audited SHA-256."
        ),
    )
    fetch.add_argument("living_meta_analysis_id")
    fetch.add_argument("--seed-sources", type=Path, default=Path("seed-sources"))
    seed = commands.add_parser(
        "seed-load",
        help="Load a Seed's published data as Included Studies, for the Maintainer to sign off.",
    )
    seed.add_argument("living_meta_analysis_id")
    seed.add_argument("--seed-sources", type=Path, default=Path("seed-sources"))
    seed.add_argument(
        "--report", type=Path, help="Write what was set aside here (Markdown) instead of stdout."
    )
    reproduce = commands.add_parser(
        "seed-reproduce",
        help=(
            "Fit every Outcome from the loaded Seed data, compare with the Seed's published "
            "pooled estimates and record the result (needed before the Seed can go live)."
        ),
    )
    reproduce.add_argument("living_meta_analysis_id")
    reproduce.add_argument("--seed-sources", type=Path, default=Path("seed-sources"))
    args = parser.parse_args(argv)

    if args.command == "build-site":
        print(build_site_data(args.evidence, args.out))
    elif args.command == "seed-fetch":
        definition = EvidenceStore(args.evidence).load(args.living_meta_analysis_id).definition
        fetched = fetch_seed(definition, args.seed_sources, http_download)
        print(f"Fetched {len(fetched)} Seed source files.")
    elif args.command == "seed-load":
        loaded = load_seed_into(
            EvidenceStore(args.evidence), args.living_meta_analysis_id, args.seed_sources
        )
        report = loaded.report()
        if args.report:
            args.report.write_text(report, encoding="utf-8")
        else:
            print(report)
    elif args.command == "seed-reproduce":
        reproduction = reproduce_seed(
            EvidenceStore(args.evidence),
            args.living_meta_analysis_id,
            args.seed_sources,
            _now().date(),
        )
        for outcome in reproduction.outcomes:
            if outcome.not_published is not None:
                print(f"{outcome.outcome}: no published results to compare")
                continue
            untraced = f"; not traced: {', '.join(outcome.untraced)}" if outcome.untraced else ""
            print(f"{outcome.outcome}: {outcome.matched}/{outcome.total} match{untraced}")
        if not reproduction.accounted_for:
            print("Some mismatches are not traced: the Seed cannot go live.")
            sys.exit(1)
    elif not _daily_update_all(args.evidence, args.spend_log):
        sys.exit(1)


def _daily_update_all(evidence_root: Path, spend_log: Path) -> bool:
    """Run the daily update with the real adapters. Returns whether it finished."""
    store = EvidenceStore(evidence_root)
    pubmed = PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)
    sources: dict[str, SearchSource] = {
        "pubmed": pubmed,
        "europepmc": EuropePmcSource(),
        "clinicaltrials.gov": ClinicalTrialsGovSource(),
    }
    articles = EuropePmcArticles()
    retriever = Retriever(
        [
            ClinicalTrialsGovResults(),
            PmcFullText(articles),
            OpenAccessPdf(articles, DoclingConverter()),
            PubMedAbstracts(pubmed),
        ]
    )
    # Override the cap with LLM_MONTHLY_CAP_USD. On the Claude Code backend it counts what
    # the calls would have cost on the API (ADR-0020).
    cap = Decimal(os.environ.get("LLM_MONTHLY_CAP_USD") or DEFAULT_MONTHLY_CAP_USD)
    llm = SpendCappedClient(_model_client(), SpendLog(spend_log), cap, _now)
    report = run_daily_update(
        store,
        _now().date(),
        sources,
        retriever,
        llm,
        _issue_tracker(),
        notices=pubmed,
        run_url=_run_url(),
    )
    for living_meta_analysis_id, blockers in report.not_live.items():
        print(f"{living_meta_analysis_id}: not live yet ({'; '.join(blockers)})")
    for living_meta_analysis_id, screened in report.screened.items():
        print(f"{living_meta_analysis_id}: {screened} new record(s) screened")
    for living_meta_analysis_id, version in report.published.items():
        print(f"{living_meta_analysis_id}: published version {version}")
    for record, why in report.waiting.items():
        print(f"eligible record left waiting for the next run: {record} ({why})")
    for living_meta_analysis_id, trace in report.failures.items():
        print(f"{living_meta_analysis_id} failed:\n{trace}", file=sys.stderr)
    for issue in report.issues:
        print(f"the run did not finish; see {issue.url}", file=sys.stderr)
    return not report.issues


def _model_client() -> LlmClient:
    """The Anthropic API (`ANTHROPIC_API_KEY`), or with `LLM_BACKEND=claude-code` the
    Claude subscription the `claude` command line is signed in to (ADR-0020)."""
    return client_for_backend(os.environ.get("LLM_BACKEND"))


def _now() -> datetime:
    return datetime.now(UTC)


def _issue_tracker() -> IssueTracker:
    """In Actions, GitHub Issues with the workflow token. Run by hand without
    GITHUB_REPOSITORY and GITHUB_TOKEN, problems are printed instead."""
    repository, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if repository and token:
        return GitHubIssues(repository, token)
    return _PrintedIssues()


class _PrintedIssues:
    """For a run by hand. Its evidence changes are not meant to be committed: an
    Escalation raised here records issue 0, which no later run reopens."""

    def open(self, issue: Issue) -> IssueRef:
        print(f"## {issue.title}\n\n{issue.body}\n", file=sys.stderr)
        return IssueRef(number=0, url="(printed above; no issue tracker configured)")

    def comments(self, number: int) -> list[IssueComment]:
        return []

    def close(self, number: int, comment: str) -> None:
        print(f"## Closing issue {number}\n\n{comment}\n", file=sys.stderr)


def _run_url() -> str | None:
    server, repository, run = (
        os.environ.get(name) for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")
    )
    return f"{server}/{repository}/actions/runs/{run}" if server and repository and run else None
