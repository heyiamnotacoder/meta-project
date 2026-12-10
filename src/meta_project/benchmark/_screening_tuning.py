"""The screening Tuning Run (#94, ADR-0025, ADR-0027): any screening Prompt Set run on chosen
Batches of a Living Meta-analysis's Record Snapshot and scored against its Reference Set.

Unlike a back-test (ADR-0008) it runs no search: the records are the snapshot's, so two
runs see the same records and differ only in the Prompt Set. It writes nothing to the
evidence store. The caller passes the model wrapped in `RecordedReplies`, so a run stopped
by the plan's usage limit or the Spending Cap carries on without asking anything twice.
"""

from collections.abc import Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from datetime import date
from itertools import islice

from meta_project import screening
from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._batches import Batch, Batches
from meta_project.benchmark._record_snapshot import RecordSnapshot
from meta_project.benchmark._reference_set import ReferenceSet, SignOff
from meta_project.benchmark._scoring import ScreeningScore, StageRates, score_screening
from meta_project.evidence import DateRange, LedgerEntry
from meta_project.llm import LlmClient
from meta_project.search import RECORD_KINDS, Record, RecordFetcher, RecordKind


@dataclass(frozen=True)
class KindScore:
    """The record-level figures for one kind of record. A snapshot keeps Registry Results
    the daily run would drop once it includes the trial's article (ADR-0024), so they are
    reported apart."""

    kind: RecordKind
    records_screened: int
    records_held_for_human: int
    specificity: StageRates


@dataclass(frozen=True)
class ScreeningTuningResult:
    living_meta_analysis_id: str
    prompt_set: screening.PromptSet
    prompt_set_locked: bool
    batches: tuple[int, ...]
    held_out: bool
    """Whether these are the Held-out Batches: then this is their one run (#97)."""
    ran_on: date
    snapshot_window: DateRange
    snapshot_taken_on: date
    reference_signed_off: SignOff | None
    ledger: tuple[LedgerEntry, ...]
    """What the Prompt Set decided, one entry per record, in Batch order. Never evidence."""
    score: ScreeningScore
    by_record_kind: tuple[KindScore, ...]
    abstracts_changed: tuple[str, ...]
    """Records whose abstract no longer matches the snapshot's hash: screened on today's."""
    abstracts_unavailable: tuple[str, ...]
    """Records their source no longer has: screened on the title alone."""


def run_screening_tuning(
    snapshot: RecordSnapshot,
    reference: ReferenceSet,
    split: Batches,
    eligibility_rule: str,
    prompt_set: screening.PromptSet,
    batches: Sequence[int],
    *,
    fetchers: Mapping[str, RecordFetcher],
    llm: LlmClient,
    ran_on: date,
    at_a_time: int = 1,
) -> ScreeningTuningResult:
    """Screen every record of `batches` with `prompt_set`, up to `at_a_time` records at
    once, and score them against the Reference Set, split into Batches by `split`.

    The Held-out Batches are run all together and alone, and only with a locked Prompt Set;
    that they are run once is the report writer's to refuse (`refuse_second_screening_held_out`).
    Every refusal comes before anything is fetched or asked."""
    lma = reference.living_meta_analysis_id
    if snapshot.living_meta_analysis_id != lma:
        raise BenchmarkError(
            f"the Record Snapshot is {snapshot.living_meta_analysis_id}'s, the Reference Set "
            f"{lma}'s"
        )
    if split.living_meta_analysis_id != lma:
        raise BenchmarkError(
            f"the Batches are {split.living_meta_analysis_id}'s, the Reference Set {lma}'s"
        )
    if at_a_time < 1:
        raise BenchmarkError("screen at least one record at a time")
    numbers = tuple(sorted(set(batches)))
    if not numbers:
        raise BenchmarkError("name at least one Batch")
    chosen = [batch_numbered(split, n) for n in numbers]
    held_out = _check_held_out(chosen, split.batches, prompt_set)
    keys = [key for batch in chosen for key in batch.records]
    frozen = {r.key: r for r in snapshot.records}
    if missing := [k for k in keys if k not in frozen]:
        raise BenchmarkError(f"the Batches name records the snapshot lacks: {missing[:5]}")
    decided = {d.key for d in reference.decisions}
    if undecided := [k for k in keys if k not in decided]:
        raise BenchmarkError(
            f"the Batches name records the Reference Set never decided: {undecided[:5]}"
        )

    loaded = replace(snapshot, records=tuple(frozen[k] for k in keys)).load(fetchers)
    window = DateRange(snapshot.searched_from, snapshot.through)
    screened = {
        e.record.id: e
        for e in screen_at_a_time(
            loaded.records, eligibility_rule, prompt_set, llm, ran_on, window, at_a_time
        )
    }
    ledger = tuple(screened[k] for k in keys)
    scored = reference.only(keys)
    return ScreeningTuningResult(
        living_meta_analysis_id=lma,
        prompt_set=prompt_set,
        prompt_set_locked=screening.PROMPT_SETS.is_locked(prompt_set),
        batches=numbers,
        held_out=held_out,
        ran_on=ran_on,
        snapshot_window=window,
        snapshot_taken_on=snapshot.taken_on,
        reference_signed_off=reference.signed_off,
        ledger=ledger,
        score=score_screening(ledger, scored),
        by_record_kind=tuple(
            _kind_score(kind, [e for e in ledger if e.record.kind == kind], scored)
            for kind in RECORD_KINDS
            if any(e.record.kind == kind for e in ledger)
        ),
        abstracts_changed=loaded.changed,
        abstracts_unavailable=loaded.unavailable,
    )


def batch_numbered(split: Batches, number: int) -> Batch:
    for batch in split.batches:
        if batch.number == number:
            return batch
    known = ", ".join(str(b.number) for b in split.batches)
    raise BenchmarkError(f"{split.living_meta_analysis_id} has no Batch {number} ({known})")


def _check_held_out(
    chosen: Sequence[Batch], every: Sequence[Batch], prompt_set: screening.PromptSet
) -> bool:
    """Whether this is the held-out run, refusing it unless it is the one allowed: every
    Held-out Batch together, alone, with a locked Prompt Set."""
    kinds = {batch.held_out for batch in chosen}
    if kinds == {True, False}:
        raise BenchmarkError(
            "Held-out Batches are scored apart from tuning Batches: name only one kind"
        )
    if True not in kinds:
        return False
    held_out = sorted(b.number for b in every if b.held_out)
    if sorted(b.number for b in chosen) != held_out:
        raise BenchmarkError(
            f"the held-out run scores every Held-out Batch together, once: name {held_out}"
        )
    if not screening.PROMPT_SETS.is_locked(prompt_set):
        raise BenchmarkError(
            f"{prompt_set.id} is not locked: Held-out Batches are scored only with a locked "
            "Prompt Set, so no candidate is ever tuned on them"
        )
    return True


def screen_at_a_time(
    records: Sequence[Record],
    rule: str,
    prompt_set: screening.PromptSet,
    llm: LlmClient,
    today: date,
    window: DateRange,
    at_a_time: int,
) -> list[LedgerEntry]:
    """Screen up to `at_a_time` records at once, in order. When one fails (the usage limit,
    the Spending Cap, a broken command), the others under way finish (their replies are
    kept) and no more are started; then the failure stops the run."""
    waiting = iter(records)
    screened: list[LedgerEntry] = []
    failure: Exception | None = None
    with ThreadPoolExecutor(max_workers=at_a_time) as pool:

        def start(count: int) -> set[Future[tuple[LedgerEntry, ...]]]:
            return {
                pool.submit(screening.screen, [r], rule, llm, today, window, prompt_set=prompt_set)
                for r in islice(waiting, count)
            }

        running = start(at_a_time)
        while running:
            finished, running = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                try:
                    screened.extend(future.result())
                except Exception as error:
                    failure = failure or error
            if failure is None:
                running |= start(len(finished))
    if failure is not None:
        raise failure
    return screened


def _kind_score(
    kind: RecordKind, ledger: Sequence[LedgerEntry], reference: ReferenceSet
) -> KindScore:
    score = score_screening(ledger, reference)
    return KindScore(kind, score.records_screened, score.records_held_for_human, score.specificity)
