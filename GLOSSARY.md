# Meta Project

A collection of living meta-analyses that are re-run automatically whenever a newly published trial qualifies for them.

## Language

### Structure

**Meta Project**:
The whole collection of Living Meta-analyses, published together as one website.
_Avoid_: platform, hub

**Living Meta-analysis**:
A network meta-analysis of many treatments for one condition, kept current by a daily search. It owns one Search Strategy, one eligibility rule and one Extraction Rule.
_Avoid_: meta project (for a single topic), living review, topic

**Live**:
A Living Meta-analysis is live once it is searched daily. It goes live only after every launch step: the Maintainer has signed off its loaded Seed data, its Seed Reproduction accounts for every published result, its PROSPERO registration (or the start of its Proof of Concept) is recorded, and it has a Search Strategy (ADR-0016). Being on the site needs only the first two, and registration.
_Avoid_: launched, switched on, enabled

**Proof of Concept**:
A Live Living Meta-analysis that is not yet registered on PROSPERO, run so the Maintainer can check the automation on trials newer than its Seed before registering. Nothing from it is on the site until it is registered; the versions it wrote are then published, marked as a Proof of Concept (ADR-0021).
_Avoid_: dry run, beta, pilot run

**Outcome**:
One endpoint inside a Living Meta-analysis, with its own treatment network and pooled estimates. Binary (events per arm, pooled as odds ratios) or continuous (mean, SD and n per arm, pooled as a mean difference, or a standardised mean difference when trials use different scales) (ADR-0014). The daily update extracts both kinds; an SD a trial gives only as a standard error or a 95% CI is derived by the Cochrane Handbook's formulas (ADR-0016). A continuous Outcome is defined as change-from-baseline scores or as follow-up scores (the score at the timepoint); an MD Outcome pools a trial that gives the other type, an SMD Outcome escalates it (ADR-0016).
_Avoid_: endpoint (in prose), result

**Effect measure**:
How an Outcome compares two Treatments: the odds ratio (OR) for a binary Outcome; the mean difference (MD) or standardised mean difference (SMD) for a continuous one. The statistics work on its analysis scale, where no effect is 0 (the log odds ratio, or the difference itself); the site shows odds ratios as ratios (ADR-0014).
_Avoid_: effect size (for the measure itself), metric

**Treatment**:
One node in a Living Meta-analysis's network, defined at the same granularity as the Seed Meta-analysis. A newly eligible drug becomes a new Treatment automatically.
_Avoid_: arm, intervention (when meaning a node), drug (when meaning a node)

### Evidence

**Seed Meta-analysis**:
The recent, most complete published meta-analysis that a Living Meta-analysis is rebuilt from at launch. Its included studies, Treatment definitions and statistical framework (Bayesian or frequentist) are all carried over.
_Avoid_: base paper, source review

**Seed Reproduction**:
Recreating the Seed Meta-analysis's pooled results from its own per-study data tables. A Living Meta-analysis goes live only once its Seed Reproduction matches the published results (pooled estimates, and rankings where the Seed printed them), or every one that does not match is traced: what explains the difference is recorded, with its evidence, for the Maintainer to accept. An Outcome the Seed published no results for has nothing to reproduce, and the record says so.
_Avoid_: baseline (a contrast-level study's baseline arm is another thing), initial analysis

**Search Strategy**:
The saved database queries for one Living Meta-analysis, one per searched database. The search window starts at the Seed Meta-analysis's last search date.

**Screening Ledger**:
The permanent record of every search hit ever screened for a Living Meta-analysis and the decision made on it. It is the source of the PRISMA flow, and no hit is screened twice.
_Avoid_: search log, history

**Source Text**:
The text an Included Study's data was extracted from, kept beside it in the evidence store: the trial's posted registry results, its open-access full text (PubMed Central XML or an open-access PDF), or else its abstract, whichever was best (ADR-0015). Paywalled text is never fetched.
_Avoid_: full text (when the abstract was all there was), paper

**Pipeline Version**:
The model IDs plus the Prompt Set that made an automated decision. Every Screening Ledger entry, extraction, RoB judgement and Update Note records the part that made it (screening's, extraction's or the Update Note's), so each decision can be scored against that version's Benchmark. A Benchmark report names the whole Pipeline Version it scored: screening and extraction together.
_Avoid_: model version, prompt version (alone)

**Prompt Set**:
One named, complete version of what a scored pipeline stage sends its models: for screening, the triage and eligibility models, effort levels, system texts and output schemas; for extraction, the model, effort level, system text and output schema. Its id (such as `screening-2` or `extraction-9`) is the prompt-set part of the Pipeline Version. A released Prompt Set is locked and never changes: a change, even of only a model or an effort level, is a new Prompt Set. Each stage has one live Prompt Set, which the daily run, the Dummy Studies and the back-test use; a candidate is run only by naming it (ADR-0023).
_Avoid_: prompt, prompt version, prompt template

**Extraction Rule**:
A Living Meta-analysis's protocol rules for the data each Outcome takes: the time window, analysis set, instruments in order of preference, and how arms map to Treatments. It is its PROSPERO record's data extraction field, word for word, and the extraction model reads it (ADR-0032).
_Avoid_: extraction criteria, data rules

**Included Study**:
A trial that meets a Living Meta-analysis's eligibility rule. It contributes to every Outcome it reports data for, and to no others.
_Avoid_: added study, new RCT (once included)

**Contrast-level data**:
An Included Study's effect estimates for one Outcome instead of its arms: each arm's estimate vs a baseline arm on the analysis scale, with its standard error (and, for two or more contrasts, the baseline arm's standard error, their covariance). Pooled with arm-level studies as `gemtc`'s `data.re` is; used for a crossover trial's paired estimate, a cluster trial's cluster-adjusted estimate and Seed rows that give only a difference (ADR-0017).
_Avoid_: summary data, aggregate data (both also describe arm-level data)

**Included but not pooled**:
An Included Study that reports an Outcome but adds nothing to its pooled estimate, listed on the site with the reason: reported but data not extractable, an unusable design, not connected to the network (it joins once a linking trial arrives), or a trial of an Age Group the Living Meta-analysis doesn't analyse.
_Avoid_: excluded (it is still an Included Study), dropped

**Age Group**:
The protocol's split of trials by age, analysed as separate networks: children when every participant is under 18 (children, adolescents or both) or most are; adults otherwise, including mixed adult and adolescent trials of mostly adults. Extraction records each trial's; a Living Meta-analysis may analyse only one, and lists trials of the other as included but not pooled (ADR-0031).
_Avoid_: population (the eligibility criterion), subgroup

**Design Rule**:
A Cochrane Handbook rule that turns a multi-arm, crossover, cluster or split-body trial's reported arms into data that counts no patient twice: arms on one Treatment combined, a crossover trial's paired estimate or else its first-period data, a cluster trial's cluster-adjusted estimate or else its arms divided by its design effect, a split-body (within-participant) trial divided by the design effect of a pair, 1 + ICC (ADR-0006).
_Avoid_: design adjustment, unit-of-analysis fix

**Unusable Design**:
An Outcome of an Included Study that no Design Rule can turn into usable data, such as a crossover trial with neither paired nor first-period data. It is Included but not pooled, listed with its reason, and it is not an Escalation.
_Avoid_: invalid design, excluded design

**Registry Result**:
Trial results posted on a trial registry (e.g. ClinicalTrials.gov) before any journal publication. It counts as evidence and is replaced by the journal publication, matched on registry ID, once that appears. Preprints are never evidence.
_Avoid_: unpublished data, grey literature

**RoB Judgement**:
An Included Study's risk of bias judgement for one Outcome, overall and for each domain: RoB 2, or a Seed's RoB 1 for the whole study. A Seed study keeps the Seed's own judgements; a study the pipeline includes is judged by Opus when its data is extracted, under that extraction's Pipeline Version. A Seed that used the original Cochrane tool (RoB 1, once per study, as the systemic Seed did) keeps that judgement as it is; its overall follows the Cochrane rule (any domain high is high, all low is low, otherwise unclear), and certainty counts unclear as some concerns.
_Avoid_: quality score, bias rating

**Certainty**:
How far to trust one comparison's estimate: high, moderate, low or very low. It is worked out by fixed rules, never by a model, from five CINeMA domains: within-study bias (the RoB Judgements, weighted by how much each study contributes), reporting bias (small-study effects, with 10 or more direct studies), imprecision, heterogeneity and incoherence.
_Avoid_: confidence (alone), quality of evidence, GRADE rating

**Skeleton Living Meta-analysis**:
A made-up Living Meta-analysis (fictional Treatments and trials) that exercises every layer end to end, from the evidence store to the site. It has no Seed, so it is exempt from Seed Reproduction. It is never Live, and it leaves the site as soon as a real Living Meta-analysis is on it. Its fictional trials are not Dummy Studies: they test the plumbing, not one decision.
_Avoid_: demo topic, example analysis

### Change

**Update Note**:
A dated, human-readable entry on a Living Meta-analysis explaining what changed and why, e.g. which study was added and which Outcomes it entered.
_Avoid_: changelog, what's new (in code)

**Escalation**:
A dilemma the automation may not resolve on its own, raised to a human. The affected study is held out of every Outcome until a human resolves it. Triggers: uncertain eligibility, an Outcome definition mismatch, a possible duplicate of an Included Study, or a retraction or expression of concern. New inconsistency in a network is also an Escalation, and it holds the whole update.
_Avoid_: alert, flag, review request

**Conclusion Flip**:
An update that moves any Treatment-vs-placebo interval across the null, reverses an effect's direction, or changes the top-ranked Treatment. It is a soft Escalation: the update still publishes, marked as pending a human check.

**Spending Cap**:
The most the pipeline may spend on language models in one calendar month (UTC). A call that could take the month's spend over it is not made, and the run stops and raises an issue for a human. It is not an Escalation: no study is held, and the next month's runs catch up. On a Claude subscription it counts what the calls would have cost on the API (ADR-0020). The hand-run Benchmark has a cap of its own (ADR-0027).
_Avoid_: budget, quota

### Validation

**Benchmark**:
A fixed set of cases with known correct answers that the automation is scored against: real studies from back-tests, synthetic Dummy Studies, and reference statistical results.
_Avoid_: test set, eval

**Back-test**:
A Benchmark run that applies the pipeline blind to a past window (from an as-of date to the Seed's last search) and scores its screening against the Seed's own included and excluded studies, and its extraction and RoB 2 judgements against the Seed's own data for the studies both included.
_Avoid_: retrospective test, replay

**Back-test Set**:
The reference standard of a Back-test: the Seed's studies whose reports appeared in the window, with their identifiers, the Seed's decision on each and its reason for each exclusion. The window runs from the **as-of date** to the Seed's last search.
_Avoid_: gold standard, labels

**Record Snapshot**:
Every record a Living Meta-analysis's Search Strategy found over its Proof of Concept window (the Seed's last search to the snapshot date), searched once and frozen, so every screening run that tunes the prompts (#89) sees the same records. It keeps each record's identifiers, title, dates and a hash of its abstract; the abstract is fetched again when needed.
_Avoid_: search dump, record set, corpus

**Reference Set**:
The answer key prompt tuning (#89) is scored against: one decision (include or exclude), reason and study for every record of a Record Snapshot. Two reference reviewers screen every record on their own (`docs/reference-review.md`), and the Maintainer settles their differences, checks a sample and signs it off.
_Avoid_: gold standard, labels, ground truth

**Maintainer verdict**:
The Maintainer's answer to a check-list item, recorded as a decision line in `maintainer.jsonl` with the item it answers and the Maintainer's words (ADR-0028). It settles a disagreement or overturns what both reviewers decided; a reviewer's own decision is a _reference decision_.
_Avoid_: adjudication (for the file), override

**Batch**:
About 200 records of a Reference Set, cut once by a fixed seed after sign-off, with every record of one study in the same Batch and the included studies spread evenly. Prompt Sets are tuned and scored Batch by Batch.
_Avoid_: fold, split, chunk

**Held-out Batch**:
One of the Batches (about a fifth) set aside when the Batches are cut, never used to tune, and scored once, on a locked Prompt Set. Its score is the one reported.
_Avoid_: test set, validation set

**Reference Extraction**:
The checked data of each trial a Reference Set includes that is new to the network: two agents extract it independently from the text the daily run reads, each difference is settled (plain misreadings by a re-read with a quote, judgements by the Maintainer), and the Maintainer signs it off (#98, ADR-0030). A study is held out when its record is in a Held-out Batch; extraction Tuning Runs are scored against it (ADR-0025).
_Avoid_: gold data, ground truth

**Reference extractor**:
One of the two agent sessions that extract a Reference Extraction's studies blind to each other, following `docs/reference-review.md`, each into its own folder (`extractor-1`, `extractor-2`); like a reference reviewer for screening (#98, ADR-0030).
_Avoid_: annotator, rater

**Tuning Run**:
A Benchmark run that scores one Prompt Set on fixed inputs against a reference standard checked by people, so candidate prompts can be compared: screening on Record Snapshot records (#94), extraction on reference-included studies and the Seeds' own studies (#99). It searches nothing and writes nothing to the evidence store; held-out inputs are scored once, only with a locked Prompt Set (ADR-0025, ADR-0027).
_Avoid_: eval run, experiment

**Seed-study check**:
The regression check of screening prompt tuning: a Prompt Set screens the PubMed reports of every study a Back-test Set's Seed included, and is scored on how many of those studies it keeps. A candidate must keep every study the live set keeps (ADR-0029).
_Avoid_: regression test, back-test (for this check)

**Dummy Study**:
A synthetic trial record written to test one specific decision, such as an Escalation trigger or a design rule. It never enters a Living Meta-analysis.
_Avoid_: fake study, mock study
