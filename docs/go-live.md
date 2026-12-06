# Going live

How a pilot starts its daily updates (ticket #23, spec #1 launch procedure, ADR-0016). The daily update runs every day from a Claude Project scheduled task, on the Maintainer's Claude subscription ([daily-run.md](daily-run.md), ADR-0020). It searches a Living Meta-analysis only once that one is **live**, and its log lists what each of the others still waits for:

```
topical-ad: not live yet (the Maintainer has not signed off the loaded Seed data; no PROSPERO registration or proof-of-concept start is recorded)
```

## Once for the repository

1. **Turn on the daily run.** Create a daily scheduled task in this Claude Project, starting a fresh session each time, with the prompt "Run today's daily update by following docs/daily-run.md". It runs on your Claude subscription, so no API key is needed (ADR-0020). To pay per use instead, add the `ANTHROPIC_API_KEY` secret and restore the workflow's schedule. `NCBI_API_KEY` is optional (faster PubMed).
2. **Turn on GitHub Pages** (Settings → Pages → Source: GitHub Actions). The repository is public, so Pages is free. Restricted Seed source files are fetched, not committed (ADR-0018).
3. Optional: set `LLM_MONTHLY_CAP_USD` in the Claude environment's variables (the repository variable is for the API-key workflow). The default cap is $50 a month at API prices (ADR-0006).

## For each pilot, in this order

Each step is one line in `evidence/<id>/living-meta-analysis.yaml`, committed by the person who did it.

1. **Check the loaded Seed data and sign it off.** Under `seed:` add
   `data_signed_off: {by: <your name>, date: <YYYY-MM-DD>}`.
   With Seed Reproduction already accounted for, this puts the pilot's page on the site, and the made-up Skeleton pages leave it.
2. **Start the Proof of Concept** (ADR-0021). At the top level add
   `proof_of_concept: {by: <your name>, date: <YYYY-MM-DD>}`.
   The next daily run starts from the Seed's last search date and catches up to today. Nothing from it is on the site, and the pilot's page leaves the site meanwhile. The evidence files are committed to this public repository as usual. Instead, each run that adds trials reports them, with the Update Note and the study files to check, on the issue "Proof of Concept: <id> included new trials", and the issue "Proof of Concept: <id> has searched up to today" says when the catch-up is done and it is time to recheck everything.
3. **Register on PROSPERO** once you are satisfied (drafts in `docs/prospero/`; say that a Proof of Concept came first: PROSPERO turns away reviews whose data extraction is finished). Then add the number at the top level: `prospero: CRD42…`. The page comes back with the PROSPERO link, and every version written during the Proof of Concept is published, marked as such. Keep the `proof_of_concept` line as the record of when it began.

Skipping step 2 and registering first also works: the daily runs then start at step 3.

## What the first runs do

The first run catches up from the Seed's last search, 30 days of records at a time and at most 500 records a run, so a long backlog takes several days (ADR-0005). Every record goes into the Screening Ledger. Anything uncertain, a possible duplicate, or an Outcome mismatch becomes an Escalation with a `ready-for-human` issue. Eligible studies are included as dated versions with an Update Note.

Topical AD (first window 2023-06-29): on 2026-12-05 the Search Strategy found about 4,000 PubMed records since then, 1,400 in Europe PMC (mostly the same ones) and 111 ClinicalTrials.gov studies with results. Expect about 4,300 records after duplicates are removed, so about 9 daily runs. If a run reaches the monthly cap, it stops, opens an issue and resumes next month (or when the cap is raised).

## Systemic AD

Systemic AD's Seed is Drucker et al., JAMA Dermatol 2024 (Supplement 1, #10). Its definition takes the same three queries as topical AD, with `search.seed_last_search` 2023-11-03, the Seed's last search (the parser refuses any other date). Its Seed Reproduction is recorded (`evidence/systemic-ad/seed-reproduction.yaml`) for all ten Outcomes: the Seed's printed results (eTables 1, 3, 5, 7 and 9 to 12) match or have a traced mismatch, and the two Outcomes it published no results for are marked so. The run fits the Seed's own priors and takes about two hours. The Maintainer signed off the loaded data on 2026-12-06 (`seed.data_signed_off`). It goes live once a proof of concept is started (`proof_of_concept`) or the PROSPERO registration is recorded.
