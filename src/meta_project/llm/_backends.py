"""Which model backend a run uses: the Anthropic API or Claude Code (ADR-0020)."""

from meta_project.llm._anthropic import AnthropicClient
from meta_project.llm._claude_code import ClaudeCodeClient
from meta_project.llm._types import LlmClient

BACKENDS = ("api", "claude-code")
"""`api` needs `ANTHROPIC_API_KEY`; `claude-code` runs on the Claude subscription that the
`claude` command line is signed in to."""


def client_for_backend(name: str | None) -> LlmClient:
    """The client for the `LLM_BACKEND` setting. Unset means the API, as before ADR-0020."""
    if name in (None, "", "api"):
        return AnthropicClient()
    if name == "claude-code":
        return ClaudeCodeClient()
    raise ValueError(f"LLM_BACKEND must be one of {', '.join(BACKENDS)}, not {name!r}")
