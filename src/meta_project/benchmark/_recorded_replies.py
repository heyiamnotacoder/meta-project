"""Every model reply a Tuning Run gets, kept on disk as it comes back, so a stopped run
carries on without asking the model anything twice (#89, ADR-0025).

A run on a Claude subscription can be stopped by the plan's usage limit (ADR-0020), and one
on an API key by the Spending Cap (ADR-0006). The replies are kept by what was asked: the
whole request the model is sent (model, effort, system text, prompt and output schema), so
a reply is reused only for exactly the same request. A changed Prompt Set, definition or
source text asks again. A model that gave no usable answer is kept too, so a rerun scores
the same answer instead of asking again for a better one.
"""

import hashlib
import json
import threading
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from meta_project.llm import LlmClient, LlmError, LlmRefusalError, LlmReply, LlmRequest, Usage

_NOT_SENT = frozenset({"subject"})
"""`LlmRequest` fields that only label a call and never reach the model."""


class RecordedReplies:
    """An `LlmClient` that answers a request it has already seen from `path` (JSON lines,
    one per reply) and asks `model` only for new ones, adding each answer as it comes.

    Safe to call from several threads at once (the screening Tuning Run screens a few
    records at a time, ADR-0027)."""

    def __init__(self, path: Path, model: LlmClient) -> None:
        self.path = path
        self._model = model
        self._replies = _read(path)
        self._lock = threading.Lock()
        self.asked = 0
        """Requests this run sent to the model (not answered from `path`)."""

    def complete_json(self, request: LlmRequest) -> LlmReply:
        key = request_key(request)
        with self._lock:
            kept = self._replies.get(key)
            if kept is None:
                self.asked += 1
        if kept is not None:
            return _answer(kept)
        try:
            reply = self._model.complete_json(request)
        except LlmError as error:
            self._keep(key, request.subject, _failure(error))
            raise
        self._keep(key, request.subject, {"reply": _reply(reply)})
        return reply

    def _keep(self, key: str, subject: str, line: Mapping[str, Any]) -> None:
        entry = {"request": key, "subject": subject, **line}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self._replies[key] = entry


def request_key(request: LlmRequest) -> str:
    """A hash of everything the request sends the model."""
    sent = {k: v for k, v in asdict(request).items() if k not in _NOT_SENT}
    canonical = json.dumps(sent, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read(path: Path) -> dict[str, dict[str, Any]]:
    """Every kept reply. A last line cut off by a killed run is dropped (its call is made
    again), and the file is trimmed to its whole lines so later replies append cleanly."""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    entries = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            if number != len(lines):
                raise
            path.write_text("".join(f"{kept}\n" for kept in lines[:-1]), encoding="utf-8")
    return {entry["request"]: entry for entry in entries}


def _reply(reply: LlmReply) -> dict[str, Any]:
    return {"data": dict(reply.data), "model": reply.model, "usage": asdict(reply.usage)}


def _failure(error: LlmError) -> dict[str, Any]:
    return {"error": str(error), "refused": isinstance(error, LlmRefusalError)}


def _answer(entry: Mapping[str, Any]) -> LlmReply:
    """The kept answer. Its usage is reported as nothing: a kept reply costs no call."""
    if "error" in entry:
        failure = LlmRefusalError if entry["refused"] else LlmError
        raise failure(entry["error"])
    reply = entry["reply"]
    return LlmReply(reply["data"], reply["model"], Usage())
