"""Anthropic list prices, and what a call costs or could cost (ADR-0006).

Prices are USD per million tokens, from https://platform.claude.com/docs/en/about-claude/pricing
(checked 2026-12-03). When Anthropic changes them, change this table in the same commit.
"""

import json
from dataclasses import dataclass
from decimal import Decimal

from meta_project.llm._types import LlmRequest, Usage

PER_TOKEN = Decimal("0.000001")
"""USD per token for each USD per million tokens."""

OVERHEAD_TOKENS = 4096
"""Allowance for input tokens the API adds itself (structured-output instructions)."""


@dataclass(frozen=True)
class Rates:
    """USD per million tokens. Cache writes use the 1-hour rate, the dearer one."""

    input: Decimal
    output: Decimal
    cache_write: Decimal
    cache_read: Decimal


@dataclass(frozen=True)
class Prices:
    standard: Rates
    long_prompt: Rates | None = None
    """Rates for a call whose prompt is over `long_prompt_over` input tokens, if they differ."""
    long_prompt_over: int = 0


PRICES: dict[str, Prices] = {
    "claude-opus-5-5": Prices(
        Rates(
            input=Decimal(4), output=Decimal(20), cache_write=Decimal(8), cache_read=Decimal("0.20")
        )
    ),
    "claude-haiku-5-5": Prices(
        Rates(
            input=Decimal("0.10"),
            output=Decimal("0.50"),
            cache_write=Decimal("0.20"),
            cache_read=Decimal("0.01"),
        ),
        long_prompt=Rates(
            input=Decimal("0.50"),
            output=Decimal("2.50"),
            cache_write=Decimal(1),
            cache_read=Decimal("0.05"),
        ),
        long_prompt_over=100_000,
    ),
}


class UnpricedModelError(RuntimeError):
    """The model has no price in the table, so a call to it can't be budgeted."""


def cost(model: str, usage: Usage) -> Decimal:
    """What a call cost, priced at the rates for its prompt length."""
    prompt = usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens
    rates = _rates(model, prompt)
    return PER_TOKEN * (
        usage.input_tokens * rates.input
        + usage.output_tokens * rates.output
        + usage.cache_creation_input_tokens * rates.cache_write
        + usage.cache_read_input_tokens * rates.cache_read
    )


def most_it_could_cost(request: LlmRequest) -> Decimal:
    """An upper bound on what `request` can cost: one input token per UTF-8 byte of what we
    send, plus the API's own instructions, and all of `max_tokens` as output."""
    sent = request.system + request.prompt + json.dumps(dict(request.output_schema))
    worst_case = Usage(
        input_tokens=len(sent.encode("utf-8")) + OVERHEAD_TOKENS,
        output_tokens=request.max_tokens,
    )
    return cost(request.model, worst_case)


def _rates(model: str, prompt_tokens: int) -> Rates:
    prices = PRICES.get(model)
    if prices is None:
        raise UnpricedModelError(f"no price for {model}; add it to meta_project.llm._pricing")
    if prices.long_prompt is not None and prompt_tokens > prices.long_prompt_over:
        return prices.long_prompt
    return prices.standard
