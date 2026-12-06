"""`LlmClient` backed by the Claude Code command line, on a Claude subscription (ADR-0020).

Each request is one `claude -p` run with structured output, no tools and no settings, so
Claude Code is used only as the model. It runs signed in as whatever account the command
is signed in to: in a Claude Project's scheduled session, the user's own subscription.
"""

import json
import os
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from meta_project.llm._types import (
    LlmError,
    LlmRefusalError,
    LlmReply,
    LlmRequest,
    Usage,
    UsageLimitReached,
)

Run = Callable[[Sequence[str], str, Mapping[str, str]], subprocess.CompletedProcess[str]]
"""Runs a command with this stdin and environment, and returns what it printed."""

TIMEOUT_SECONDS = 15 * 60
"""Longer than any one extraction takes. Claude Code may wait out a short rate limit
itself, but a call that hangs past this fails that record rather than the whole day."""

_USAGE_LIMIT_SIGNS = ("usage limit", "hit your limit", "limit reached", "rate_limit")
"""How Claude Code words the plan's limit in a failed run's `result`."""


class ClaudeCodeClient:
    """Answers each request by running `claude -p --output-format json --json-schema`."""

    def __init__(self, run: Run | None = None, command: str = "claude") -> None:
        self._run = run or _run_in_empty_folder
        self._command = command

    def complete_json(self, request: LlmRequest) -> LlmReply:
        with tempfile.TemporaryDirectory() as scratch:
            system_prompt = Path(scratch) / "system-prompt.md"
            system_prompt.write_text(request.system, encoding="utf-8")
            args = [
                self._command,
                "-p",
                "--model", request.model,
                "--effort", request.effort,
                "--system-prompt-file", str(system_prompt),
                "--output-format", "json",
                "--json-schema", json.dumps(request.output_schema),
                # Only the model: no tools, no settings, MCP servers, skills or saved session.
                "--tools", "",
                "--setting-sources", "",
                "--strict-mcp-config",
                "--disable-slash-commands",
                "--no-session-persistence",
            ]  # fmt: skip
            env = {**os.environ, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(request.max_tokens)}
            try:
                done = self._run(args, request.prompt, env)
            except subprocess.TimeoutExpired as error:
                raise LlmError(f"Claude Code timed out on {request.subject}") from error
        return _reply(request, done)


def _reply(request: LlmRequest, done: subprocess.CompletedProcess[str]) -> LlmReply:
    try:
        printed: Any = json.loads(done.stdout)
    except json.JSONDecodeError as error:
        raise LlmError(
            f"Claude Code printed no result on {request.subject} "
            f"(exit {done.returncode}): {done.stderr.strip()[:500]}"
        ) from error
    if not isinstance(printed, dict):
        raise LlmError(f"Claude Code printed no result on {request.subject}")
    usage = _usage(printed.get("usage"))
    said = str(printed.get("result") or "")
    if printed.get("is_error") or done.returncode != 0:
        if printed.get("api_error_status") == 429 or any(
            sign in said.lower() for sign in _USAGE_LIMIT_SIGNS
        ):
            raise UsageLimitReached(said or "Claude usage limit reached")
        raise LlmError(f"Claude Code failed on {request.subject}: {said[:500]}", usage)
    if printed.get("stop_reason") == "refusal":
        raise LlmRefusalError(f"{request.model} declined to answer about {request.subject}", usage)
    data = printed.get("structured_output")
    if printed.get("stop_reason") == "max_tokens" and data is None:
        raise LlmError(f"{request.model} ran out of tokens on {request.subject}", usage)
    if not isinstance(data, dict):
        raise LlmError(f"{request.model} returned no JSON object on {request.subject}", usage)
    return LlmReply(data=data, model=_answered_by(request.model, printed), usage=usage)


def _usage(reported: object) -> Usage:
    if not isinstance(reported, dict):
        return Usage()
    return Usage(
        input_tokens=int(reported.get("input_tokens") or 0),
        output_tokens=int(reported.get("output_tokens") or 0),
        cache_creation_input_tokens=int(reported.get("cache_creation_input_tokens") or 0),
        cache_read_input_tokens=int(reported.get("cache_read_input_tokens") or 0),
    )


def _answered_by(requested: str, printed: Mapping[str, Any]) -> str:
    """The model that answered, as Claude Code reported it: the one asked for if it is
    among them, else the one that wrote the most."""
    by_model = printed.get("modelUsage")
    if not isinstance(by_model, dict) or not by_model or requested in by_model:
        return requested
    return str(max(by_model, key=lambda model: by_model[model].get("outputTokens", 0)))


def _run_in_empty_folder(
    args: Sequence[str], stdin: str, env: Mapping[str, str]
) -> subprocess.CompletedProcess[str]:
    """Runs in a fresh empty folder, so no CLAUDE.md or project files reach the model."""
    with tempfile.TemporaryDirectory() as folder:
        return subprocess.run(
            list(args),
            input=stdin,
            capture_output=True,
            text=True,
            env=dict(env),
            cwd=folder,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
