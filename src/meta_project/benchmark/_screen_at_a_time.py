"""Screen records a few at a time with any screening Prompt Set, as the Tuning Run
(ADR-0027) and the Seed-study check (ADR-0029) do. Neither writes evidence, so records need
not be screened one after another as the daily run screens them."""

from collections.abc import Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import date
from itertools import islice

from meta_project import screening
from meta_project.evidence import DateRange, LedgerEntry
from meta_project.llm import LlmClient
from meta_project.search import Record


def screen_at_a_time(
    records: Sequence[Record],
    *,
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
