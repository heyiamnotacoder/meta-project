# The LLM spending cap is a worst-case check in `llm` against a spend log in the repository, and run problems become one GitHub Issue each

The monthly LLM spending cap (spec #1, story 33; $50 to start) lives in `meta_project.llm`, the only code that talks to the Anthropic API (ADR-0003). `SpendCappedClient` wraps the real client. Before each call it adds up what this UTC month has already cost and the most the call could cost, and if the sum is over the cap it raises `SpendingCapReached` without making the call. After each call it appends the call's actual cost to the spend log.

**The most a call could cost** is priced at the model's own rates from an upper bound on its tokens: at most one input token per UTF-8 byte of the system prompt, prompt and output schema, plus a fixed allowance for the API's own structured-output instructions, and the request's full `max_tokens` of output (thinking included). Real calls cost far less, so the run stops a little before the cap (about $0.33 before it for an Opus 5.5 eligibility call), but the month's spend can never pass it. A model with no price in the table is refused, because it cannot be budgeted.

**The actual cost** is the API-reported usage priced from a table in `llm/_pricing.py` (Anthropic list prices, checked 2026-12-03). Cache writes are priced at the 1-hour rate, the dearer one, so the log never under-counts. When Anthropic changes prices, that table changes in the same commit.

**The spend log** is `llm-spend/<YYYY-MM>.jsonl` at the repository root: one line per call (time, model, subject, token counts, cost in USD as a decimal string), appended as each call returns, so a run that crashes keeps what it spent. The daily workflow commits it with the evidence. It is not evidence, so `evidence` doesn't own it, and it is JSON, not YAML, so ADR-0001's file rule is untouched. A new month starts a new file, which is how the cap resets. Runs never overlap (below), so reading the total and then appending is safe.

The cap amount comes from the `LLM_MONTHLY_CAP_USD` repository variable and defaults to $50.

_Amended by ADR-0027:_ hand-run Benchmark commands (Tuning Runs, back-tests, Benchmark runs) have their own cap, `LLM_BENCHMARK_CAP_USD` ($200 if unset), and their own log, `llm-spend/benchmark/<YYYY-MM>.jsonl`, so tuning can never stop the daily run. A call under way now counts at the most it could cost until it is billed, so calls made at once can't pass a cap together.

## Run problems become issues

`meta_project.issues` is the boundary to the issue tracker: `IssueTracker.open(Issue(title, body))` returns the issue's number and URL. The GitHub adapter labels every issue `ready-for-human` (spec: Escalations, run failures and budget-cap stops all do), and when an open `ready-for-human` issue already has the same title it adds a comment instead of opening a second one. Escalations (#17) build on the same interface.

The daily run (`pipeline.run_daily_search`) takes each Living Meta-analysis in turn:

- **Anything fails** (a search source down, the API down, a parsing crash): the run notes it and goes on to the next Living Meta-analysis.
- **The cap is reached:** the whole run stops, because the cap is for all of them.

At the end the run opens at most two issues: "Daily run failed", listing each failure with its traceback, and "LLM spending cap reached for <month>". Later runs comment on whichever is still open. Records screened before a stop, even partway through a window, are already in the ledger, because they were paid for; the next search reaches a full window back and covers the rest (ADR-0005). The command then exits non-zero, so the Actions run shows red too, and if opening the issue itself fails, that error is the last resort. Run by hand without `GITHUB_REPOSITORY` and `GITHUB_TOKEN`, the issues are printed instead.

**Never two runs at once.** Every workflow that writes to the repository runs in the `evidence-store` concurrency group with `cancel-in-progress: false`, so a second run waits for the first. A test checks every workflow that can push.

## Known gaps

The log can under-count in two ways, both rare. First, a run cancelled by hand or by its timeout, or one whose push fails four times, loses that run's lines. Second, a call the API billed but whose answer never arrived (a dropped connection after generation) is not logged. The cap is a guard against a runaway loop, not an accountant: Anthropic's own console stays the source of truth for the bill.

## Considered Options

- **Ask Anthropic for the month's spend** (the Usage and Cost API): exact and shared with other uses of the key, but it needs an Admin API key in CI and reports with a delay, so it can't stop the very next call.
- **Count only actual cost and stop once the total passes the cap:** simpler, but the last call can go over, and the spec says to stop when the next call *would* exceed it.
- **Count tokens with the API before each call:** a tighter bound, but one more request per call, and the output side (most of the bound) is still `max_tokens`.
- **Keep the running total in the Actions cache:** no commits, but cache entries are evicted, and a lost total resets the cap silently.
