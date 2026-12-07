# A Reference Set is two blind agent reviewers' decisions, reconciled by the Maintainer

Prompt tuning (#89) needs an answer key for every record of each pilot's Record Snapshot (ADR-0024): about 4,200 records each, almost all of them in both snapshots. No human can screen that many in time, and the Seeds don't cover the window. So two reviewers, each a separate Claude agent session, screen every record on their own, and the Maintainer checks what a human must (#92, #93).

**The reviewers follow a written procedure**, `docs/reference-review.md`, as the daily run follows `docs/daily-run.md`. They judge each record against the pilot's eligibility criteria as the PROSPERO drafts state them, and never read the pipeline's Prompt Sets or decisions, the back-test sets or the other reviewer's files: their errors must be their own, not the pipeline's or each other's. Where the abstract does not settle a criterion they read open-access full text through `retrieval`'s own providers (`meta-project-benchmark reference-full-text`), never a paywalled page. When still unsure they include, with a reason starting `unsure:`, because every include reaches the Maintainer and a sampled exclude only might.

**Both pilots in one pass.** The worklist (`reference-worklist`) lists each record of both snapshots once, with the pilots that hold it, in chunks of 200, the Batch size. A reviewer decides it for each pilot listed. Worklists hold abstracts, so they are written to `benchmark/worklists/`, which git ignores (the repository is public, ADR-0018).

**One line per record per pilot.** A reviewer writes `benchmark/reference/<pilot>/reviewers/<reviewer>/chunk-NNN.jsonl`: key, `include` or `exclude`, the reason (required to exclude; it starts with a fixed category, so tuning can count reasons), the study and what was read. Parts per chunk let a reviewer stopped by the usage limit carry on, and `check-decisions --partial` checks the work so far. The signed-off Reference Set (`reference-set.jsonl` and `reference-set.json`, #93) has the same lines, so one reader serves the reviewers, the Maintainer's edits, the Batch split and the Tuning Run (#94).

**Studies are labels, joined by shared labels.** A study is labelled by its registry ID; a joint report of several trials joins their IDs with `+`; records sharing any one label are one study (`group_into_studies`). So a reviewer working in date order needs no knowledge of later records to group them, a joint report of twin trials and the trials' own later reports end up together, and a study counts as included when any of its records is.

**The check list** (`reconcile`) holds every record the reviewers decided differently, every set of included records they grouped differently, every study both include, and a random sample of 100 records both exclude per pilot, drawn with a recorded seed (#89, open question 3). It is written as `check-list.md`, with links and no abstracts, for the Maintainer to read on a phone, and as `check-list.json` for #93.

**Batches** (`split`) are cut once, from the signed-off Reference Set only, with a recorded seed: about 200 records each, all records of one study in one Batch, the included studies dealt out in turn so no two Batches differ by more than one, then the other records largest study first to the emptiest Batch; about a fifth of the Batches, drawn with the same seed, are held out. `batches.json` is never replaced.

## Considered Options

- **The second reviewer checks only the first one's includes and a sample of its excludes** (#89, open question 2): half the cost, but the first reviewer's misses would become the reference. The default, both screen everything, stands unless the Maintainer chooses otherwise.
- **One reviewer per pilot instead of judging both pilots in one pass**: simpler files, but nearly every record would be read twice by each reviewer for no gain.
- **A list of studies per record instead of `+`-joined labels**: more exact for joint reports, but every reader would need list handling, and grouping by any shared label gives the same studies.

## Consequences

The reviewers are Claude models, as the pipeline is, so they may share its blind spots; the Maintainer's adjudication and sample, and for systemic AD the comparison with the Drucker team's manual updates (#93), are there to limit that, and the paper states it. Twin trials reported together count as one study in study-level sensitivity. A grouping mistake splits or joins studies; the G section of the check list shows where the reviewers differ, and the Maintainer settles it.
