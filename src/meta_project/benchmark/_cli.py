"""`meta-project-benchmark` command line, run by hand. The real adapters and clock are
chosen here, and only here."""

import argparse
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from meta_project.benchmark._back_test import run_back_test
from meta_project.benchmark._back_test_set import load_back_test_set
from meta_project.benchmark._batches import split_into_batches, write_batches
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._reconcile import Reviewer, reconcile, write_check_list
from meta_project.benchmark._record_snapshot import (
    read_record_snapshot,
    snapshot_living_meta_analysis,
)
from meta_project.benchmark._reference_set import (
    check_decisions,
    read_decisions,
    read_reference_set,
)
from meta_project.benchmark._report import (
    build_benchmark_site_data,
    write_back_test_report,
    write_benchmark_run_report,
)
from meta_project.benchmark._run import run_benchmark
from meta_project.benchmark._worklist import WORKLIST_CHUNK, worklist_chunks, write_worklist
from meta_project.evidence import EvidenceStore, ScreenedRecord
from meta_project.llm import (
    DEFAULT_MONTHLY_CAP_USD,
    SpendCappedClient,
    SpendLog,
    client_for_backend,
)
from meta_project.retrieval import (
    ClinicalTrialsGovResults,
    DoclingConverter,
    EuropePmcArticles,
    NoSourceTextError,
    OpenAccessPdf,
    PmcFullText,
    PubMedAbstracts,
    Retriever,
    SourceTextProvider,
)
from meta_project.search import ClinicalTrialsGovSource, EuropePmcSource, PubMedSource

REFERENCE = Path("benchmark/reference")
"""Where each Living Meta-analysis's Record Snapshot is committed (#91)."""
WORKLISTS = Path("benchmark/worklists")
"""Where reviewers' worklists are written: they hold abstracts, so git ignores them."""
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
    snapshot = commands.add_parser(
        "snapshot",
        help="Search a Living Meta-analysis's whole Proof of Concept window in one sitting "
        "and freeze the records found (a Record Snapshot). Writes nothing to the evidence.",
    )
    snapshot.add_argument("living_meta_analysis")
    snapshot.add_argument(
        "--through",
        type=date.fromisoformat,
        required=True,
        help="The snapshot date: the last day searched (YYYY-MM-DD).",
    )
    snapshot.add_argument(
        "--out",
        type=Path,
        default=REFERENCE,
        help="Folder of Record Snapshots, one subfolder per Living Meta-analysis.",
    )
    check = commands.add_parser(
        "check-snapshot",
        help="Fetch every abstract of a Record Snapshot again and list those that changed "
        "or are gone.",
    )
    check.add_argument("snapshot", type=Path, help="The snapshot's folder.")
    worklist = commands.add_parser(
        "reference-worklist",
        help="Fetch the abstracts of one or more Record Snapshots and write the reference "
        "reviewers' worklist: each record once, with its pilots, in chunks (#92).",
    )
    worklist.add_argument("snapshots", type=Path, nargs="+", help="Snapshot folders.")
    worklist.add_argument("--out", type=Path, default=WORKLISTS)
    worklist.add_argument("--size", type=int, default=WORKLIST_CHUNK)
    full_text = commands.add_parser(
        "reference-full-text",
        help="Print a snapshot record's open-access full text (posted results, PubMed "
        "Central, an open-access PDF), as retrieval finds it; never a paywalled page.",
    )
    full_text.add_argument("snapshot", type=Path, help="The snapshot's folder.")
    full_text.add_argument("key", help="The record's ledger key, e.g. pubmed:39018058.")
    full_text.add_argument(
        "--no-pdf", action="store_true", help="Skip open-access PDFs (no Docling needed)."
    )
    check_reviewer = commands.add_parser(
        "check-decisions",
        help="Check a reviewer's decisions against the snapshot: every record decided once, "
        "no unknown records, a reason for every exclusion.",
    )
    check_reviewer.add_argument("snapshot", type=Path)
    check_reviewer.add_argument("decisions", type=Path, help="A decision file or folder.")
    check_reviewer.add_argument(
        "--partial", action="store_true", help="Leave out records not decided yet."
    )
    reconcile_cmd = commands.add_parser(
        "reconcile",
        help="Write the Maintainer's check list: disagreements, studies grouped differently, "
        "every agreed include and a seeded sample of agreed excludes.",
    )
    reconcile_cmd.add_argument("snapshot", type=Path)
    reconcile_cmd.add_argument("first", type=Path, help="Reviewer folder.")
    reconcile_cmd.add_argument("second", type=Path, help="Reviewer folder.")
    reconcile_cmd.add_argument("--seed", type=int, required=True)
    reconcile_cmd.add_argument("--sample", type=int, default=100, help="Agreed excludes to check.")
    split = commands.add_parser(
        "split",
        help="Split a signed-off Reference Set into Batches of 200, a fifth held out (once).",
    )
    split.add_argument("reference", type=Path, help="The Reference Set's folder.")
    split.add_argument("--seed", type=int, required=True)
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
    if args.command == "snapshot":
        taken = snapshot_living_meta_analysis(
            EvidenceStore(args.evidence),
            args.living_meta_analysis,
            sources=_search_sources(),
            through=args.through,
            taken_on=datetime.now(UTC).date(),
            out=args.out,
            code_version=_code_version(),
        )
        print(f"{len(taken.records)} records -> {args.out / args.living_meta_analysis}")
        return
    if args.command in _REFERENCE_COMMANDS:
        _REFERENCE_COMMANDS[args.command](args)
        return
    if args.command == "check-snapshot":
        loaded = read_record_snapshot(args.snapshot).load(_search_sources())
        print(
            f"{len(loaded.records)} records; abstract changed: {len(loaded.changed)}; "
            f"no longer found: {len(loaded.unavailable)}"
        )
        for key in loaded.changed:
            print(f"changed\t{key}")
        for key in loaded.unavailable:
            print(f"gone\t{key}")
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


def _reference_worklist(args: argparse.Namespace) -> None:
    sources = _search_sources()
    loaded = {}
    for folder in args.snapshots:
        snapshot = read_record_snapshot(folder)
        loaded[snapshot.living_meta_analysis_id] = snapshot.load(sources)
    written = write_worklist(worklist_chunks(loaded, args.size), args.out)
    print(f"{len(written)} chunks -> {args.out}")


def _reference_full_text(args: argparse.Namespace) -> None:
    snapshot = read_record_snapshot(args.snapshot)
    frozen = next((r for r in snapshot.records if r.key == args.key), None)
    if frozen is None:
        raise SystemExit(f"{args.key} is not in {args.snapshot}")
    articles = EuropePmcArticles()
    providers: list[SourceTextProvider] = [ClinicalTrialsGovResults(), PmcFullText(articles)]
    if not args.no_pdf:
        providers.append(OpenAccessPdf(articles, DoclingConverter()))
    record = ScreenedRecord(
        id=frozen.key,
        source=frozen.source,
        title=frozen.title,
        entry_date=frozen.entry_date,
        pmid=frozen.pmid,
        doi=frozen.doi,
        registry_ids=frozen.registry_ids,
        kind=frozen.kind,
    )
    try:
        found = Retriever(providers).retrieve(record)
    except NoSourceTextError as error:
        raise SystemExit(
            f"no open-access full text for {args.key}: decide on the abstract"
        ) from error
    print(f"<!-- {found.kind}: {found.ref} -->\n{found.text}")


def _check_decisions(args: argparse.Namespace) -> None:
    problems = check_decisions(
        read_record_snapshot(args.snapshot), read_decisions(args.decisions), args.partial
    )
    for problem in problems:
        print(problem)
    if problems:
        raise SystemExit(f"{len(problems)} problems in {args.decisions}")
    print(f"{args.decisions}: {'no problems so far' if args.partial else 'complete'}")


def _reconcile(args: argparse.Namespace) -> None:
    snapshot = read_record_snapshot(args.snapshot)
    check_list = reconcile(
        snapshot,
        Reviewer(args.first.name, read_decisions(args.first)),
        Reviewer(args.second.name, read_decisions(args.second)),
        seed=args.seed,
        excludes_sampled=args.sample,
    )
    print(
        f"{len(check_list.items)} items -> {write_check_list(check_list, snapshot, args.snapshot)}"
    )


def _split(args: argparse.Namespace) -> None:
    batches = split_into_batches(read_reference_set(args.reference), seed=args.seed)
    print(f"{len(batches.batches)} Batches -> {write_batches(batches, args.reference)}")


_REFERENCE_COMMANDS = {
    "reference-worklist": _reference_worklist,
    "reference-full-text": _reference_full_text,
    "check-decisions": _check_decisions,
    "reconcile": _reconcile,
    "split": _split,
}


def _search_sources() -> dict[str, PubMedSource | EuropePmcSource | ClinicalTrialsGovSource]:
    """The daily search's sources (pipeline/_cli.py), which also fetch records by id."""
    return {
        "pubmed": PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None),
        "europepmc": EuropePmcSource(),
        "clinicaltrials.gov": ClinicalTrialsGovSource(),
    }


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
