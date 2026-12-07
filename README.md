# Meta Project

A website of living network meta-analyses, kept current automatically. See issue #1 for the spec, `GLOSSARY.md` for the domain language and `docs/adr/` for the architecture.

## Layout

| Path | What it is |
| --- | --- |
| `evidence/` | The evidence store (ADR-0001, ADR-0004). Only `meta_project.evidence` reads or writes it. |
| `src/meta_project/` | Python pipeline modules (ADR-0003): `search`, `screening`, `retrieval`, `extraction`, `evidence`, `stats`, `reporting`, `llm` (the only door to the models, and home of the spending cap), `issues` (raises `ready-for-human` GitHub Issues), and the `pipeline` orchestrator. |
| `llm-spend/` | Monthly LLM spend logs, one line per call, checked against the spending cap (ADR-0006). Written by the daily run; `llm-spend/benchmark/` is the hand-run Benchmark's own log and cap (ADR-0025). |
| `schema/snapshot.schema.json` | The JSON contract between the pipeline and the site. |
| `site/` | Vite + React + TypeScript static site. Its types are generated from the schema. |
| `tests/` | Python tests at Seam 1 (a daily update with fake search, LLM and clock), Seam 2 (NMA engines vs R reference outputs) and Seam 3 (the snapshot contract). |
| `scripts/daily-update-claude-code.sh`, `docs/daily-run.md` | The daily update: search, screening, then inclusion as a dated version, run by a Claude Project scheduled task on a Claude subscription (ADR-0020). One commit per Living Meta-analysis that changed (`scripts/commit-evidence.sh`), plus one for the spend log, merged through a pull request. |
| `.github/workflows/daily-update.yml` | The same update on an API key, run by hand. |

## Develop

```sh
# Python (needs uv)
uv sync                  # add --extra pdf for Docling (open-access PDFs, ADR-0015)
uv run pytest            # tests
uv run mypy              # type check
uv run lint-imports      # module boundaries
uv run ruff check . && uv run ruff format --check .

# Build the site's data from the evidence store, then run the site
uv run meta-project --evidence evidence build-site --out site/public/data
cd site && npm ci && npm run dev
```

## Daily update

`uv run meta-project daily-update` searches and screens every Living Meta-analysis whose `living-meta-analysis.yaml` has a `search` block and an `eligibility_rule`, and appends what it screened to that folder's `screening-ledger.jsonl` (ADR-0005). The `search.queries` block holds one query per source: `pubmed` (E-utilities syntax), `europepmc` (Europe PMC search syntax) and `clinicaltrials.gov` (API v2 `query.term`, Essie syntax; only studies with posted results are searched). Duplicates across the three are dropped by DOI, PMID and registry ID, and preprints are rejected by rule (ADR-0007). A Claude Project scheduled task runs it every day on the Maintainer's Claude subscription, through the Claude Code backend (`LLM_BACKEND=claude-code`, ADR-0020, `docs/daily-run.md`). The `daily-update` workflow is the API-key fallback, run by hand with the `ANTHROPIC_API_KEY` secret; `NCBI_API_KEY` is optional and raises PubMed's rate limit. A Living Meta-analysis is searched only once it is live (ADR-0016); until then the run commits nothing for it. The first search after a Seed is a long backlog; it is searched in 30-day windows, oldest first, at most 500 records a run, so it is worked through over several days.

Then every eligible record not yet included is retrieved (ClinicalTrials.gov posted results first, then the PubMed abstract), Opus extracts its arm-level data for the Outcomes it reports, and each affected Outcome is re-fitted. The update gets an Update Note (facts from code; prose by Opus that may state only numbers in those facts) and a frozen, dated version, all written in one call into the Living Meta-analysis's folder, so each update is one commit (ADR-0011). Every version stays on the site at `#/<id>/<version>`. A record with no source text, a failing source, no usable extraction, or a clash with an Included Study waits for the next run.

LLM calls are capped at $50 a month (ADR-0006), counted at API prices on either backend; `LLM_MONTHLY_CAP_USD` changes it (the Claude environment's variable for the scheduled task, the repository variable for the workflow). On a subscription, hitting the plan's usage limit also stops the run and opens one issue, "Claude usage limit reached". A call that could take the month over the cap is never made: the run stops and opens one `ready-for-human` issue. Any other failure (a search source or the API down, a crash) also opens one issue, "Daily run failed", and the next successful run catches up on the missed days. An issue that is still open gets a comment instead of a duplicate. Run by hand without `GITHUB_REPOSITORY` and `GITHUB_TOKEN` set, those issues are printed instead. Runs never overlap: there is one scheduled run a day, every workflow that pushes shares the `evidence-store` concurrency group, and a scheduled run doesn't start while yesterday's pull request is still open.

```yaml
eligibility_rule: >
  Randomised controlled trials of ... in ...
search:
  seed_last_search: 2025-11-30   # the Seed Meta-analysis's last search; the first window starts here
  queries:
    pubmed: |
      ("Dermatitis, Atopic"[mh] OR ...) AND (...)
```

Each screening decision and extraction records the Pipeline Version: the Prompt Set (models, effort levels, prompts and schemas) that made it. Prompt Sets live one per file in `src/meta_project/screening/prompt_sets/` and `src/meta_project/extraction/prompt_sets/`, and a released one is locked (`lock.json`) and never edited: a change is a new file, made live by changing `LIVE` in that package (ADR-0023).

After changing `schema/snapshot.schema.json`, run `npm run generate:types` in `site/` and commit the result. The site build fails while the generated types are out of date.

The `netmeta` reference outputs in `tests/fixtures/netmeta/` are regenerated from the repository root with `Rscript tests/fixtures/netmeta/full-nma.R` (BMJ 2024 migraine network and small edge cases) and `Rscript tests/fixtures/netmeta/skeleton.R`. `Rscript tests/fixtures/netmeta/continuous.R` writes the continuous (MD and SMD) fixtures, and after it `Rscript tests/fixtures/stata/stowe-reml.R` the Stata-style REML ones. They need R with `netmeta` 3.7-0, `metafor`, `numDeriv` and `jsonlite`; R is never a runtime or CI dependency.

The `gemtc` reference outputs in `tests/fixtures/gemtc/` are regenerated with `Rscript tests/fixtures/gemtc/smoking.R` (gemtc's smoking cessation network, long chains so gemtc's own Monte Carlo error is negligible). They need R with `gemtc` 1.1-2, JAGS and `jsonlite`.

The Bayesian engine (`stats`, `BayesianModel`) samples gemtc's model with NumPyro's NUTS sampler. A Bayesian Living Meta-analysis sets `framework: bayesian` and a fixed `model.random_seed` in its `living-meta-analysis.yaml`, so every re-run gives identical output. A run whose R-hat or effective sample size misses the spec's thresholds is repeated with more draws, and fails with `NotConvergedError` if it still falls short; it never produces estimates.
