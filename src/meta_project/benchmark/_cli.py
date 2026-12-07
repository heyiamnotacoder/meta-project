"""`meta-project-benchmark` command line, run by hand. The real adapters and clock are
chosen here, and only here."""

import argparse
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from meta_project import extraction, screening
from meta_project.benchmark._back_test import run_back_test
from meta_project.benchmark._back_test_set import BenchmarkError, load_back_test_set
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._extraction_references import extraction_references
from meta_project.benchmark._extraction_tuning import (
    SPLITS,
    refuse_unlocked_held_out,
    run_extraction_tuning,
)
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._record_snapshot import (
    read_record_snapshot,
    snapshot_living_meta_analysis,
)
from meta_project.benchmark._recorded_replies import RecordedReplies
from meta_project.benchmark._reference_set import read_reference_set
from meta_project.benchmark._report import (
    build_benchmark_site_data,
    write_back_test_report,
    write_benchmark_run_report,
)
from meta_project.benchmark._run import run_benchmark
from meta_project.benchmark._screening_tuning import run_screening_tuning
from meta_project.benchmark._tuning_report import (
    refuse_second_held_out,
    refuse_second_screening_held_out,
    write_extraction_tuning_report,
    write_screening_tuning_report,
)
from meta_project.evidence import EvidenceStore
from meta_project.llm import SpendCappedClient, SpendLog, client_for_backend
from meta_project.retrieval import (
    ClinicalTrialsGovResults,
    PubMedAbstracts,
    Retriever,
    best_open_source,
)
from meta_project.search import ClinicalTrialsGovSource, EuropePmcSource, PubMedSource

REFERENCE = Path("benchmark/reference")
"""Where each Living Meta-analysis's Record Snapshot (#91), Reference Set (#92) and reference
extraction (#98) are committed, one folder each."""
BACK_TESTS = Path("benchmark/back-tests")
CHECKPOINTS = Path("benchmark/checkpoints")
"""Where each back-test keeps what it has screened and each Tuning Run keeps its model
replies (not committed). Running the same run again re-scores it without asking the model
anything it has already answered."""
DEFAULT_BENCHMARK_CAP_USD = Decimal("200")
"""The Benchmark's own monthly Spending Cap, at API prices (#89, open question 4): tuning
would use up the daily run's $50 and stop it, so Benchmark runs count against their own
cap, in their own spend log. `LLM_BENCHMARK_CAP_USD` changes it."""


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meta-project-benchmark")
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--results", type=Path, default=Path("benchmark/results"))
    parser.add_argument(
        "--spend-log",
        type=Path,
        default=Path("llm-spend/benchmark"),
        help="Folder of the Benchmark's monthly LLM spend logs. Benchmark runs have their own "
        "Spending Cap (LLM_BENCHMARK_CAP_USD, $200 if unset), apart from the daily run's.",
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
    tune = commands.add_parser(
        "tune",
        help="Score a Prompt Set on fixed records or studies (a Tuning Run, ADR-0025), with "
        "the real models; run by hand from a Claude Code session with LLM_BACKEND=claude-code.",
    )
    stages = tune.add_subparsers(dest="stage", required=True)
    tune_extraction = stages.add_parser(
        "extraction",
        help="Extract each reference study with an extraction Prompt Set and score it against "
        "the reference extraction and the Seeds' own data.",
    )
    tune_extraction.add_argument("living_meta_analysis")
    tune_extraction.add_argument(
        "--prompt-set", required=True, help="Its id, such as extraction-9."
    )
    tune_extraction.add_argument(
        "--studies",
        choices=SPLITS,
        default="tuning",
        help="held-out: scored once, and only with a locked Prompt Set.",
    )
    tune_extraction.add_argument(
        "--replies",
        type=Path,
        help="File that keeps every model reply, so a stopped run carries on without asking "
        "again (default: benchmark/checkpoints/tuning/<lma>/extraction--<prompt set>.jsonl, "
        "not committed).",
    )
    tune_screening = stages.add_parser(
        "screening",
        help="Screen the Record Snapshot's records of the chosen Batches with a screening "
        "Prompt Set and score them against the Reference Set.",
    )
    tune_screening.add_argument("living_meta_analysis")
    tune_screening.add_argument("--prompt-set", required=True, help="Its id, such as screening-2.")
    tune_screening.add_argument(
        "--batches",
        type=_numbers,
        required=True,
        help="Batch numbers, comma-separated (1,2,3). Held-out Batches are run all together "
        "and alone, with a locked Prompt Set, and once.",
    )
    tune_screening.add_argument(
        "--at-a-time", type=int, default=4, help="Records screened at once (default 4)."
    )
    tune_screening.add_argument(
        "--replies",
        type=Path,
        help="File that keeps every model reply, so a stopped run carries on without asking "
        "again (default: benchmark/checkpoints/tuning/<lma>/screening--<prompt set>.jsonl, "
        "not committed).",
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
    if args.command == "tune":
        print(_tune_screening(args) if args.stage == "screening" else _tune_extraction(args))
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
        # Registry results and abstracts only; the Tuning Run reads full text too (ADR-0025).
        retriever=Retriever([ClinicalTrialsGovResults(), PubMedAbstracts(pubmed)]),
        ran_on=datetime.now(UTC).date(),
        checkpoint=Checkpoint(args.checkpoint or CHECKPOINTS / args.back_test_set.stem),
    )
    print(write_back_test_report(result, args.results))


def _tune_extraction(args: argparse.Namespace) -> Path:
    """Every refusal comes before anything is fetched or asked."""
    lma, studies = args.living_meta_analysis, args.studies
    prompt_set = extraction.PROMPT_SETS.get(args.prompt_set)
    refuse_unlocked_held_out(prompt_set, studies)
    if studies == "held-out":
        refuse_second_held_out(args.results, lma)
    state = EvidenceStore(args.evidence).load(lma)
    pubmed = PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)
    references = extraction_references(state, studies, REFERENCE, BACK_TESTS, pubmed)
    replies = args.replies or CHECKPOINTS / "tuning" / lma / f"extraction--{prompt_set.id}.jsonl"
    result = run_extraction_tuning(
        state.definition,
        references,
        prompt_set,
        RecordedReplies(replies, _capped_llm(args.spend_log)),
        best_open_source(pubmed),
        datetime.now(UTC).date(),
        studies=studies,
    )
    return write_extraction_tuning_report(result, args.results, _code_version())


def _tune_screening(args: argparse.Namespace) -> Path:
    """Every refusal comes before anything is fetched or asked."""
    lma = args.living_meta_analysis
    prompt_set = screening.PROMPT_SETS.get(args.prompt_set)
    folder = REFERENCE / lma
    reference = read_reference_set(folder)
    if any(reference.batch(n).held_out for n in args.batches):
        refuse_second_screening_held_out(args.results, lma)
    definition = EvidenceStore(args.evidence).load(lma).definition
    if definition.eligibility_rule is None:
        raise BenchmarkError(f"{lma} has no eligibility rule to screen with")
    replies = args.replies or CHECKPOINTS / "tuning" / lma / f"screening--{prompt_set.id}.jsonl"
    result = run_screening_tuning(
        read_record_snapshot(folder),
        reference,
        definition.eligibility_rule,
        prompt_set,
        args.batches,
        fetchers=_search_sources(),
        llm=RecordedReplies(replies, _capped_llm(args.spend_log)),
        ran_on=datetime.now(UTC).date(),
        at_a_time=args.at_a_time,
    )
    return write_screening_tuning_report(result, args.results, _code_version())


def _numbers(text: str) -> list[int]:
    try:
        return [int(part) for part in text.split(",") if part.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a list of Batch numbers: {text!r}") from None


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
        Decimal(os.environ.get("LLM_BENCHMARK_CAP_USD") or DEFAULT_BENCHMARK_CAP_USD),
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
