# PROSPERO record 1: systemic atopic dermatitis

Paste-ready text for the fields specific to the **systemic** pilot. Paste the fields in [`common-fields.md`](common-fields.md) as well. Seed Meta-analysis: the Drucker living NMA (Bayesian, R `gemtc`).

---

## Review title and basic details

### Review title

> Systemic immunomodulatory treatments for moderate-to-severe atopic dermatitis: an autonomously updated living systematic review and Bayesian network meta-analysis of randomised controlled trials

### Condition or domain being studied

> Atopic dermatitis (atopic eczema), moderate to severe, in people of any age.

### Rationale for the review

> Many systemic treatments for moderate-to-severe atopic dermatitis have been approved since 2017 (biologics targeting IL-4Rα, IL-13 and IL-31RA, and oral JAK inhibitors), and several new classes are in late-phase trials, including anti-OX40/OX40L antibodies. Most have been compared only with placebo, so network meta-analysis is needed to compare them. Living network meta-analyses keep these comparisons current, but they are updated by hand, every few months, at considerable cost. Meanwhile clinicians and guideline developers use pooled estimates that may already be out of date.
>
> This review tests whether a living network meta-analysis can be kept current autonomously: new trials are found, screened, extracted and risk-of-bias assessed by software using large language models, and the network is re-analysed, with humans involved only for pre-specified dilemmas (Escalations). To make the test fair, the review starts from the most recent published version of an established, manually maintained living NMA (Drucker et al., PROSPERO CRD42018088112), keeps its eligibility criteria, treatment definitions, outcomes and Bayesian model, and reproduces its published results before any new evidence is added. The autonomous estimates can then be compared, date for date, with each new manual update of that review.

### Review objectives

> Primary objective: to compare the efficacy and safety of systemic immunomodulatory treatments for moderate-to-severe atopic dermatitis, by Bayesian network meta-analysis, kept current by a fully automated daily update.
>
> Secondary objectives:
> 1. To estimate, for each outcome, the relative effect of every treatment versus placebo and versus each other treatment (league table), and to rank treatments (SUCRA).
> 2. To assess the certainty of each comparison by pre-specified rules.
> 3. To measure the accuracy of the autonomous method: sensitivity and specificity of automated screening, and agreement of automated data extraction and risk of bias assessment, against human reviewers (back-tests on the Seed's own studies).
> 4. To compare the autonomously updated estimates, date for date, with each manually maintained update of the Seed living NMA.

### Keywords

> atopic dermatitis; atopic eczema; systemic treatment; biologics; JAK inhibitors; dupilumab; tralokinumab; lebrikizumab; nemolizumab; upadacitinib; abrocitinib; baricitinib; amlitelimab; rocatinlimab; network meta-analysis; living systematic review; automation; large language models

### Country

See [`common-fields.md`](common-fields.md).

---

## Eligibility criteria

The eligibility rule is the Seed's (Drucker et al., JAMA Dermatology 2024).

### Population

**Included:**

> Participants of any age with moderate-to-severe atopic dermatitis, as defined by each trial.

**Excluded:**

> Trials limited to other forms of eczema or dermatitis (e.g. contact, seborrhoeic or hand eczema), and trials in mild atopic dermatitis only.

### Intervention(s) or exposure(s)

**Included:**

> Systemic (oral, subcutaneous, intramuscular or intravenous) immunomodulatory medications given for at least 8 weeks, including biologics (e.g. dupilumab, tralokinumab, lebrikizumab, nemolizumab, amlitelimab, rocatinlimab), oral JAK inhibitors (e.g. upadacitinib, abrocitinib, baricitinib) and conventional immunosuppressants (e.g. ciclosporin, methotrexate, azathioprine, mycophenolate), alone or with topical anti-inflammatory treatment. Drugs of new classes are included when they meet this definition. Each dosing regimen of each drug is a separate treatment node, as in the Seed; trials that allow concomitant topical treatment and trials that do not are pooled.

**Excluded:**

> Treatments given for less than 8 weeks; treatments that are not systemic immunomodulators (e.g. phototherapy, antihistamines, dietary supplements, probiotics); topical treatments alone.

### Comparator(s) or control(s)

**Included:**

> Any comparator, as in the Seed: placebo, another eligible systemic immunomodulatory treatment, or a different dose of the same drug. A trial whose comparison does not connect to the treatment network is included but not pooled until a linking trial is published.

**Excluded:**

> None beyond the population, intervention and study design criteria.

### Study design

> Randomised controlled trials, including multi-arm, crossover and cluster-randomised trials (handled by the design rules in the data extraction field). Results from journal publications and results posted on ClinicalTrials.gov are eligible. Excluded: non-randomised or quasi-randomised studies, and preprints.

### Context

> This Living Meta-analysis is the systemic atopic dermatitis pilot of the Meta Project, a website of autonomously updated living network meta-analyses. Its Seed Meta-analysis is the living systematic review and network meta-analysis by Drucker et al. (JAMA Dermatology 2024;160(9):936-944, doi:10.1001/jamadermatol.2024.2192; nemolizumab update, Br J Dermatol 2025;193(3):548-552, doi:10.1093/bjd/ljaf166; PROSPERO CRD42018088112), using the arm-level dataset published with the JAMA Dermatology 2024 update (Supplement 1, CC BY 4.0; searches to 3 November 2023). This is an independent review by a different team. It re-uses the Seed's published data and methods so that its results are directly comparable with the Seed's manual updates.

---

## Outcomes to be analysed

The outcomes are the Seed's. Time point: the Seed's short-term window (8 to 16 weeks of treatment).

### Main outcomes

> Change from baseline after 8 to 16 weeks of treatment, as mean difference with 95% credible interval, in:
> 1. the Eczema Area and Severity Index (EASI);
> 2. the Patient-Oriented Eczema Measure (POEM);
> 3. the Dermatology Life Quality Index (DLQI);
> 4. the Peak Pruritus Numerical Rating Scale (PP-NRS).

### Additional outcomes

> Odds ratios with 95% credible intervals, after 8 to 16 weeks of treatment, for:
> 1. EASI-50, EASI-75 and EASI-90 (proportion with at least 50%, 75% and 90% improvement in EASI);
> 2. success on the Investigator Global Assessment (prioritising a score of 0 or 1 with at least a 2-point reduction);
> 3. serious adverse events;
> 4. withdrawal due to adverse events.

---

## Timeline of the review

### Review timeline

> Start date: `⟨FILL: the date you submit⟩`. End date: `⟨CONFIRM: suggested 31 December 2028⟩`. This is a living network meta-analysis: it is updated daily for as long as it runs, and the end date marks the end of the planned evaluation period. It will be extended by amendment if the review continues.

---

## Searching and screening

### Search date restrictions

> Only records added to the databases (or updated, for ClinicalTrials.gov) after the Seed Meta-analysis's last search, on 3 November 2023, are searched. Earlier studies come from the Seed Meta-analysis.

### Other relevant information about searching and screening

Paste after the common text from `common-fields.md`:

> Accuracy of the frozen screening prompt set on held-out records: the screening prompts were developed on records from this review's search period (3 November 2023 to 5 December 2026) scored against a reference screening: two independent AI reviewers (Claude models, like the pipeline's, so they may share its blind spots), with every disagreement between them, every included record and a random sample of 100 records both excluded checked by a human reviewer. About a fifth of those records (799, in batches drawn at random before development began) were held out of development. After the prompts were frozen (prompt set screening-4), they were screened once: sensitivity 19 of 19 included studies (100%), specificity 758 of 763 records (99.3%), and 3 records (0.4%) held for a human as uncertain. Of the 5 records wrongly kept, 3 were held for a human as uncertain (two with no abstract, one with neither title nor abstract), and 2 were secondary analyses of a trial whose four-week treatment period is shorter than this review's minimum; their abstracts do not give it.

---

## Data collection process

### Data extraction from published articles and reports

Paste after the common text from `common-fields.md`. These are the rules the extraction model reads, word for word (the Living Meta-analysis's `extraction_rule`):

> Time point: the short-term window, 8 to 16 weeks of treatment: of the visits at which the trial reports the Outcome, the primary endpoint's if it falls in the window, otherwise the latest one in the window. Weeks of treatment count from randomisation: a trial that randomises after an open-label period takes them in its randomised period. An Outcome reported only outside the window is reported without numbers.
>
> Which numbers: the randomised comparison of the trial's first randomised period, in its primary analysis set (full analysis set or intention to treat), with its primary handling of missing data (for responders, non-responder imputation when that is primary). The number analysed is the number in that analysis for that Outcome and arm. A responder percentage gives events = percentage x number analysed, rounded half up; when the source gives no number analysed for an arm, the number randomised to it (from the total and the allocation ratio, if that is all it gives). Responder rates given only as a model's estimates (adjusted, imputed or posterior proportions) are used as given. Serious adverse events and withdrawals due to adverse events are counted in the safety population over the same period; when the trial counts them only over a longer period (all of treatment, or treatment and follow-up), that period is used.
>
> Outcomes: EASI-50, EASI-75 and EASI-90 are participants with at least that improvement in EASI. IGA success is IGA (or vIGA-AD) 0 or 1 with at least a 2-point reduction; when the trial reports only "IGA 0 or 1", that is used. Serious adverse events are participants with at least one; withdrawals due to adverse events are participants who stopped the study treatment because of an adverse event. EASI, POEM, DLQI and peak pruritus NRS are changes from baseline in points on each score's own scale (the children's versions of DLQI count as DLQI); an end-of-treatment score may be given when no change is; a percentage change is not a change in points. Peak pruritus NRS is the worst-itch numeric rating scale, including a weekly average of daily worst itch.
>
> Treatments: each arm maps to its drug, dose and frequency, including any loading dose, whatever its route; the same dose without its loading dose is a different Treatment, and a dose the source does not give is its own Treatment ("dose not reported"). A background topical treatment, or rescue treatment, that every arm may get is ignored (drug with topical corticosteroids against placebo with topical corticosteroids is drug against placebo). Two cohorts of one trial randomised separately to the same arms (for example with and without topical corticosteroids) are combined arm by arm. An arm outside the eligibility rule (an ineligible drug, phototherapy, an emollient) is left out.
>
> Spread: a spread a trial registry gives without saying what it is is the standard error for least-squares means and the standard deviation otherwise.

---

## Planned data synthesis

### Strategy for data synthesis

> Each outcome is analysed by random-effects Bayesian network meta-analysis in the Seed's statistical framework, reimplemented in Python and checked against R `gemtc` (version 1.0-2, as used by the Seed): the same likelihood and link (normal/identity for continuous outcomes, binomial/logit for binary outcomes), arm-level likelihood with study-specific baselines, and the Seed's priors (non-informative priors for continuous outcomes; for binary outcomes a normal prior on the log odds ratios whose 95% range spans 1/30 to 30). Multi-arm trials are modelled with their within-trial correlation. Results are reported as mean differences or odds ratios with 95% credible intervals for every pair of treatments (league table), and treatments are ranked by SUCRA. Analyses use fixed random seeds and are accepted only after convergence (potential scale reduction factor R-hat < 1.01 and effective sample size > 1000 for all reported parameters).
>
> Before any new evidence is added, the Seed's published results are reproduced from its own dataset (Seed Reproduction). The tolerance, once convergence is achieved, is ±0.02 on the log odds ratio scale for each posterior median and 95% credible interval bound (or twice the Monte Carlo standard error, if larger), and ±3 percentage points for SUCRA. `⟨CONFIRM: tolerance for mean-difference outcomes, to be set in Seed Reproduction (#10) before submitting⟩` Differences that remain are traced to data entry, estimator differences or errors in the Seed, and are published with the review.
>
> Every time evidence changes, each affected outcome's network is re-fitted. Network connectivity is re-checked; studies that do not connect are included but not pooled. Consistency is assessed by node-splitting for every comparison with both direct and indirect evidence, and by a global design-by-treatment interaction test. If an update introduces significant inconsistency (a node-split p < 0.05, or a significant global design-by-treatment test), the update is held and raised to a human reviewer. If an update moves any treatment-versus-placebo credible interval across the null, reverses the direction of an effect, or changes the top-ranked treatment (a Conclusion Flip), it is published with a visible "pending human check" marker.
>
> Each update is published as a new dated, citable version with an Update Note. Its facts (the Included Study added, the outcomes it entered, and how each estimate and ranking moved) are generated by code from the difference between versions. A language model writes 2 to 3 sentences of prose limited to those facts.
>
> Sensitivity analysis: a class-level analysis where the Seed reports one. Where data are insufficient for a network, results are described narratively.

### Analysis of subgroups or subsets

> As in the Seed, trials in adults (including mixed adult and adolescent trials where most participants are adults) and trials in children are analysed in separate networks. No other subgroup analyses are planned.

---

## Additional information

### Check for similar records already in PROSPERO

PROSPERO will flag the Seed's own record (CRD42018088112) and probably other atopic dermatitis NMAs. Reason to give:

> This review deliberately re-uses the eligibility criteria, treatment definitions, outcomes and statistical model of the Drucker living NMA (CRD42018088112), starting from its published dataset, so that the two can be compared. It is distinct in method and team: it is maintained by a fully automated pipeline (machine screening, extraction and risk of bias assessment, with humans only for pre-specified Escalations), it is run by an independent team, and its primary methodological aim is to measure how closely autonomous updating matches the manually maintained review over time.

### Details of any existing review of the same topic by the same authors

> None. The Seed Meta-analysis is by a different team (see "Context").
