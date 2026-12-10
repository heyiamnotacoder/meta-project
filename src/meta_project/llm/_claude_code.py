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
"""Longer than any one extraction takes. A call that hangs past this fails the run."""

_USAGE_LIMIT_SIGNS = ("usage limit", "hit your limit")
"""How Claude Code words the plan's limit in what a failed run prints. A 429 that is
still failing after Claude Code's own retries counts as the limit too."""

_BLOCKED_SIGNS = ("can't help with this", "anthropic.com/legal/aup")
"""How Claude Code words a request the safety filter blocked: the model declining this one
request (a refusal), not a broken command."""

_NOT_INHERITED = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
"""With either set, `claude` would bill the API instead of the subscription."""

_CHILD_ENV = {
    # Report the plan's limit at once instead of waiting it out (hours) call by call.
    "CLAUDE_CODE_RETRY_WATCHDOG_MAX_USAGE_LIMIT_WAIT_MS": "0",
}


class ClaudeCodeFailed(RuntimeError):
    """The `claude` command itself failed: not signed in, an API error after its retries,
    no result printed, or it hung. Like an API outage on the API backend, this fails the
    Living Meta-analysis, never one record, so it is deliberately not an `LlmError`, which
    callers read as the model's own (non-)answer."""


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
            env = {
                **{k: v for k, v in os.environ.items() if k not in _NOT_INHERITED},
                **_CHILD_ENV,
                "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(request.max_tokens),
            }
            try:
                done = self._run(args, request.prompt, env)
            except subprocess.TimeoutExpired as error:
                raise ClaudeCodeFailed(f"Claude Code timed out on {request.subject}") from error
        return _reply(request, done)


def _reply(request: LlmRequest, done: subprocess.CompletedProcess[str]) -> LlmReply:
    try:
        printed: Any = json.loads(done.stdout)
    except json.JSONDecodeError:
        printed = None
    if not isinstance(printed, dict):
        said = f"{done.stdout}\n{done.stderr}".strip()
        _stop_at_usage_limit(said, status=None)
        raise ClaudeCodeFailed(
            f"Claude Code printed no result on {request.subject} "
            f"(exit {done.returncode}): {said[:500]}"
        )
    usage = _usage(printed.get("usage"))
    said = str(printed.get("result") or "")
    if printed.get("is_error") or done.returncode != 0:
        _stop_at_usage_limit(said, status=printed.get("api_error_status"))
        if any(sign in said for sign in _BLOCKED_SIGNS):
            raise LlmRefusalError(
                f"{request.model} declined to answer about {request.subject}: {said[:200]}", usage
            )
        raise ClaudeCodeFailed(f"Claude Code failed on {request.subject}: {said[:500]}")
    if printed.get("stop_reason") == "refusal":
        raise LlmRefusalError(f"{request.model} declined to answer about {request.subject}", usage)
    data = printed.get("structured_output")
    if printed.get("stop_reason") == "max_tokens" and data is None:
        raise LlmError(f"{request.model} ran out of tokens on {request.subject}", usage)
    if not isinstance(data, dict):
        raise LlmError(f"{request.model} returned no JSON object on {request.subject}", usage)
    return LlmReply(data=data, model=_answered_by(request.model, printed), usage=usage)


def _stop_at_usage_limit(said: str, status: object) -> None:
    if status == 429 or any(sign in said.lower() for sign in _USAGE_LIMIT_SIGNS):
        raise UsageLimitReached(said.strip() or "Claude usage limit reached")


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

    def wrote(model: str) -> int:
        counts = by_model[model]
        return int(counts.get("outputTokens") or 0) if isinstance(counts, dict) else 0

    return str(max(by_model, key=wrote))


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
