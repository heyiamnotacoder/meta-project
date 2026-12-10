# Reference review: how a reviewer screens a Record Snapshot

This is the procedure each **reference reviewer** follows (#92, ADR-0026). Two reviewers, each a separate agent session, screen every record of each pilot's Record Snapshot on their own. The Maintainer then checks where they differ, every record both include and a random sample of what both exclude, and signs off the result as the **Reference Set** (#93). Prompt tuning (#89) is scored against it, so your decisions are the answer key: be careful, not fast.

## What you may and may not read

You judge each record against the pilot's protocol, as a human reviewer would. So:

- **Read**: your worklist chunk (below); the eligibility criteria in the PROSPERO drafts, `docs/prospero/systemic-ad.md` and `docs/prospero/topical-ad.md`, section "Eligibility criteria" (Population, Intervention(s), Comparator(s), Study design); open-access full text through `reference-full-text` (below); public registry entries (ClinicalTrials.gov, EU CTR, ISRCTN) and PubMed metadata, to find or check a trial's registry ID or first author.
- **Never read**: the pipeline's prompts and decisions (`src/meta_project/screening/`, `src/meta_project/extraction/`, any `screening-ledger.jsonl` under `evidence/`), the back-test sets (`benchmark/back-tests/`), anything under another reviewer's folder, a `check-list.*` or `reference-set.*` file, or any paywalled page. Don't search the web for what others decided about a trial.

Your session is told its reviewer name (`reviewer-1` or `reviewer-2`). Write only in your own folders.

## Your worklist

The worklist is made once for both pilots:

```sh
uv run meta-project-benchmark reference-worklist benchmark/reference/systemic-ad benchmark/reference/topical-ad
```

It writes `benchmark/worklists/chunk-NNN.md` (not committed: it holds abstracts). Each chunk lists 200 records, oldest first, each once, with its ledger key, the **pilots** whose snapshot holds it, its kind (`journal_article` or `registry_result`, the results ClinicalTrials.gov posts), its identifiers, title and abstract. Most records are in both pilots: decide them for each pilot listed, in one pass.

## Deciding a record

For each pilot the record is listed for, decide **include** or **exclude** against that pilot's eligibility criteria, and nothing else.

**Include** a record when it reports a randomised controlled trial that meets every criterion of the pilot: population, intervention, comparator and design. That covers the main report, a secondary, post-hoc or observational analysis of the trial's data, a later report of its randomised period, a report of several eligible trials whose first full results were published together, and a Registry Result whose trial is eligible. A trial whose results report none of the pilot's outcomes is still included: outcomes are not a screening criterion.

A **pooled analysis of several trials** (a post-hoc or integrated analysis, an exposure-response or other model across trials) that are reported on their own is excluded, `other: pooled analysis of several trials`, with no study (`null`): the trials' own reports carry their data, and joining their IDs would merge a whole drug programme into one study. A post-hoc analysis of one trial is still that trial's report, and so is a post-hoc analysis of trials whose first full results were published together (they are one study: label it with their joined IDs), even when it gives results per trial. "Reported on their own" means in their own journal articles; results posted on a registry don't count. An analysis that joins a trial, or trials first published together, with another trial reported on its own (such as its open-label extension study) is a pooled analysis. A pooled analysis that an earlier reason already excludes (its trials are ineligible) takes that reason instead, and still has no study (`null`).

An **economic evaluation** that analyses the costs and outcomes collected within one trial is a secondary analysis of it; a cost-effectiveness model that only takes a trial's results as inputs is `not a trial report`, with no study (`null`).

A **plain-language summary** of a trial is `not a trial report`, with the trial's label.

A **correction notice** is `not a trial report` unless it reports new or changed results, in which case it is a report of its trial. A **retraction notice** is `not a trial report`, and the retracted article itself is excluded too, `other: retracted`; both keep the trial's label.

**Exclude** anything else, with a reason that starts with one of these categories and a colon, then says briefly why (`check-decisions` refuses any other start):

- `not a trial report`: a review, meta-analysis, guideline, commentary, letter, case report, correction or retraction notice, or a study that is not a trial (observational, laboratory, animal).
- `no results`: a protocol, a design paper or a registration without results.
- `preprint`.
- `not randomised`: single-arm, an open-label extension study without randomised comparison, non-randomised or quasi-randomised. A period or arm inside an eligible trial's own protocol (an open-label escape arm, a maintenance, withdrawal or long-term period) is not this: a report of it is a report of the trial, included like any secondary analysis.
- `population`: not atopic dermatitis, or not the pilot's population. Systemic: moderate-to-severe AD as each trial defines it; exclude trials in mild AD only and trials limited to other eczema or dermatitis. Topical: any clinically diagnosed AD at any severity; exclude clinically infected eczema and other forms of eczema; a trial that also enrols other people is eligible only if it reports the people with AD separately.
- `intervention`: not an eligible treatment for the pilot. Systemic: a systemic immunomodulatory medication given for at least 8 weeks, alone or with topical treatment; not phototherapy, antihistamines, supplements, probiotics or topical treatment alone. Topical: a topical anti-inflammatory used for at least one week in a standard licensed regimen (once or twice daily); not emollients, antibiotics, complementary therapies, probiotics, bandaging or wet wraps, phototherapy, lasers, historical treatments no longer used (such as coal tar), or a systemic treatment added to the topical one; trials where both arms use oral antihistamines are excluded too.
- A systemic trial in mild-to-moderate AD is not excluded on population: the protocol excludes only trials in mild AD alone. Include it with a reason starting `unsure:` that says so.
- The Maintainer reads the criteria strictly (#93, 2026-12-10), and the Reference Sets follow these rules:
  - **Systemic treatment given for less than 8 weeks** is excluded on intervention, even for a long-acting drug: one or a few doses (one infusion, two a month apart, three weekly or two-weekly doses), and a trial that does not show its treatment lasted 8 weeks.
  - **Trials limited to atopic hand (and foot) dermatitis**, with severity scored on those sites only, are excluded on population, in both pilots.
  - **A study its authors report as observational** (a cohort or observational study) is excluded `not randomised`, even if it says patients were assigned at random.
  - **Histamine receptor antagonists**, the H4 receptor too, are antihistamines: excluded on intervention.
  - **Cosmetic products** (a cosmetic cream or active ingredient, such as palmitoylethanolamide) are not recognised topical anti-inflammatories: excluded on intervention.
  - **A measurement or methods study of an unnamed trial's data** that compares no treatments is `not a trial report`, with no study.
- `comparator`: the comparison the pilot excludes (topical: the same treatment applied in a different way). Different doses or concentrations of one drug are an eligible comparison in both pilots.
- `other`: say what.

Check in that order and give the first reason that applies. When the abstract does not settle a criterion (randomisation, the population's severity, treatment length, a systemic co-treatment), read the full text before deciding:

```sh
uv run meta-project-benchmark reference-full-text benchmark/reference/<pilot> <key> --no-pdf
```

It prints the open-access full text (ClinicalTrials.gov posted results, PubMed Central) or says there is none; drop `--no-pdf` to also convert an open-access PDF (needs `uv sync --extra pdf`). It never fetches a paywalled page. If there is no full text, decide on the abstract.

If you are still unsure, **include**, with a reason that starts `unsure:` and says what is unclear. Every include goes to the Maintainer, so an unsure include gets a human look; an unsure exclude might not.

A record with no abstract, or whose source no longer has it (marked in the worklist), is decided on its title, with `"read": "title"`, unless the title suggests it may be an eligible trial: then look for its full text as above.

## Grouping records into studies

Give every included record, and every excluded record that reports or registers a specific trial (a protocol, a Registry Result of an ineligible trial, a letter about one trial), the label of its **study**:

- the trial's registry ID (`NCT05131477`, `EUCTR2021-001234-12`, `JPRN-jRCT2031210123`...), from the record or the full text; if a trial has several, use its NCT number;
- for a joint report of several trials, giving the first full results of trials published together (such as twin phase 3 trials in one paper), their IDs joined by `+` in any order (`NCT03131648+NCT03160885`): the IDs of every trial whose first full results it gives, eligible or not. A protocol or design paper covering several trials has no study (`null`): joining a programme's IDs would merge its trials into one study. Records sharing any one ID are one study, so a later report of one of those trials alone keeps its own ID. Never join IDs for a pooled, post-hoc or modelling analysis of trials already reported on their own: see above;
- for a trial with no registry ID you can find, `firstauthor-year-drug` in lower case (`smith-2025-tapinarof`), and the same label on its other records. If a later record gives that trial's registry ID, use the ID from then on, and change the earlier records' label to it too (that edit to an earlier chunk is allowed).

Only trials in people get a study label, eligible or not. A review, an observational or animal study, or any other record that reports no trial has no study (`null`). A correction or retraction notice gets the label of the trial it concerns.

A chunk may hold no records for one pilot: write that pilot's file anyway, empty.

## Writing your decisions

For worklist chunk NNN, write one file per pilot:

```
benchmark/reference/<pilot>/reviewers/<your name>/chunk-NNN.jsonl
```

with one line for each of the chunk's records listed for that pilot:

```json
{"key": "pubmed:39018058", "decision": "include", "reason": null, "study": "NCT04321512", "read": "abstract"}
{"key": "pubmed:39020001", "decision": "exclude", "reason": "not randomised: open-label single-arm extension", "study": "NCT03568162", "read": "abstract"}
{"key": "europepmc:MED/39011111", "decision": "exclude", "reason": "not a trial report: narrative review", "study": null, "read": "abstract"}
```

`read` is `abstract`, `full_text` (you read more than the abstract) or `title`. An include may give a reason (an `unsure:` one must); an exclude always does.

After each chunk, check what you have written so far:

```sh
uv run meta-project-benchmark check-decisions benchmark/reference/<pilot> benchmark/reference/<pilot>/reviewers/<your name> --partial
```

and fix any problem it lists before moving on. Once every chunk is done, run it without `--partial`: it must say `complete` for each pilot. A chunk file is never edited after the next chunk starts, except to fix a problem the check lists, or to bring it in line with a change to this procedure once you are told of one.

## After both reviewers finish

The Maintainer's check list is written per pilot by:

```sh
uv run meta-project-benchmark reconcile benchmark/reference/<pilot> \
  benchmark/reference/<pilot>/reviewers/reviewer-1 benchmark/reference/<pilot>/reviewers/reviewer-2 --seed 92
```

It writes `check-list.md` (to read) and `check-list.json` (the same items, for #93) beside the snapshot: every record the reviewers decided differently (D), every set of included records they grouped into studies differently (G), every study both include (I), and 100 records both exclude, drawn at random with the seed (E).

The Maintainer answers in plain words; an agent records each answer that sets a record's decision as a verdict in `benchmark/reference/<pilot>/maintainer.jsonl` (ADR-0028): a decision line as above, plus `"item"` (the check-list item, such as `D1`) and `"note"` (the Maintainer's words). Every record of a D or G item needs one; an approved I or E item needs none. Then:

```sh
uv run meta-project-benchmark sign-off benchmark/reference/<pilot> --by <Maintainer> --on <YYYY-MM-DD> --check  # nothing written
uv run meta-project-benchmark sign-off benchmark/reference/<pilot> --by <Maintainer> --on <YYYY-MM-DD>
uv run meta-project-benchmark split benchmark/reference/<pilot> --seed 93
```

`sign-off` writes the Reference Set (`reference-set.jsonl` and `reference-set.json`) once, and `split` cuts its Batches once.
