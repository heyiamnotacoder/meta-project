# A Tuning Run screens frozen records with a named Prompt Set and scores them against the Reference Set

Prompt tuning (#89) needs one measurement, made many times: how well does this screening Prompt Set do on these records? A back-test (ADR-0008) can't answer it. It runs the real daily search blind over a past window, so what it screens depends on the search, and it always uses the live Prompt Set. Tuning changes only the prompts, and two candidates have to be compared on exactly the same records. So a **Tuning Run** (#94) is a sibling of the back-test, not a kind of it:

```sh
LLM_BACKEND=claude-code uv run meta-project-benchmark tune screening <living-meta-analysis> --prompt-set <id> --batches 1,2,3
```

**What it screens.** The records of the chosen Batches, from the Living Meta-analysis's Record Snapshot (ADR-0024), their abstracts fetched again by identifier. It calls `screening.screen` on them with the named Prompt Set (ADR-0023) and the Living Meta-analysis's eligibility rule, read from the evidence store. It runs no search and writes nothing to the evidence store: its result is a report. Records whose abstract no longer matches the snapshot's hash, or that their source no longer has, are listed in the report, since the run did not see them as the reference reviewers did.

**What it is scored against.** The Reference Set (#92, #93): the reviewers' agreed decision on every snapshot record, with records grouped into studies, in `benchmark/reference/<living-meta-analysis>/` (ADR-0026), split into Batches. Scoring is the back-test's own `score_screening`, generalised from the back-test set to a reference standard: a list of studies, each with a decision, a reason for an exclusion, and the keys its records are matched on. The back-test's Seed matches records by PMID, DOI and registry ID, as before. The Reference Set judged the very records screened, so it matches them by ledger key. Records sharing any study label are one study (`group_into_studies`), so a joint report of two trials counts once, labelled `NCT01+NCT02`. A study with an included record is an included study and every record of it is one of its reports; every other record stands alone with its own reason. So sensitivity is per included study (triage, eligibility and overall), specificity is per other record, "uncertain" counts as kept, and every disagreement shows the pipeline's reason beside the reference's. The back-test's report is unchanged by this: it still says "Seed" where the Tuning Run's report says "reference".

Registry Results are also scored apart (record counts, records held for a human, specificity), because a snapshot keeps some that the daily run would drop once it includes the trial's article (ADR-0024).

**Resuming.** It is run by hand, on the Maintainer's subscription (ADR-0020), and never on a schedule. Like the extraction Tuning Run, it keeps every model reply as it comes back (`RecordedReplies`, ADR-0025), here in `benchmark/checkpoints/tuning/<living-meta-analysis>/screening--<prompt set>.jsonl` (not committed). A run stopped by the plan's usage limit or the Spending Cap is carried on by running the same command again: every record is screened again, but a request already answered is answered from the file, so no record is sent to the model twice, and the ledger and score are rebuilt from the same answers. An edited candidate makes new requests, so it is asked afresh. One resume mechanism for both stages means no run file and no second format for results. Records are screened a few at a time (`--at-a-time`, 4 by default), since a run writes no evidence; the Spending Cap counts a call under way at the most it could cost, so calls made at once can't pass it together.

**Held-out Batches.** About a fifth of the Batches are set aside when the Reference Set is signed off. The held-out run scores every Held-out Batch together and nothing else, and only with a locked Prompt Set; once the Living Meta-analysis has a held-out report, another is refused, and that report is never replaced. That report says `heldOut: true`: it is the one held-out run, and its score is the one the paper and PROSPERO report (#97).

**Reports.** One per Living Meta-analysis, Prompt Set and set of Batches, `benchmark/results/tuning/screening--<living-meta-analysis>--<prompt set>--batches-<n>-<m>.json`, and the held-out run's `screening--<living-meta-analysis>--<prompt set>--held-out.json`, checked against the Benchmark schema's `ScreeningTuningRun`. A later run of the same Prompt Set on the same Batches replaces its report (git keeps the old one); a held-out report is never replaced. The site's `benchmark.json` never collects them: tuning results stay off the public site until the protocol is registered (ADR-0021).

**Spending.** Tuning makes thousands of calls and would use up the daily run's $50 Spending Cap, stopping the daily run too. The Maintainer accepted the plan's answer (#89, open question 4): Benchmark runs get their own cap. Every `meta-project-benchmark` command (Tuning Runs, back-tests, Benchmark runs) logs its calls in `llm-spend/benchmark/<YYYY-MM>.jsonl`, in the same format as the daily run's log, and counts them against `LLM_BENCHMARK_CAP_USD`, $200 a month at API prices if unset. The daily run's log and cap are unchanged.

## Considered Options

- **A back-test whose search reads the snapshot.** It would reuse the blind copy, but drag in what tuning doesn't vary (search windows, duplicate rules, the 500-record backlog limit) and could only run the live Prompt Set.
- **Score with a second, record-level scorer.** Simpler to write, but the back-test's and the Tuning Run's figures would then mean different things. One scorer over a small reference-standard interface keeps "sensitivity" one definition across the paper.
- **One cap for everything, raised for tuning.** A tuning session would still stop the daily run once the Proof of Concept resumes, and the daily run's budget would no longer mean what PROSPERO says.

## Consequences

- A Tuning Run's figures are only as good as the Reference Set; the reviewers are Claude models too, which the paper states as a limitation (#89).
- Running Tuning Runs at once against the same spend log is not supported: like the daily run, each process counts what it has seen of the log.
- The report lists only the disagreements; every other decision can be read back from the kept replies.
- The extraction Tuning Run's open question on the Spending Cap (ADR-0025) is answered here.
