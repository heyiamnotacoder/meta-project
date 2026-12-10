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

# Reference Extraction: how an extractor extracts a study

This is the procedure each **reference extractor** follows (#98, ADR-0030). Two extractors, each a separate agent session, extract every study of a pilot's Reference Extraction plan on their own. Their differences are settled, item by item, and the Maintainer signs off the result. Extraction prompts are tuned against it (#100), so your study files are the answer key: be careful, not fast.

## The plan and the source pages

The plan is made once per pilot, from the signed-off Reference Set and its Batches, and each planned study's source text is fetched once:

```sh
uv run meta-project-benchmark reference-extraction-plan benchmark/reference/systemic-ad
uv run meta-project-benchmark reference-extraction-plan benchmark/reference/topical-ad \
  --seed-trials benchmark/reference/topical-ad/seed-trials.txt
uv run meta-project-benchmark reference-extraction-sources benchmark/reference/<pilot>   # needs `uv sync --extra pdf`
```

`extraction.json` then lists each study (`study`, its file id), its trial, the record it is extracted from, whether it is a `tuning` or `held-out` study, and the source text's stamp; `leftOut` lists the trials with no study and why (a Seed trial, or one reported only in a joint report). The source pages are `benchmark/worklists/extraction/<pilot>/<study>.md` (not committed: they can hold full text). Each page names the trial, the record and the source (`registry_results`, `pmc_xml`, `open_access_pdf` or `abstract`, and its reference), then gives the text.

## What you may and may not read

- **Read**: the source page of the study you are extracting, and nothing else about the trial; the pilot's definition, `evidence/<pilot>/living-meta-analysis.yaml` (its Treatments and Outcomes); the pilot's outcomes in `docs/prospero/<pilot>.md` ("Outcomes to be analysed"); this procedure.
- **Never read**: the pipeline's prompts and code that calls the model (`src/meta_project/extraction/prompt_sets/`, `src/meta_project/extraction/_extract.py`), the back-test sets (`benchmark/back-tests/`), anything under another extractor's folder, `extraction-check-list.*`, `extraction-verdicts.jsonl`, or anything about the trial on the web. You may call the extraction package's arithmetic (below).

Your session is told its name (`extractor-1` or `extractor-2`). Write only in `benchmark/reference/<pilot>/extractors/<your name>/`.

## What to extract

For each Outcome of the pilot's definition, decide from the source page:

- **Data**: the study reports the Outcome with numbers you can enter. Enter them (below).
- **Not extractable**: it reports the Outcome, but not with numbers you can enter (only a p-value, only a figure without numbers, only the other score type an SMD can't take). Write one sentence for the reader under `not_extractable`.
- **Nothing**: it doesn't report the Outcome. Leave it out.

**Time point.** Systemic: the Seed's short-term window, 8 to 16 weeks of treatment: the trial's primary endpoint time if it falls in the window, else the latest time point in the window. Topical: 1 to 16 weeks after starting treatment, the time point closest to 12 weeks; between two equally close, the later. A trial with nothing in the window is reported without data for that Outcome ("only week 24 is reported").

**Which numbers.** The randomised comparison of the trial's first randomised period, in its primary analysis set (full analysis set, or intention to treat), with its primary handling of missing data (for responders, non-responder imputation when that is primary). `total` is the number analysed for that Outcome in that arm; for a binary Outcome, `events` is the number of participants with the event. When only a percentage is given, events = percentage × total / 100, rounded half up. Adverse events (serious adverse events, withdrawals due to adverse events, local adverse events) are counted in the safety population over the same period.

**Systemic Outcomes** (changes are MDs on each score's own scale):

- `easi-50`, `easi-75`, `easi-90`: participants with at least that improvement in EASI.
- `iga-success`: IGA (or vIGA-AD) 0 or 1 with at least a 2-point reduction; if the trial reports only "IGA 0/1", use that and say so in the source note.
- `serious-adverse-events`, `withdrawals-adverse-events`: participants with at least one serious adverse event; participants who stopped the study treatment because of an adverse event.
- `easi`, `poem`, `dlqi`, `pp-nrs`: change from baseline (mean and SD). A follow-up (end of treatment) score may be entered when no change is given: say so in the source note. A percentage change is not a change in points: record it as not extractable. `pp-nrs` is the peak (worst) itch NRS; a weekly average of daily peak itch counts.

**Topical Outcomes** (continuous ones are SMDs, so one instrument per Outcome, chosen by the Seed's priority):

- `iga-success`: IGA clear or almost clear (0 or 1), with a ≥2-point improvement when the trial defines success that way.
- `clinician-signs-binary`: responders on a signs instrument other than IGA, by priority EASI, then SCORAD, SASSAD, other; of several thresholds, EASI-75 (else the trial's primary one).
- `patient-symptoms-binary`: responders on a symptoms instrument, by priority POEM, then peak itch NRS (≥4-point improvement), PO-SCORAD, other itch scales.
- `application-site-reactions`, `pigmentation-changes`, `skin-thinning`: participants with the event (burning, stinging, pain, pruritus or irritation at the application site; hypo- or hyperpigmentation; skin atrophy or thinning, including striae and telangiectasia). `withdrawals-adverse-events` as for systemic.
- `clinician-signs-continuous`: by priority EASI, SCORAD, SASSAD, body surface area, other. `patient-symptoms-continuous`: by priority POEM, peak itch NRS, PO-SCORAD, other itch scales (LIS, ISS, VAS), self-administered EASI, other. Both are **follow-up (end-of-treatment) scores**: a change from baseline is not extractable for an SMD ("only change from baseline is reported").

**SD.** Give the SD when the source does. When it gives a standard error or a 95% CI of the mean instead, work the SD out with the pipeline's own formula:

```sh
uv run python -c "from meta_project.extraction import ReportedSpread, sd_from; print(sd_from(ReportedSpread(sd=None, se=0.41, ci_lower=None, ci_upper=None), mean=-12.3, total=150))"
```

and say so in the source note ("SD from the SE"). Least-squares means and their SEs are entered like any mean.

## Mapping arms to Treatments

Map each arm to one of the definition's Treatments, at the network's level of detail. **Systemic:** drug, dose and frequency, including any loading dose (`dupilumab-600mg-300mg-q2w`); a background topical treatment that every arm gets is ignored (dupilumab with TCS vs placebo with TCS is `dupilumab-...` vs `placebo`). **Topical:** drug and concentration (`ruxolitinib-1-5pct`); topical corticosteroids by potency class (`tcs-mild`, `tcs-moderate`, `tcs-potent`, `tcs-very-potent`); vehicle is `placebo`. An arm outside the pilot's eligibility (an ineligible drug, phototherapy, an emollient arm in a systemic trial) is left out; a trial with fewer than two arms left has no data for that Outcome.

An eligible drug or dose the network doesn't hold gets a **new Treatment**, in the Seed's convention, in your `treatments.yaml`:

```yaml
treatments:
- {id: rademikibart-600mg-300mg-q2w, name: Rademikibart 600 mg then 300 mg SC q2w, version: reference-extraction, study: nct05017480}
- {id: tapinarof-1pct, name: tapinarof 1%, version: reference-extraction, study: igarashi-2024-tapinarof}
```

Systemic ids are `<drug>-<loading dose>-<dose>-<frequency>` or `<drug>-<dose>-<frequency>` in lower case (`mg` joined to the number, frequencies `od`, `bid`, `q1w`, `q2w`, `q4w`, `q8w`); topical ids are `<drug>-<concentration>pct` with a decimal point written `-` (`1.5%` is `1-5pct`). A name the network already has is not new: use that Treatment. `study` is the first of your studies that uses it.

## Design rules

- **Two or more arms on one Treatment** (two regimens that map to the same node): combine them. Counts: add events and totals. Means: total n = n₁ + n₂; mean = (n₁m₁ + n₂m₂)/n; SD = √(((n₁−1)s₁² + (n₂−1)s₂² + n₁n₂(m₁−m₂)²/n)/(n−1)). Say so in the source note.
- **Crossover**: the paired estimate if the source gives one (contrast-level data, below), else the first period's arms, else `unusable_design` with a sentence.
- **Within-participant (split-body)**: the paired estimate, else `unusable_design`.
- **Cluster-randomised**: the cluster-adjusted estimate (contrast-level), else the arms with the design effect 1 + (m − 1) × ICC, the trial's ICC or 0.05, dividing every count and total by it; say so.

Contrast-level data is an effect against one arm on the Outcome's analysis scale (the log odds ratio for a binary Outcome, the mean difference or SMD for a continuous one), with its standard error:

```yaml
outcomes:
  easi:
    baseline: {treatment: placebo}
    contrasts:
    - {treatment: drug-a-10mg, estimate: -4.1, se: 1.2}
```

## Writing a study file

Write `benchmark/reference/<pilot>/extractors/<your name>/studies/<study>.yaml`, named for the plan's `study`, in the evidence store's format:

```yaml
id: nct05131477
label: Weidinger 2024 (STREAM-AD)        # first author, year, trial name if any
pmid: '39522654'                         # the record's, if any
registry_ids: [NCT05131477]
report: journal_publication              # registry_result only when the record (page header) is a Registry Result, whatever the source text
design: parallel                         # parallel, crossover, within-participant or cluster
outcomes:
  easi-75:
  - {treatment: amlitelimab-500mg-250mg-q4w, events: 25, total: 77}
  - {treatment: placebo, events: 5, total: 75}
  easi:
  - {treatment: amlitelimab-500mg-250mg-q4w, mean: -12.3, sd: 9.1, total: 77}
  - {treatment: placebo, mean: -5.2, sd: 8.8, total: 75}
not_extractable:
  dlqi: Only the p-value of the difference is reported.
sources:
  easi-75: {file: NCT05131477, rows: [], note: 'Outcome measure 3, week 16, ITT with NRI'}
  easi: {file: NCT05131477, rows: [], note: 'Table 2, week 16, LS means; SD from the SE'}
rob2:
  easi-75:
    overall: some-concerns
    overall_support: Missing outcome data handled by NRI in 10% of participants.
    domains: {randomisation: low, deviations_from_intended_interventions: low, missing_outcome_data: some-concerns, measurement_of_the_outcome: low, selection_of_the_reported_result: low}
    support: {randomisation: Central IWRS randomisation; balanced baselines., ...}
  easi: ...
```

`sources.<outcome>.file` is the source's reference from the page header (an NCT number, `pubmed:…` or `pmc:…`), `rows` is empty, and `note` says where the numbers are (table, figure, outcome measure), the time point, the analysis set, and anything you worked out.

**RoB 2** for every Outcome with data: the five domains for a parallel trial (and `period_and_carryover` for a crossover), each `low`, `some-concerns` or `high` with one sentence of support, and the overall judgement by the tool's rule (low only if every domain is low; high if any is high, or several have some concerns that together lower confidence).

After each study, check your work so far:

```sh
uv run meta-project-benchmark check-extractions benchmark/reference/<pilot> benchmark/reference/<pilot>/extractors/<your name> --partial
```

and fix any problem it lists. Once every study is done, run it without `--partial`: it must say `complete`.

## After both extractors finish

```sh
uv run meta-project-benchmark compare-extractions benchmark/reference/<pilot>
```

compares `extractors/extractor-1` with `extractors/extractor-2` (the folders always have these names) and writes `extraction-check-list.md` (to read) and `.json` beside the plan: every difference, with what each extractor gave. A difference is an Outcome's data (`different_numbers`, `different_arms`, `different_kind`, by the Tuning Run's own agreement rule), an Outcome one gives data for and the other doesn't (`data_or_not`), an Outcome one reports without data and the other leaves out (`reported_or_not`), the design, or RoB 2 on an Outcome both give data for (`rob2`). Each is settled by a line in `extraction-verdicts.jsonl`:

```json
{"item": "nct05131477:easi", "take": "extractor-1", "by": "agent", "note": "Table 2 prints SE 1.04 for amlitelimab: extractor-2 read the placebo row."}
{"item": "nct05131477:dlqi", "take": "given", "by": "Dhruvik", "note": "Use the week 16 MMRM means.", "value": {"outcome": [...], "source": {...}, "rob2": {...}}}
```

`take` is `extractor-1`, `extractor-2` or `given` (then `value` holds the item's study-file content: for an Outcome, any of `outcome`, `source`, `rob2`, `not_extractable`, `unusable_design`; for RoB 2, `rob2`; for the design, `design`). Taking an extractor's answer on an Outcome takes its data, source and reasons for no data, and its RoB 2 unless RoB 2 has an item of its own (`<item>:rob2`, when both give data and judge it differently). A given Outcome keeps the RoB 2 already there unless it gives `rob2` or no data. Both extractors' work must pass `check-extractions` before it is compared or settled. If an extractor changes a file after verdicts are written, `compare-extractions` refuses to redraw the check list until each verdict whose difference changed is removed and settled again. A plain misreading, where the source prints one answer, is settled by an agent that reads the source page again and quotes it (`by: agent`). A judgement the procedure leaves open (time point, analysis set, whether a measure fits the Outcome, a Treatment's mapping) goes to the Maintainer in plain words, with a random sample of the agent's verdicts to spot-check; their answer is recorded with `by: <their name>`. RoB 2 items are settled by the agent. Then:

```sh
uv run meta-project-benchmark sign-off-extraction benchmark/reference/<pilot> --by <Maintainer> --on <YYYY-MM-DD> --check
uv run meta-project-benchmark sign-off-extraction benchmark/reference/<pilot> --by <Maintainer> --on <YYYY-MM-DD>
```

The first writes nothing: it checks the verdicts and lists a fixed random sample of the agent's verdicts (`sample` lines) for the Maintainer to spot-check. Sign-off is refused while a study's text is unstamped, the check list is not what the two folders give now (compare again, and settle any new item), any difference has no verdict or two, a verdict names no difference, or a settled Outcome with data has no RoB 2. The second writes the settled `studies/` and `treatments.yaml` once, and signs off `extraction.json`. From then on `tune extraction` scores against them.
