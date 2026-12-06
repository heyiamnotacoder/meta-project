"""`llm`: the one door to the language models (ADR-0003).

Pipeline modules describe a call as an `LlmRequest` and get JSON back that matches
the schema they asked for. Only this module talks to the models, through the Anthropic
API or the Claude Code command line (ADR-0020), so the monthly spending cap (ADR-0006)
has one place to live, and tests swap in a fake client.
"""

from meta_project.llm._anthropic import AnthropicClient
from meta_project.llm._backends import BACKENDS, client_for_backend
from meta_project.llm._budget import (
    DEFAULT_MONTHLY_CAP_USD,
    SpendCappedClient,
    SpendEntry,
    SpendingCapReached,
    SpendLog,
)
from meta_project.llm._claude_code import ClaudeCodeClient, ClaudeCodeFailed
from meta_project.llm._pricing import UnpricedModelError
from meta_project.llm._types import (
    Effort,
    LlmCallsExhausted,
    LlmClient,
    LlmError,
    LlmRefusalError,
    LlmReply,
    LlmRequest,
    Usage,
    UsageLimitReached,
)

__all__ = [
    "BACKENDS",
    "DEFAULT_MONTHLY_CAP_USD",
    "AnthropicClient",
    "ClaudeCodeClient",
    "ClaudeCodeFailed",
    "Effort",
    "LlmCallsExhausted",
    "LlmClient",
    "LlmError",
    "LlmRefusalError",
    "LlmReply",
    "LlmRequest",
    "SpendCappedClient",
    "SpendEntry",
    "SpendLog",
    "SpendingCapReached",
    "UnpricedModelError",
    "Usage",
    "UsageLimitReached",
    "client_for_backend",
]
