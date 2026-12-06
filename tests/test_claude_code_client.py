"""Seam 1: the Claude Code backend of `llm` (ADR-0020).

`ClaudeCodeClient` answers an `LlmRequest` by running the `claude` command line once, so a
run uses the Claude subscription the command is signed in to. The command itself is
faked here: each test scripts what `claude -p --output-format json` printed.
"""

import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from meta_project.llm import (
    AnthropicClient,
    ClaudeCodeClient,
    LlmError,
    LlmRefusalError,
    LlmRequest,
    Usage,
    UsageLimitReached,
    client_for_backend,
)

SCHEMA = {
    "type": "object",
    "properties": {"decision": {"type": "string"}},
    "required": ["decision"],
    "additionalProperties": False,
}
REQUEST = LlmRequest(
    model="claude-haiku-5-5",
    system="You screen records.",
    prompt="Title: a trial of dupilumab",
    output_schema=SCHEMA,
    effort="low",
    subject="pubmed:1",
    max_tokens=2000,
)
USAGE = {
    "input_tokens": 120,
    "output_tokens": 40,
    "cache_creation_input_tokens": 1867,
    "cache_read_input_tokens": 0,
}


def _result(**fields: Any) -> str:
    """What `claude -p --output-format json` prints at the end of a run."""
    printed: dict[str, Any] = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "stop_reason": "tool_use",
        "result": "",
        "usage": USAGE,
        "modelUsage": {"claude-haiku-5-5": {"inputTokens": 120, "outputTokens": 40}},
    }
    printed.update(fields)
    return json.dumps(printed)


@dataclass
class FakeClaude:
    """Stands in for running the command: records each call, prints what it was given."""

    stdout: str = ""
    returncode: int = 0
    raises: Exception | None = None
    calls: list[tuple[list[str], str, dict[str, str]]] = field(default_factory=list)
    system_prompts: list[str] = field(default_factory=list)

    def __call__(
        self, args: Sequence[str], stdin: str, env: Mapping[str, str]
    ) -> subprocess.CompletedProcess[str]:
        args = list(args)
        self.calls.append((args, stdin, dict(env)))
        self.system_prompts.append(
            Path(args[args.index("--system-prompt-file") + 1]).read_text(encoding="utf-8")
        )
        if self.raises is not None:
            raise self.raises
        return subprocess.CompletedProcess(args, self.returncode, self.stdout, "")


def _option(args: list[str], name: str) -> str:
    return args[args.index(name) + 1]


def test_a_request_runs_claude_once_with_its_model_schema_and_no_tools() -> None:
    claude = FakeClaude(_result(structured_output={"decision": "pass"}))

    ClaudeCodeClient(run=claude).complete_json(REQUEST)

    [(args, stdin, env)] = claude.calls
    assert args[:2] == ["claude", "-p"]
    assert _option(args, "--model") == "claude-haiku-5-5"
    assert _option(args, "--effort") == "low"
    assert json.loads(_option(args, "--json-schema")) == SCHEMA
    assert _option(args, "--output-format") == "json"
    assert _option(args, "--tools") == "", "a screening call must not read files or browse"
    assert _option(args, "--setting-sources") == "", "no project settings or CLAUDE.md"
    assert claude.system_prompts == ["You screen records."]
    assert stdin == "Title: a trial of dupilumab", "the prompt goes on stdin: full texts are long"
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "2000"


def test_the_reply_is_the_structured_output_with_the_tokens_it_used() -> None:
    claude = FakeClaude(_result(structured_output={"decision": "pass"}))

    reply = ClaudeCodeClient(run=claude).complete_json(REQUEST)

    assert reply.data == {"decision": "pass"}
    assert reply.model == "claude-haiku-5-5"
    assert reply.usage == Usage(**USAGE)


def test_a_refusal_is_a_refusal_and_still_carries_its_usage() -> None:
    claude = FakeClaude(_result(stop_reason="refusal", result="I can't help with that."))

    with pytest.raises(LlmRefusalError) as refused:
        ClaudeCodeClient(run=claude).complete_json(REQUEST)

    assert refused.value.usage == Usage(**USAGE), "the cap still counts it"


@pytest.mark.parametrize(
    "printed",
    [
        _result(structured_output=None, stop_reason="max_tokens"),
        _result(structured_output=["not", "an", "object"]),
        _result(is_error=True, subtype="error_during_execution", result="API Error: 500"),
        "not json at all",
    ],
)
def test_no_usable_answer_is_an_llm_error(printed: str) -> None:
    with pytest.raises(LlmError) as failed:
        ClaudeCodeClient(run=FakeClaude(printed)).complete_json(REQUEST)

    assert not isinstance(failed.value, LlmRefusalError)


def test_a_command_that_hangs_is_an_llm_error() -> None:
    claude = FakeClaude(raises=subprocess.TimeoutExpired(["claude"], 900))

    with pytest.raises(LlmError):
        ClaudeCodeClient(run=claude).complete_json(REQUEST)


@pytest.mark.parametrize(
    "printed",
    [
        _result(is_error=True, api_error_status=429, result="API Error: 429 rate_limit_error"),
        _result(is_error=True, result="Claude AI usage limit reached|1765000000"),
        _result(is_error=True, result="You've hit your limit · resets 4pm (UTC)"),
    ],
)
def test_the_plans_usage_limit_stops_the_run_rather_than_failing_one_record(
    printed: str,
) -> None:
    with pytest.raises(UsageLimitReached) as stopped:
        ClaudeCodeClient(run=FakeClaude(printed, returncode=1)).complete_json(REQUEST)

    assert not isinstance(stopped.value, LlmError), "callers that tolerate bad answers go on"


def test_the_backend_is_chosen_by_name_and_defaults_to_the_api() -> None:
    assert isinstance(client_for_backend(None), AnthropicClient)
    assert isinstance(client_for_backend("api"), AnthropicClient)
    assert isinstance(client_for_backend("claude-code"), ClaudeCodeClient)
    with pytest.raises(ValueError, match="LLM_BACKEND"):
        client_for_backend("openai")
