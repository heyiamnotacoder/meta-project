"""The monthly spending cap: a spend log, and a client that checks it before every call."""

import json
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from meta_project.llm._pricing import cost, most_it_could_cost
from meta_project.llm._types import (
    LlmCallsExhausted,
    LlmClient,
    LlmError,
    LlmReply,
    LlmRequest,
    Usage,
)

DEFAULT_MONTHLY_CAP_USD = Decimal("50")
"""Spec #1: the monthly LLM spending cap starts at $50. The hand-run Benchmark has its own
cap and log (ADR-0027), so tuning can't stop the daily run."""


class SpendingCapReached(LlmCallsExhausted):
    """The next call could take this month's spend over the cap, so it was not made."""

    def __init__(self, month: str, spent: Decimal, cap: Decimal, next_call: Decimal) -> None:
        super().__init__(
            f"LLM spending cap reached for {month}: ${spent:.2f} spent of ${cap:.2f}, "
            f"and the next call could cost up to ${next_call:.2f}"
        )
        self.month, self.spent, self.cap, self.next_call = month, spent, cap, next_call


@dataclass(frozen=True)
class SpendEntry:
    at: datetime
    model: str
    subject: str
    usage: Usage
    usd: Decimal


class SpendLog:
    """`<folder>/<YYYY-MM>.jsonl`, one line per call, appended as each call returns."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._totals: dict[str, Decimal] = {}
        """Each month's total, read from its file once. Runs never overlap (ADR-0006), so
        nothing else appends to the file while this process holds it."""

    def month_total(self, month: str) -> Decimal:
        if month not in self._totals:
            path = self._path(month)
            lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
            self._totals[month] = sum(
                (Decimal(json.loads(line)["usd"]) for line in lines if line), Decimal(0)
            )
        return self._totals[month]

    def record(self, entry: SpendEntry) -> None:
        month = month_of(entry.at)
        total = self.month_total(month)
        # One flat line: when, who, what about, the token counts, and the cost.
        line = {
            "at": entry.at.isoformat(),
            "model": entry.model,
            "subject": entry.subject,
            **asdict(entry.usage),
            "usd": str(entry.usd),
        }
        path = self._path(month)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(line) + "\n")
        self._totals[month] = total + entry.usd

    def _path(self, month: str) -> Path:
        return self._folder / f"{month}.jsonl"


def month_of(moment: datetime) -> str:
    return moment.strftime("%Y-%m")


class SpendCappedClient:
    """An `LlmClient` that refuses any call that could take the month over `cap_usd`.

    Safe to call from several threads at once (a Tuning Run screens a few records at a
    time, #94): a call under way counts at the most it could cost until it is billed."""

    def __init__(
        self,
        inner: LlmClient,
        log: SpendLog,
        cap_usd: Decimal,
        now: Callable[[], datetime],
    ) -> None:
        self._inner, self._log, self._cap, self._now = inner, log, cap_usd, now
        self._lock = threading.Lock()
        self._under_way = Decimal(0)

    def complete_json(self, request: LlmRequest) -> LlmReply:
        next_call = most_it_could_cost(request)
        with self._lock:
            month = month_of(self._now())
            spent = self._log.month_total(month) + self._under_way
            if spent + next_call > self._cap:
                raise SpendingCapReached(month, spent, self._cap, next_call)
            self._under_way += next_call
        try:
            reply = self._inner.complete_json(request)
        except LlmError as error:
            # Billed even though the answer is unusable (a refusal, or cut off at max_tokens).
            self._record(request, request.model, error.usage, next_call)
            raise
        except BaseException:
            with self._lock:
                self._under_way -= next_call
            raise
        self._record(request, reply.model, reply.usage, next_call)
        return reply

    def _record(
        self, request: LlmRequest, answered_by: str, usage: Usage, reserved: Decimal
    ) -> None:
        try:
            entry = SpendEntry(
                self._now(), answered_by, request.subject, usage, cost(request.model, usage)
            )
        except BaseException:
            with self._lock:
                self._under_way -= reserved
            raise
        with self._lock:
            # In one step, so no other call sees the spend counted twice or not at all.
            self._under_way -= reserved
            self._log.record(entry)
