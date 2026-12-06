"""The `llm` interface: one request in, schema-shaped JSON out."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol

Effort = Literal["low", "medium", "high", "xhigh", "max"]


@dataclass(frozen=True)
class Usage:
    """Tokens the API billed for one call, as it reported them."""

    input_tokens: int = 0
    output_tokens: int = 0
    """Includes thinking tokens."""
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


class LlmError(RuntimeError):
    """The model gave no usable answer (cut off, or not the JSON that was asked for).

    `usage` is what the call was billed even so, so the spending cap still counts it.
    """

    def __init__(self, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.usage = usage or Usage()


class LlmRefusalError(LlmError):
    """The model declined to answer. Callers decide what a refusal means for them."""


class LlmCallsExhausted(Exception):
    """No more model calls can be made for now, so the whole run stops (ADR-0006, 0020).

    Deliberately not an `LlmError`: callers that tolerate a bad answer must not swallow it.
    """


class UsageLimitReached(LlmCallsExhausted):
    """The Claude subscription the Claude Code backend runs on has used up its usage limit
    (ADR-0020). It resets on its own, so the next run carries on where this one stopped."""


@dataclass(frozen=True)
class LlmRequest:
    model: str
    system: str
    prompt: str
    output_schema: Mapping[str, Any]
    """JSON Schema the reply must match (structured outputs)."""
    effort: Effort
    subject: str
    """What the call is about, such as a record id. Used in logs and by scripted fakes."""
    max_tokens: int = 16000


@dataclass(frozen=True)
class LlmReply:
    data: Mapping[str, Any]
    model: str
    """The model that actually answered, as the API reported it."""
    usage: Usage = Usage()
    """What the call cost in tokens. Fakes may leave it empty: a free call."""


class LlmClient(Protocol):
    def complete_json(self, request: LlmRequest) -> LlmReply: ...
