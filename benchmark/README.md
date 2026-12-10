# Benchmark

Hand-run validation for the paper, never a CI gate (spec #1; ADR-0003, ADR-0008, ADR-0010). Code lives in `src/meta_project/benchmark/`.

## Dummy Studies and statistics fixtures (#21)

One run scores two things, tied to the Pipeline Version and the git commit:

- **Dummy Studies**: made-up trial records, each written to test one decision rule, run one at a time through the real daily pipeline on a scratch copy of a benchmark Living Meta-analysis in `dummy-studies/` (some start with Included Studies: a trial to share a registry ID with, a Registry Result to replace, a small network to flip or make inconsistent), with the source text extraction reads (and, for a retraction, a notice PubMed links the next day), and scored against a known correct outcome. The catalogue is `src/meta_project/benchmark/_catalogue.py`. Every decision rule in the spec has at least one Dummy Study; a rule the spec adds later is listed as awaiting its ticket until it has one.
- **Statistics fixtures** (Seam 2): each NMA engine fitted to its reference outputs (R `netmeta`; Stata multivariate REML with R `metafor` REML; R `gemtc`, sampled with a fixed `random_seed`), every quantity scored against the spec's tolerance. A Bayesian posterior median or 95% CrI bound passes within ±0.02 on the log-OR scale or twice its Monte Carlo standard error, whichever is larger; SUCRA within ±3 points. Node-splits get looser bounds, but must agree exactly on whether p < 0.05. A run that does not converge is a failed case.

A Dummy Study can never enter a real Living Meta-analysis: its record comes from the reserved `dummy` source, which the evidence store refuses unless the definition says `purpose: benchmark`.

Run it after any model or prompt change (needs `ANTHROPIC_API_KEY`, or `LLM_BACKEND=claude-code` on a Claude subscription), then commit the report:

```sh
uv run meta-project-benchmark run
```

It writes `results/benchmark-run--<pipeline-version>.json`, replacing the earlier report for the same Pipeline Version.

## Record Snapshots (#91)

Prompt tuning (#89) screens a frozen set of records: each Living Meta-analysis's Search Strategy run once over its whole Proof of Concept window, from the Seed's last search to a snapshot date, with every source the daily search uses (ADR-0024). Take one by hand (`NCBI_API_KEY` is optional); it calls no model and writes nothing to the evidence store:

```sh
uv run meta-project-benchmark snapshot <living-meta-analysis> --through <YYYY-MM-DD>
```

It writes `reference/<living-meta-analysis>/snapshot.json` (window, queries, date taken, commit, counts) and `records.jsonl` (each record's ledger key, ids, kind, title, entry date and the SHA-256 of its abstract), and refuses to replace a snapshot already there. Abstracts are not committed: the repository is public. `RecordSnapshot.load` fetches them again by id and lists any whose hash no longer matches, or that the source no longer has. To see that list:

```sh
uv run meta-project-benchmark check-snapshot benchmark/reference/<living-meta-analysis>
```

## Reference screening (#92)

Two reference reviewers, each a separate agent session, screen every record of both pilots' Record Snapshots on their own, by `docs/reference-review.md` (ADR-0026). The commands they and the Maintainer use:

```sh
uv run meta-project-benchmark reference-worklist reference/systemic-ad reference/topical-ad   # chunks of 200 into worklists/ (not committed)
uv run meta-project-benchmark reference-full-text reference/<lma> <key> --no-pdf              # open-access full text of one record
uv run meta-project-benchmark check-decisions reference/<lma> reference/<lma>/reviewers/<reviewer> [--partial]
uv run meta-project-benchmark reconcile reference/<lma> reference/<lma>/reviewers/reviewer-1 reference/<lma>/reviewers/reviewer-2 --seed 92
uv run meta-project-benchmark split reference/<lma> --seed <n>                                # once, after sign-off
```

Run them from the repository root with `benchmark/` in front of each path. In `reference/<lma>/`: `reviewers/<reviewer>/chunk-NNN.jsonl` (one line per record: `key`, `decision`, `reason`, `study`, `read`), `check-list.md` and `check-list.json` (what the Maintainer checks; never replaced, so the sample stays the one recorded), and after sign-off (#93) `reference-set.jsonl` (same lines), `reference-set.json` (`livingMetaAnalysis`, `records`, `signedOff`) and `batches.json`.

## Reference Extraction (#98)

Two reference extractors, each a separate agent session, extract every trial the Reference Set includes that is new to the network, from the text the daily run reads, by `docs/reference-review.md` (ADR-0030). The commands:

```sh
uv run meta-project-benchmark reference-extraction-plan reference/<lma> [--seed-trials reference/<lma>/seed-trials.txt]   # once
uv run meta-project-benchmark reference-extraction-sources reference/<lma>       # source pages into worklists/extraction/ (not committed)
uv run meta-project-benchmark check-extractions reference/<lma> reference/<lma>/extractors/<extractor> [--partial]
uv run meta-project-benchmark compare-extractions reference/<lma>                            # extractors/extractor-1 with extractors/extractor-2
uv run meta-project-benchmark sign-off-extraction reference/<lma> --by <Maintainer> --on <date> [--check]
```

In `reference/<lma>/`: `extraction.json` (the plan: each study, its trial, record, split and source stamp; the trials left out and why; the sign-off), `extractors/<extractor>/studies/*.yaml` and `treatments.yaml`, `extraction-check-list.md` and `.json` (every difference), `extraction-verdicts.jsonl` (how each was settled, and by whom), and after sign-off `studies/*.yaml` and `treatments.yaml`, which Tuning Runs read.

## Extraction Tuning Runs (#99)

A Tuning Run scores one extraction Prompt Set on fixed studies (ADR-0025): each study is extracted from its best open source text, as the daily run would, and scored against the reference extraction (#98, `reference/<living-meta-analysis>/extraction.json` and `studies/`) and against the Seeds' own data for the Seed studies of every back-test set. Run it by hand from a Claude Code session:

```sh
LLM_BACKEND=claude-code uv run meta-project-benchmark tune extraction <living-meta-analysis> --prompt-set <id>
```

Every model reply is kept in `checkpoints/tuning/<living-meta-analysis>/extraction--<prompt set>.jsonl` (not committed), so a run stopped by the usage limit carries on where it stopped when run again. `--studies held-out` scores the held-out studies: only with a locked Prompt Set, and once. Reports go to `results/tuning/` and stay off the site until registration.

## Screening Tuning Runs (#94)

A Tuning Run screens the records of chosen Batches of a Record Snapshot with any screening Prompt Set, and scores the result against the Reference Set with the back-test's scoring (ADR-0027). It runs no search and writes nothing to the evidence store. Run it by hand on the Maintainer's subscription:

```sh
LLM_BACKEND=claude-code uv run meta-project-benchmark tune screening <living-meta-analysis> --prompt-set <id> --batches 1,2,3
```

- It reads `reference/<living-meta-analysis>/`: the snapshot (`snapshot.json`, `records.jsonl`), the Reference Set and its Batches (#92, ADR-0026).
- Every model reply is kept in `checkpoints/tuning/<living-meta-analysis>/screening--<prompt set>.jsonl` (not committed). Run the same command again after the usage limit or the Spending Cap stops it: replies already kept are reused, so no record is sent to the model twice. `--at-a-time` sets how many records are screened at once (4 by default).
- It writes `results/tuning/screening--<living-meta-analysis>--<prompt set>--batches-<n>-<m>.json`: sensitivity per included study and specificity per other record, at triage, eligibility and overall; the records held for a human; Registry Results apart from articles; records whose abstract changed or is gone; and every disagreement, with the pipeline's reason beside the reference's. These reports stay off the site until registration (ADR-0021).
- The Held-out Batches are scored by naming them all in `--batches`, and nothing else with them, only with a locked Prompt Set, and once per Living Meta-analysis: it writes `screening--<living-meta-analysis>--<prompt set>--held-out.json`, which says `"heldOut": true` and is never replaced.

Prompt tuning's regression check (#96, ADR-0029) screens the PubMed reports of every study a back-test set's Seed included with any screening Prompt Set:

```sh
LLM_BACKEND=claude-code uv run meta-project-benchmark tune seed-studies benchmark/back-tests/<set>.json --prompt-set <id>
```

It writes `results/tuning/seed-studies--<living-meta-analysis>--<prompt set>.json`: sensitivity per Seed study, the studies lost, and the included studies PubMed returned no report for. A candidate must keep every study the live set keeps. Pass `--replies` to share one reply file between Prompt Sets: a request two sets make alike (the same triage call, say) is then asked once.

Commit the report and the `llm-spend/benchmark/` lines the run wrote.

## Back-tests (#22)

A back-test runs the real daily search and screening blind over a past window, from an as-of date to the Seed's last search, and scores it against the Seed's own included and excluded studies.

- `back-tests/<living-meta-analysis>.json`: the back-test set. It names the Living Meta-analysis (its eligibility rule and Search Strategy are read from the evidence store), the Seed, `asOf` and `through` dates, and every Seed study whose reports entered PubMed in that window, with its PMIDs, DOIs and registry IDs, the Seed's decision, and the Seed's reason for each exclusion. An included study whose Seed data is loaded names its study file as `evidenceStudy`, so the pipeline's extraction and RoB 2 of it are scored against the Seed's. Before the Living Meta-analysis has a Search Strategy (go-live, #23), the set gives the `queries` to run.
- `results/back-test--<living-meta-analysis>--<pipeline-version>.json`: the scored report, one per Living Meta-analysis and Pipeline Version, checked against `schema/benchmark.schema.json`.

Run one with the real models (needs `ANTHROPIC_API_KEY`, or `LLM_BACKEND=claude-code` on a Claude subscription; `NCBI_API_KEY` is optional):

```sh
uv run meta-project-benchmark back-test benchmark/back-tests/<living-meta-analysis>.json
```

The records screened are saved after each search window in `checkpoints/<back-test set>/` (not committed). A run stopped by the plan's usage limit or the Spending Cap carries on from there when you run the same command again, so it loses at most the window it was in. The checkpoint belongs to one back-test (window, queries, eligibility rule and screening version): a run that differs in any of them is refused, so delete the folder to start over. It is kept after the report is written, so running the same back-test again only re-scores it.

To run it on the Maintainer's Claude subscription instead of an API key (ADR-0020), set `LLM_BACKEND=claude-code`. Like every Benchmark command, it counts against the Benchmark's own Spending Cap (`LLM_BENCHMARK_CAP_USD`, $200 a month at API prices if unset), apart from the daily run's, so commit the `llm-spend/benchmark/` lines it writes along with the report.

The site's Benchmark page (`#benchmark`) is built from every report in `results/` by `meta-project-benchmark build-site --out site/public/data`, which CI runs before each deploy.

A back-test set file looks like this:

```json
{
  "livingMetaAnalysis": "topical-ad",
  "seed": "Lax 2024, Cochrane Database Syst Rev, CD015064.pub2",
  "asOf": "2021-06-29",
  "through": "2023-06-29",
  "queries": {"pubmed": "(eczema*[tiab] OR \"atopic dermatitis\"[tiab]) AND randomized[tiab]"},
  "studies": [
    {"label": "Example 2022", "seedDecision": "include", "pmids": ["12345678"], "registryIds": ["NCT01234567"], "evidenceStudy": "example-2022"},
    {"label": "Other 2022", "seedDecision": "exclude", "seedReason": "Wrong population", "dois": ["10.1000/xyz"]}
  ]
}
```
