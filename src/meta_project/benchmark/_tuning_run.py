"""The screening Tuning Run (#94, ADR-0025): a screening Prompt Set run on chosen Batches of
a Living Meta-analysis's Record Snapshot and scored against its Reference Set.

Unlike a back-test (ADR-0008) it runs no search: the records are the snapshot's, so two
runs see the same records and differ only in the Prompt Set. It writes nothing to the
evidence store. Each record's result is saved as it returns, so a run stopped by the plan's
usage limit or the Spending Cap carries on where it stopped.
"""

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from datetime import date
from itertools import islice
from pathlib import Path
from typing import Protocol

from meta_project import screening
from meta_project.benchmark._back_test_set import BenchmarkError
from meta_project.benchmark._checkpoint import Checkpoint
from meta_project.benchmark._record_snapshot import RecordSnapshot
from meta_project.benchmark._reference_set import Batch, ReferenceSet, SignOff
from meta_project.benchmark._scoring import ScreeningScore, StageRates, score_screening
from meta_project.evidence import DateRange, LedgerEntry
from meta_project.llm import LlmClient
from meta_project.search import RECORD_KINDS, Record, RecordFetcher, RecordKind

_CHANGED, _UNAVAILABLE = "changed", "unavailable"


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
class TuningResult:
    living_meta_analysis_id: str
    prompt_set: screening.PromptSet
    prompt_set_locked: bool
    batches: tuple[int, ...]
    held_out: bool
    """Whether these are Held-out Batches: then this is their one run (#97)."""
    ran_on: date
    code_version: str | None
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


class HeldOutRuns(Protocol):
    """Where a Living Meta-analysis's held-out run, once made, is found."""

    def held_out_report(self, living_meta_analysis_id: str) -> Path | None: ...


def run_screening_tuning(
    snapshot: RecordSnapshot,
    reference: ReferenceSet,
    eligibility_rule: str,
    prompt_set: screening.PromptSet,
    batches: Sequence[int],
    *,
    fetchers: Mapping[str, RecordFetcher],
    llm: LlmClient,
    run_folder: Path,
    reports: HeldOutRuns,
    ran_on: date,
    at_a_time: int = 1,
    code_version: str | None = None,
) -> TuningResult:
    """Screen every record of `batches` with `prompt_set`, `at_a_time` records at once,
    and score them against the Reference Set. Records `run_folder` already holds are not
    screened again; the run refuses a folder of another run.

    Held-out Batches are run all together and alone, only with a locked Prompt Set, once."""
    lma = reference.living_meta_analysis_id
    if snapshot.living_meta_analysis_id != lma:
        raise BenchmarkError(
            f"the Record Snapshot is {snapshot.living_meta_analysis_id}'s, the Reference Set "
            f"{lma}'s"
        )
    numbers = tuple(sorted(set(batches)))
    if not numbers:
        raise BenchmarkError("name at least one Batch")
    chosen = [reference.batch(n) for n in numbers]
    held_out = _check_held_out(chosen, reference.batches, prompt_set, lma, reports)
    keys = [key for batch in chosen for key in batch.records]
    frozen = {r.key: r for r in snapshot.records}
    if missing := [k for k in keys if k not in frozen]:
        raise BenchmarkError(f"the Batches name records the snapshot lacks: {missing[:5]}")

    checkpoint = Checkpoint(run_folder, kind="tuning run")
    done = {
        e.record.id: e
        for e in checkpoint.resume(
            {
                "livingMetaAnalysis": lma,
                "promptSet": prompt_set.id,
                "promptSetFingerprint": prompt_set.fingerprint(),
                "eligibilityRule": eligibility_rule,
                "batches": list(numbers),
                "snapshotTakenOn": snapshot.taken_on.isoformat(),
            }
        )
    }
    window = DateRange(snapshot.searched_from, snapshot.through)
    todo = replace(snapshot, records=tuple(frozen[k] for k in keys if k not in done))
    loaded = todo.load(fetchers)
    seen_as = {k: _CHANGED for k in loaded.changed} | {k: _UNAVAILABLE for k in loaded.unavailable}

    def save(entries: Sequence[LedgerEntry]) -> None:
        """Keep each record's entry, and how its abstract differed when it was screened."""
        checkpoint.append(entries)
        checkpoint.note(
            [
                {"record": e.record.id, "abstract": seen_as[e.record.id]}
                for e in entries
                if e.record.id in seen_as
            ]
        )
        done.update((e.record.id, e) for e in entries)

    _screen(loaded.records, eligibility_rule, prompt_set, llm, ran_on, window, at_a_time, save)

    ledger = tuple(done[k] for k in keys)
    scored = reference.only(keys)
    notes = checkpoint.notes()
    return TuningResult(
        living_meta_analysis_id=lma,
        prompt_set=prompt_set,
        prompt_set_locked=screening.PROMPT_SETS.is_locked(prompt_set),
        batches=numbers,
        held_out=held_out,
        ran_on=ran_on,
        code_version=code_version,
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
        abstracts_changed=_noted(notes, _CHANGED, keys),
        abstracts_unavailable=_noted(notes, _UNAVAILABLE, keys),
    )


def _check_held_out(
    chosen: Sequence[Batch],
    every: Sequence[Batch],
    prompt_set: screening.PromptSet,
    lma: str,
    reports: HeldOutRuns,
) -> bool:
    """Whether this is the held-out run, refusing it unless it is the one allowed: every
    Held-out Batch together, alone, with a locked Prompt Set, and only once."""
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
    if (earlier := reports.held_out_report(lma)) is not None:
        raise BenchmarkError(
            f"{lma}'s Held-out Batches were already scored ({earlier}); they are scored once"
        )
    return True


def _screen(
    records: Sequence[Record],
    rule: str,
    prompt_set: screening.PromptSet,
    llm: LlmClient,
    today: date,
    window: DateRange,
    at_a_time: int,
    save: Callable[[Sequence[LedgerEntry]], None],
) -> None:
    """Screen up to `at_a_time` records at once, in order, saving each as it returns. When
    one fails (the usage limit, the Spending Cap, a broken command), the others under way
    are saved and no more are started; then the failure stops the run."""
    if at_a_time < 1:
        raise BenchmarkError("screen at least one record at a time")
    waiting = iter(records)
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
                    save(future.result())
                except Exception as error:
                    failure = failure or error
            if failure is None:
                running |= start(len(finished))
    if failure is not None:
        raise failure


def _kind_score(
    kind: RecordKind, ledger: Sequence[LedgerEntry], reference: ReferenceSet
) -> KindScore:
    score = score_screening(ledger, reference)
    return KindScore(kind, score.records_screened, score.records_held_for_human, score.specificity)


def _noted(notes: Sequence[Mapping[str, str]], what: str, keys: Sequence[str]) -> tuple[str, ...]:
    found = {n["record"] for n in notes if n["abstract"] == what}
    return tuple(k for k in keys if k in found)
