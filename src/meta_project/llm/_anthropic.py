"""`LlmClient` backed by the Anthropic Messages API, with structured outputs."""

import json
from typing import Any

import anthropic

from meta_project.llm._types import LlmError, LlmRefusalError, LlmReply, LlmRequest, Usage


class AnthropicClient:
    """Calls the Messages API. Credentials come from the environment (`ANTHROPIC_API_KEY`).

    The SDK client is created on the first call, so a run with nothing to screen
    needs no credentials.
    """

    def __init__(self) -> None:
        self._client: anthropic.Anthropic | None = None

    def complete_json(self, request: LlmRequest) -> LlmReply:
        if self._client is None:
            self._client = anthropic.Anthropic()
        response = self._client.messages.create(
            model=request.model,
            max_tokens=request.max_tokens,
            system=request.system,
            messages=[{"role": "user", "content": request.prompt}],
            output_config={
                "effort": request.effort,
                "format": {"type": "json_schema", "schema": dict(request.output_schema)},
            },
        )
        usage = Usage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cache_creation_input_tokens=response.usage.cache_creation_input_tokens or 0,
            cache_read_input_tokens=response.usage.cache_read_input_tokens or 0,
        )
        if response.stop_reason == "refusal":
            raise LlmRefusalError(
                f"{request.model} declined to answer about {request.subject}", usage
            )
        if response.stop_reason == "max_tokens":
            raise LlmError(f"{request.model} ran out of tokens on {request.subject}", usage)
        text = "".join(block.text for block in response.content if block.type == "text")
        try:
            data: Any = json.loads(text)
        except json.JSONDecodeError as error:
            raise LlmError(
                f"{request.model} returned invalid JSON on {request.subject}", usage
            ) from error
        if not isinstance(data, dict):
            raise LlmError(f"{request.model} returned non-object JSON on {request.subject}", usage)
        return LlmReply(data=data, model=response.model, usage=usage)
