"""The `llm` interface: one request in, schema-shaped JSON out."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol

Effort = Literal["low", "medium", "high", "xhigh", "max"]


class LlmError(RuntimeError):
    """The model gave no usable answer (cut off, or not the JSON that was asked for)."""


class LlmRefusalError(LlmError):
    """The model declined to answer. Callers decide what a refusal means for them."""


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


class LlmClient(Protocol):
    def complete_json(self, request: LlmRequest) -> LlmReply: ...
