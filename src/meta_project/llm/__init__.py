"""`llm`: the one door to the language models (ADR-0003).

Pipeline modules describe a call as an `LlmRequest` and get JSON back that matches
the schema they asked for. Only this module talks to the Anthropic API, so the
monthly spending cap (#20) has one place to live, and tests swap in a fake client.
"""

from meta_project.llm._anthropic import AnthropicClient
from meta_project.llm._types import (
    Effort,
    LlmClient,
    LlmError,
    LlmRefusalError,
    LlmReply,
    LlmRequest,
)

__all__ = [
    "AnthropicClient",
    "Effort",
    "LlmClient",
    "LlmError",
    "LlmRefusalError",
    "LlmReply",
    "LlmRequest",
]
