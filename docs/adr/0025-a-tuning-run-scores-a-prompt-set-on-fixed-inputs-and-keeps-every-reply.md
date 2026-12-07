# A Tuning Run scores a Prompt Set on fixed inputs and keeps every model reply

Tuning the extraction prompts (#89, #99) means scoring many candidate Prompt Sets (ADR-0023) on the same studies and comparing the scores. A back-test (ADR-0008) can't do that: it runs the real daily search blind, so what it extracts depends on what it screened. An extraction **Tuning Run** instead extracts fixed studies with a chosen Prompt Set and scores the result against data people checked. It is a sibling of the back-test, not a change to it.

**What it extracts.** Each study is extracted from its record's best open source text by `extraction.extract`, with the chosen Prompt Set, exactly as the daily run would (the shared `benchmark._blind_extraction`, which the back-test uses too). It is scored against each reference it belongs to, with the back-test's scoring (`score_extraction`, `score_rob_agreement`; the agreement rule is ADR-0008's):

- **The reference extraction** (#98) of the studies the Reference Set includes. `benchmark/reference/<living-meta-analysis>/extraction.json` lists each study (`study`, its file id), the Record Snapshot record to extract it from (`record`, a key in `records.jsonl` beside it, ADR-0024), and its `split`, `tuning` or `held-out`. Each study's checked data is a study file in the evidence store's format in `studies/<id>.yaml` there, read with `evidence.read_study` against the Living Meta-analysis's definition. This is the format #98 writes.
- **The Seeds' own studies** of every back-test set for the Living Meta-analysis (#22, #95): each included study with the Seed's data loaded, extracted from its own journal report: the first PMID the set lists for it that no other study of the set shares, fetched from PubMed. A report shared with another study is a joint report and is not used, as in the back-test. These come from another window, so they check that a candidate doesn't break what already worked; they are part of every tuning run and never held out.

Each reference is reported apart: agreement on Outcomes and on arms (or contrasts), every disagreement with both notes, the studies not extracted and why, and RoB 2 agreement with Cohen's kappa.

**Resuming.** A run is started by hand from a Claude Code session with `LLM_BACKEND=claude-code` (ADR-0020), and the plan's usage limit or the Spending Cap can stop it. Every model reply is kept as it comes back (`RecordedReplies`, a JSON lines file under `benchmark/checkpoints/tuning/`, not committed), keyed by a hash of everything the request sends the model. A rerun extracts every study again, but any request already answered is answered from the file, so no study is sent to the model twice, and scoring is always redone from the same answers. A changed Prompt Set, definition or source text is a new request and is asked. A model that gave no usable answer is kept too, so a rerun scores the same answer instead of fishing for a better one. Source text is fetched again on a rerun, so if a provider gives different text (a brief outage that falls through to the abstract, newly posted registry results) that study is asked again. A last line cut off by a killed run is dropped and asked again. Kept replies cost nothing against the Spending Cap; new calls count as every LLM call does (ADR-0006). Keeping replies at the model seam, rather than a checkpoint of extracted studies, needs no second format for the results and works the same for the screening Tuning Run (#94).

**Held-out studies.** `--studies held-out` is refused unless the Prompt Set is locked (`PROMPT_SETS.is_locked`), and a Living Meta-analysis's held-out extraction report is written once: a second is refused while the first is in `benchmark/results/tuning/`. Removing it is a commit anyone can see.

**Reports.** `benchmark/results/tuning/extraction--<living-meta-analysis>--<prompt set>--<tuning|held-out>.json`, checked against `ExtractionTuningRun` in `schema/benchmark.schema.json`, with the Prompt Set, whether it was locked, the run date and the commit. `build_benchmark_site_data` reads only the results folder itself, so Tuning Runs stay off the site until registration (ADR-0021).

**Source text.** The daily run's providers, in its order (`retrieval.best_open_source`, now the one place that order is set): posted registry results, open-access full text, then the abstract. The back-test uses the same function, so it reads what the daily run reads (#22).

## Consequences

- **Open: the Spending Cap** (#89, question 4). Tuning calls count against the same monthly cap and spend log as the daily run, so a long Tuning Run can use up the month's cap and stop the daily run. The recommended answer, a cap of their own for Benchmark runs in the same log, waits on the Maintainer.

- Until the reference extraction exists (#98), `tune extraction --studies tuning` scores the Seed studies alone, and `--studies held-out` is refused.
- The reference extraction's numbers are stored as numbers, so the rounding rule can't see a printed trailing zero (ADR-0008). If #98 finds that matters, it can keep the printed text beside each number.
- New Treatments a reference study maps to must be in the Living Meta-analysis's network (its definition or its added Treatments) for its file to read.

## Considered Options

- **A checkpoint of extracted studies**, as the back-test keeps its screened records: it would need a format for extractions plus the mismatches held for the Maintainer, and a changed Prompt Set or definition would have to be detected by hand. Kept replies need neither.
- **Running the back-test for tuning:** it scores only studies the blind screening kept, so an extraction score would move with screening changes.
