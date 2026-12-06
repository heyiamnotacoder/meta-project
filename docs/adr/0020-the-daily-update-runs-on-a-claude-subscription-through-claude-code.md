# The daily update runs on the Maintainer's Claude subscription, through Claude Code, from a Claude Project's scheduled task

The Maintainer wants the pipeline to use their own Claude subscription (Pro, Max) rather than a pay-per-use `ANTHROPIC_API_KEY`. Anthropic's terms (checked 2026-12-06, [legal and compliance](https://code.claude.com/docs/en/legal-and-compliance), [Consumer Terms](https://www.anthropic.com/legal/consumer-terms)) allow a subscription only for "ordinary use of Claude Code and other native Anthropic applications". Its sign-in must never be handed to the Anthropic SDK or the Agent SDK, and scripted access is allowed only through an API key or where Anthropic explicitly permits it. So the subscription is reached only by running the unmodified `claude` command line.

**`llm` gets a second backend.** `ClaudeCodeClient` answers an `LlmRequest` by running `claude -p` once: the request's model and effort, its system prompt from a file, the prompt on stdin, `--json-schema` for structured output, and no tools, settings, MCP servers, skills or saved session, from an empty folder. Claude Code is used only as the model. The reply is `structured_output`, and the token counts are the ones Claude Code reports. `LLM_BACKEND` picks the backend (`api`, the default, or `claude-code`); the composition roots (`pipeline/_cli.py`, `benchmark/_cli.py`) read it. Nothing above `llm` changes: the Pipeline Version still names the model, and each step still uses the model it asks for (Haiku triage, Opus eligibility and extraction).

**Where it runs.** A Claude Project scheduled task starts a fresh cloud session every day. It follows `docs/daily-run.md`: run `scripts/daily-update-claude-code.sh` on a branch made from the latest main, push the branch, open a pull request, and merge it with the rebase method once CI passes and the diff touches only `evidence/` and `llm-spend/`. Rebasing keeps ADR-0011's one commit per update. The session's `claude` is already signed in to the Maintainer's account, so no token is stored in GitHub, which matters in a public repository. The Actions workflow keeps only its manual trigger, as the API-key fallback, so there is still only one scheduled writer.

**The Spending Cap still applies** (ADR-0006). `SpendCappedClient` wraps either backend and prices each call at API list prices, so on a subscription the cap counts what the calls would have cost on the API. That is not money spent, but it is the one budget that can stop the very next call, so a runaway loop still cannot use up the plan's weekly allowance.

**The plan's usage limit stops the run.** Subscriptions have five-hour and weekly limits, shared with the Maintainer's own use of Claude. A run that hits one fails with `UsageLimitReached` (Claude Code's 429, or its "usage limit" message). Like `SpendingCapReached`, it is an `LlmCallsExhausted`, not an `LlmError`, so it stops the whole run and opens one issue, "Claude usage limit reached". Screened records are already in the ledger, so the next run carries on (ADR-0005).

## Consequences

- Each call costs about 1,900 extra cache-write tokens of Claude Code's own instructions. They count against the plan and the cap.
- A run is bounded by the session's two-hour limit for a background command. The ledger is saved as screening goes, so a cut-off catch-up run loses nothing that was answered.
- Runs that change nothing open no pull request. An update reaches main only after CI has checked it, which the Actions workflow's direct push skipped.
- This is still a judgement call under the terms: a pipeline behind a public site is close to the "products or services" that Anthropic says should use an API key, and Anthropic can act without notice. Switching back is one change: add `ANTHROPIC_API_KEY`, restore the workflow's schedule, and delete the scheduled task.

## Considered Options

- **Actions with a `CLAUDE_CODE_OAUTH_TOKEN` secret:** the same client, but a long-lived subscription token in a public repository's secrets, and further from "ordinary use of Claude Code".
- **The subscription token with the Anthropic or Agent SDK:** not allowed by the terms.
- **Let the scheduled session's own Claude make each decision:** no subprocess, but the Pipeline Version could no longer name a model per step, and every judgement would run through one long, unreproducible conversation.
- **Stay on an API key:** clearly within the terms and needs nothing built, but it is pay-per-use, which the Maintainer chose not to do.
