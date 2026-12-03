# The Screening Ledger is an append-only JSON Lines file, and quiet days leave no trace

Each Living Meta-analysis's Screening Ledger is `evidence/<id>/screening-ledger.jsonl`: one line per screened record, appended in the order records were screened and never rewritten. A line holds the record's identity (source id, PMID, DOI, registry IDs, title, entry date), the search window that found it, the day it was screened, the Pipeline Version, the triage judgement, and the eligibility judgement (absent when triage excluded the record). Abstracts are not stored; the record's ids lead back to them.

We chose JSON Lines over YAML (ADR-0004's format for study files) because the ledger grows by about a hundred records a month for each Living Meta-analysis and is only ever appended to. One line per record keeps each day's diff a block of added lines that reads as "these records, these decisions", keeps loading fast at tens of thousands of records, and makes "no record is screened twice" a check on one key per line.

A day with no new records must change nothing in the repository (spec #1, story 40), so the ledger cannot also record when the last search ran. What has been searched is therefore derived from the ledger itself: the first search starts at the Seed's last search date, and later searches reach 30 days back from the end of the latest window that found a record. On a quiet stretch the search widens instead of losing days, which costs a little search time and nothing else, because records already in the ledger are skipped.

The search runs in windows of at most 30 days, oldest first, and each window's records are appended before the next window is searched. The first search after a Seed covers months or years (the topical pilot's starts in June 2023), so this keeps each query under PubMed's 10,000-result limit, lets a failed run keep the windows it finished, and lets a backlog be spread over several daily runs (at most 500 records a run). A window cut short by a failure or the Spending Cap keeps the records it screened (ADR-0006); the next search reaches a full window back from that window's end, so it finds the rest.

## Considered Options

- **One YAML file per record**: readable, but thousands of tiny files, and loading them all on every run gets slow.
- **One YAML list**: reads well, but slow to parse at this size, and a list in one big file invites rewrites instead of appends.
- **A `last_searched` date in the definition**: an exact window, but every quiet day would then commit a date change, which the spec forbids.

## Consequences

The ledger file is written only by `meta_project.evidence`, like every other evidence file. The one exception is the Skeleton Living Meta-analysis's ledger, which is hand-written, made-up data so the site's PRISMA flow has something to show; it goes when the skeleton does. Fixing a wrong decision means adding a later, superseding entry type (for example an Escalation resolution, #17), not editing a line. The site's PRISMA flow and "evidence last updated" date are counted from the ledger by `reporting`.
