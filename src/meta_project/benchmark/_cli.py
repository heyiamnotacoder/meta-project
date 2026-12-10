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
from meta_project.benchmark._batches import read_batches, split_into_batches, write_batches
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._extraction_differences import (
    CHECK_LIST_FILE,
    VERDICTS_FILE,
    compare_extractions,
    read_extraction_check_list,
    write_extraction_check_list,
)
from meta_project.benchmark._extraction_plan import (
    plan_reference_extraction,
    read_extraction_plan,
    trials_in_network,
    write_extraction_plan,
    write_source_texts,
)
from meta_project.benchmark._extraction_references import extraction_references, tuning_network
from meta_project.benchmark._extraction_settling import (
    agent_verdict_sample,
    read_extraction_verdicts,
    settle_extraction,
    stale_verdicts,
    write_settled_extraction,
)
from meta_project.benchmark._extraction_tuning import (
    SPLITS,
    refuse_unlocked_held_out,
    run_extraction_tuning,
)
from meta_project.benchmark._extractors import (
    EXTRACTOR_NAMES,
    Extractor,
    check_extractions,
    extractor_folder,
    read_extractor,
)
from meta_project.benchmark._paths import REPO_ROOT
from meta_project.benchmark._reconcile import Reviewer, reconcile, write_check_list
from meta_project.benchmark._record_snapshot import (
    read_record_snapshot,
    snapshot_living_meta_analysis,
)
from meta_project.benchmark._recorded_replies import RecordedReplies
from meta_project.benchmark._reference_set import (
    SignOff,
    check_decisions,
    read_decisions,
    read_reference_set,
    write_reference_set,
)
from meta_project.benchmark._report import (
    build_benchmark_site_data,
    write_back_test_report,
    write_benchmark_run_report,
)
from meta_project.benchmark._run import run_benchmark
from meta_project.benchmark._screening_tuning import batch_numbered, run_screening_tuning
from meta_project.benchmark._seed_study_check import run_seed_study_check
from meta_project.benchmark._settle import settle_folder
from meta_project.benchmark._tuning_report import (
    refuse_second_held_out,
    refuse_second_screening_held_out,
    write_extraction_tuning_report,
    write_screening_tuning_report,
    write_seed_study_check_report,
)
from meta_project.benchmark._worklist import WORKLIST_CHUNK, worklist_chunks, write_worklist
from meta_project.evidence import EvidenceStore, LivingMetaAnalysisDefinition
from meta_project.llm import SpendCappedClient, SpendLog, client_for_backend
from meta_project.retrieval import (
    ClinicalTrialsGovResults,
    DoclingConverter,
    EuropePmcArticles,
    NoSourceTextError,
    OpenAccessPdf,
    PmcFullText,
    Retriever,
    SourceTextProvider,
    best_open_source,
)
from meta_project.search import ClinicalTrialsGovSource, EuropePmcSource, PubMedSource

REFERENCE = Path("benchmark/reference")
"""Where each Living Meta-analysis's Record Snapshot is committed (#91), and beside it its
Reference Set (#92) and reference extraction (#98)."""
WORKLISTS = Path("benchmark/worklists")
"""Where reviewers' worklists are written: they hold abstracts, so git ignores them."""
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
    sign_off = commands.add_parser(
        "sign-off",
        help="Settle the check list with the Maintainer's verdicts (maintainer.jsonl) and "
        "write the signed-off Reference Set (once). With --check, write nothing.",
    )
    sign_off.add_argument("reference", type=Path, help="The snapshot's folder.")
    sign_off.add_argument("--by", required=True, help="Who signs it off: the Maintainer.")
    sign_off.add_argument("--on", type=date.fromisoformat, required=True, help="YYYY-MM-DD.")
    sign_off.add_argument("--check", action="store_true", help="Check only; write nothing.")
    split = commands.add_parser(
        "split",
        help="Split a signed-off Reference Set into Batches of 200, a fifth held out (once).",
    )
    split.add_argument("reference", type=Path, help="The Reference Set's folder.")
    split.add_argument("--seed", type=int, required=True)
    plan = commands.add_parser(
        "reference-extraction-plan",
        help="Plan the Reference Extraction (once): a study for each reference-included trial "
        "new to the network, the record to extract it from, tuning or held out by its Batch.",
    )
    plan.add_argument("reference", type=Path, help="The Reference Set's folder.")
    plan.add_argument(
        "--seed-trials",
        type=Path,
        help="Registry IDs of Seed trials whose study files carry none (one per line, # for "
        "comments); the evidence store's own Seed studies are read for theirs.",
    )
    sources = commands.add_parser(
        "reference-extraction-sources",
        help="Write each planned study's source text, as the daily run retrieves it, for the "
        "extractors, and stamp its hash in the plan (texts are not committed).",
    )
    sources.add_argument("reference", type=Path, help="The Reference Set's folder.")
    sources.add_argument("--out", type=Path, help="Default: benchmark/worklists/extraction/<lma>/.")
    check_extraction = commands.add_parser(
        "check-extractions",
        help="Check an extractor's study files against the plan and the network.",
    )
    check_extraction.add_argument("reference", type=Path, help="The Reference Set's folder.")
    check_extraction.add_argument("extractor", type=Path, help="The extractor's folder.")
    check_extraction.add_argument(
        "--partial", action="store_true", help="Leave out studies not extracted yet."
    )
    compare = commands.add_parser(
        "compare-extractions",
        help="List every difference between two extractors (extraction-check-list.md/.json).",
    )
    compare.add_argument("reference", type=Path, help="The Reference Set's folder.")
    sign_off_extraction = commands.add_parser(
        "sign-off-extraction",
        help=f"Settle every difference with its verdict ({VERDICTS_FILE}) and write the "
        "settled studies (once). With --check, write nothing and list a sample of the "
        "agent's verdicts for the Maintainer to spot-check.",
    )
    sign_off_extraction.add_argument("reference", type=Path, help="The Reference Set's folder.")
    sign_off_extraction.add_argument("--by", required=True, help="The Maintainer.")
    sign_off_extraction.add_argument(
        "--on", type=date.fromisoformat, required=True, help="YYYY-MM-DD."
    )
    sign_off_extraction.add_argument(
        "--check", action="store_true", help="Check only; write nothing."
    )
    tune = commands.add_parser(
        "tune",
        help="Score a Prompt Set on fixed records or studies (a Tuning Run, ADR-0025), with "
        "the real models; run by hand from a Claude Code session with LLM_BACKEND=claude-code.",
    )
    stages = tune.add_subparsers(dest="tuned", required=True)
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
    tune_seed = stages.add_parser(
        "seed-studies",
        help="Screen the PubMed reports of every study a back-test set's Seed included with a "
        "screening Prompt Set: prompt tuning's regression check (#96).",
    )
    tune_seed.add_argument("back_test_set", type=Path)
    tune_seed.add_argument("--prompt-set", required=True, help="Its id, such as screening-2.")
    tune_seed.add_argument(
        "--at-a-time", type=int, default=4, help="Records screened at once (default 4)."
    )
    tune_seed.add_argument(
        "--replies",
        type=Path,
        help="File that keeps every model reply (default: benchmark/checkpoints/tuning/<lma>/"
        "screening--<prompt set>.jsonl, the Tuning Run's, not committed).",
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
    if args.command == "reference-worklist":
        return _reference_worklist(args)
    if args.command == "reference-full-text":
        return _reference_full_text(args)
    if args.command == "check-decisions":
        return _check_decisions(args)
    if args.command == "reconcile":
        return _reconcile(args)
    if args.command == "sign-off":
        return _sign_off(args)
    if args.command == "split":
        return _split(args)
    if args.command == "reference-extraction-plan":
        return _plan_extraction(args)
    if args.command == "reference-extraction-sources":
        return _extraction_sources(args)
    if args.command == "check-extractions":
        return _check_extractions(args)
    if args.command == "compare-extractions":
        return _compare_extractions(args)
    if args.command == "sign-off-extraction":
        return _sign_off_extraction(args)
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
        tuners = {
            "screening": _tune_screening,
            "extraction": _tune_extraction,
            "seed-studies": _tune_seed_studies,
        }
        print(tuners[args.tuned](args))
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
        retriever=best_open_source(pubmed),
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
    try:
        found = Retriever(providers).retrieve(frozen.screened())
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


def _sign_off(args: argparse.Namespace) -> None:
    reference = settle_folder(args.reference, SignOff(args.by, args.on))
    included_records = sum(d.decision == "include" for d in reference.decisions)
    summary = (
        f"{reference.living_meta_analysis_id}: {len(reference.decisions)} records, "
        f"{included_records} included records in {len(reference.included_studies)} studies"
    )
    if args.check:
        print(f"{summary}; nothing written (--check)")
        return
    print(f"{summary} -> {write_reference_set(reference, args.reference)}")


def _split(args: argparse.Namespace) -> None:
    batches = split_into_batches(
        read_reference_set(args.reference), read_record_snapshot(args.reference), seed=args.seed
    )
    print(f"{len(batches.batches)} Batches -> {write_batches(batches, args.reference)}")


def _plan_extraction(args: argparse.Namespace) -> None:
    folder: Path = args.reference
    reference = read_reference_set(folder)
    state = EvidenceStore(args.evidence).load(reference.living_meta_analysis_id)
    in_network = trials_in_network(state.studies, args.seed_trials)
    plan = plan_reference_extraction(
        reference, read_batches(folder), read_record_snapshot(folder), in_network
    )
    held_out = sum(s.split == "held-out" for s in plan.studies)
    print(
        f"{len(plan.studies)} studies ({held_out} held out), {len(plan.left_out)} trials left "
        f"out -> {write_extraction_plan(plan, folder)}"
    )


def _extraction_sources(args: argparse.Namespace) -> None:
    folder: Path = args.reference
    plan = read_extraction_plan(folder)
    out = args.out or WORKLISTS / "extraction" / plan.living_meta_analysis_id
    pubmed = PubMedSource(api_key=os.environ.get("NCBI_API_KEY") or None)
    changed = write_source_texts(
        folder, read_record_snapshot(folder), best_open_source(pubmed), out
    )
    for problem in changed:
        print(f"{problem.study}: {problem.now}")
    print(f"{len(plan.studies)} studies, {len(changed)} with a problem -> {out}")


def _definition(args: argparse.Namespace, folder: Path) -> LivingMetaAnalysisDefinition:
    lma = read_extraction_plan(folder).living_meta_analysis_id
    return EvidenceStore(args.evidence).load(lma).definition


def _check_extractions(args: argparse.Namespace) -> None:
    folder: Path = args.reference
    plan = read_extraction_plan(folder)
    problems = check_extractions(
        plan, _definition(args, folder), read_record_snapshot(folder), args.extractor, args.partial
    )
    for problem in problems:
        print(problem)
    if problems:
        raise SystemExit(f"{len(problems)} problems in {args.extractor}")
    print(f"{args.extractor}: {'no problems so far' if args.partial else 'complete'}")


def _compare_extractions(args: argparse.Namespace) -> None:
    folder: Path = args.reference
    first, second = _extractors(args, folder)
    differences = compare_extractions(read_extraction_plan(folder), first, second)
    if (folder / f"{CHECK_LIST_FILE}.json").exists():
        settled_from = read_extraction_check_list(folder)
        verdicts = read_extraction_verdicts(folder / VERDICTS_FILE)
        if stale := stale_verdicts(settled_from, differences, verdicts):
            raise SystemExit(
                f"settle these again first (their difference changed): {', '.join(stale)}"
            )
    print(f"{len(differences)} differences -> {write_extraction_check_list(differences, folder)}")


def _sign_off_extraction(args: argparse.Namespace) -> None:
    folder: Path = args.reference
    first, second = _extractors(args, folder)
    verdicts = read_extraction_verdicts(folder / VERDICTS_FILE)
    settled = settle_extraction(
        read_extraction_plan(folder), first, second, read_extraction_check_list(folder), verdicts
    )
    summary = f"{len(settled.studies)} settled studies, {len(settled.treatments)} new Treatments"
    if args.check:
        for verdict in agent_verdict_sample(verdicts):
            print(f"sample\t{verdict.item}\t{verdict.take}\t{verdict.note}")
        print(f"{summary}; nothing written (--check)")
        return
    print(f"{summary} -> {write_settled_extraction(settled, folder, SignOff(args.by, args.on))}")


def _extractors(args: argparse.Namespace, folder: Path) -> tuple[Extractor, Extractor]:
    plan, definition = read_extraction_plan(folder), _definition(args, folder)
    snapshot = read_record_snapshot(folder)
    first, second = (
        read_extractor(extractor_folder(folder, n), plan, definition, snapshot)
        for n in EXTRACTOR_NAMES
    )
    return first, second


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
        tuning_network(state.definition, REFERENCE),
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
    split = read_batches(folder)
    if any(batch_numbered(split, n).held_out for n in args.batches):
        refuse_second_screening_held_out(args.results, lma)
    rule, replies = _screening_inputs(args, lma, prompt_set)
    result = run_screening_tuning(
        read_record_snapshot(folder),
        read_reference_set(folder),
        split,
        rule,
        prompt_set,
        args.batches,
        fetchers=_search_sources(),
        llm=RecordedReplies(replies, _capped_llm(args.spend_log)),
        ran_on=datetime.now(UTC).date(),
        at_a_time=args.at_a_time,
    )
    return write_screening_tuning_report(result, args.results, _code_version())


def _screening_inputs(
    args: argparse.Namespace, lma: str, prompt_set: screening.PromptSet
) -> tuple[str, Path]:
    """The Living Meta-analysis's eligibility rule, and the file that keeps the replies:
    by default the Prompt Set's own, which the Tuning Run and the Seed-study check share."""
    rule = EvidenceStore(args.evidence).load(lma).definition.eligibility_rule
    if rule is None:
        raise BenchmarkError(f"{lma} has no eligibility rule to screen with")
    default = CHECKPOINTS / "tuning" / lma / f"screening--{prompt_set.id}.jsonl"
    return rule, args.replies or default


def _tune_seed_studies(args: argparse.Namespace) -> Path:
    back_test = load_back_test_set(args.back_test_set)
    lma = back_test.living_meta_analysis_id
    prompt_set = screening.PROMPT_SETS.get(args.prompt_set)
    rule, replies = _screening_inputs(args, lma, prompt_set)
    check = run_seed_study_check(
        back_test,
        rule,
        prompt_set,
        pubmed=_search_sources()["pubmed"],
        llm=RecordedReplies(replies, _capped_llm(args.spend_log)),
        ran_on=datetime.now(UTC).date(),
        at_a_time=args.at_a_time,
    )
    return write_seed_study_check_report(check, args.results, _code_version())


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
