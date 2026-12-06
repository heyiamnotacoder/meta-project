# The pipeline is split into single-purpose modules, and only `evidence` touches the evidence files

The daily pipeline is a thin GitHub Actions workflow. For one Living Meta-analysis at a time, it calls these modules in order:

- `search`: date-windowed queries that return records not already in the Screening Ledger
- `screening`: Haiku triage, then Opus eligibility
- `retrieval`: registry JSON, PMC XML, or an open-access PDF converted to markdown by Docling
- `extraction`: Opus pulls per-arm data (and a crossover or cluster trial's reported estimate, ADR-0021), then the design rules are applied
- `evidence`: reads and writes the repository's evidence files; the only module that does
- `stats`: Bayesian and frequentist NMA engines behind one interface
- `certainty`: each comparison's certainty, by fixed rules from the fit and the RoB Judgements (ADR-0012)
- `reporting`: the difference between versions, Update Notes, and site JSON snapshots

They reach the language models through one more module, `llm`, the only code that talks to the Anthropic API, so the spending cap and the test fakes each have one home. Likewise `issues` is the only code that talks to the issue tracker, where Escalations, run failures and Spending Cap stops reach a human (ADR-0006).

One more module runs once per Living Meta-analysis, at launch rather than daily: `seed` loads the Seed Meta-analysis's published data tables into the evidence store through `evidence`. It is the only code that reads `seed-sources/` or spreadsheets (ADR-0012).

The site (Vite + React + TypeScript) reads only those snapshots, plus the Benchmark results that `benchmark` collects (ADR-0008). `benchmark` sits outside the daily path and is run by hand; CI only gathers the reports it has already written, before each deploy.

We chose this over one end-to-end LLM agent for three reasons. Every decision must be traceable to a pipeline version for the paper. The two stats engines must be swappable per Seed. And the evidence store (ADR-0001) must have exactly one module that writes to it.

## Consequences

Living Meta-analyses are processed one at a time, never in parallel, so commits to the evidence store never conflict. The site and the Python side share JSON Schemas (the snapshot's and the Benchmark results'), and the TypeScript types are generated from them.
