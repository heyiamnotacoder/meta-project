# PROSPERO record 2: topical atopic dermatitis

Paste-ready text for the fields specific to the **topical** pilot. Paste the fields in [`common-fields.md`](common-fields.md) as well. Seed Meta-analysis: the Cochrane NMA, Lax 2024 (frequentist, Stata multivariate REML).

---

## Review title and basic details

### Review title

> Topical anti-inflammatory treatments for atopic eczema: an autonomously updated living systematic review and network meta-analysis of randomised controlled trials

### Condition or domain being studied

> Atopic eczema (atopic dermatitis) of any severity, in people of any age.

### Rationale for the review

> Topical anti-inflammatory treatments are the mainstay of eczema treatment, and new topical drug classes keep arriving (JAK inhibitors, PDE-4 inhibitors, aryl hydrocarbon receptor activators). The most complete comparison, a Cochrane network meta-analysis of 291 trials (Lax et al. 2024), searched to June 2023 and is not kept up to date, so new trials are not reflected in its estimates. Updating it by hand would take months.
>
> This review tests whether a network meta-analysis can be kept current autonomously: new trials are found, screened, extracted and risk-of-bias assessed by software using large language models, and the network is re-analysed, with humans involved only for pre-specified dilemmas (Escalations). It starts from the Cochrane NMA, keeps its eligibility criteria, treatment definitions, outcomes and frequentist model, and reproduces its published results before any new evidence is added. It is the frequentist companion to a Bayesian pilot (systemic treatments for atopic dermatitis), so the autonomous method is tested in both statistical frameworks.

### Review objectives

> Primary objective: to compare the efficacy and local safety of topical anti-inflammatory treatments for atopic eczema, by frequentist network meta-analysis, kept current by a fully automated daily update.
>
> Secondary objectives:
> 1. To estimate, for each outcome, the relative effect of every treatment versus placebo/vehicle and versus each other treatment (league table), and to rank treatments (SUCRA).
> 2. To assess the certainty of each comparison by pre-specified rules (CINeMA domains).
> 3. To measure the accuracy of the autonomous method: sensitivity and specificity of automated screening, and agreement of automated data extraction and risk of bias assessment, against human reviewers (back-tests on the Seed's own studies).

### Keywords

> atopic eczema; atopic dermatitis; topical corticosteroids; topical calcineurin inhibitors; tacrolimus; pimecrolimus; topical JAK inhibitors; ruxolitinib; delgocitinib; crisaborole; roflumilast; tapinarof; network meta-analysis; living systematic review; automation; large language models

### Country

See [`common-fields.md`](common-fields.md).

---

## Eligibility criteria

The eligibility rule is the Seed's (Lax et al., Cochrane Database of Systematic Reviews 2024, CD015064).

### Population

**Included:**

> People of any age, sex, ethnicity or disease severity with a clinical diagnosis of atopic eczema (atopic dermatitis), established by diagnostic criteria (or a modified version) or by a healthcare professional. Trials that include other participants are eligible only if data for the participants with atopic eczema are reported separately.

**Excluded:**

> Clinically infected eczema; other forms of eczema (irritant or allergic contact eczema, hand eczema, discoid, asteatotic, frictional, stasis, photosensitive or seborrhoeic eczema).

### Intervention(s) or exposure(s)

**Included:**

> Topical anti-inflammatory treatments used for at least one week in a standard licensed regimen (once or twice daily), including: topical corticosteroids (alone or combined with an antimicrobial or salicylic acid), grouped by potency (mild, moderate, potent, very potent) using the Seed's potency classification; topical calcineurin inhibitors (tacrolimus, pimecrolimus); topical PDE-4 inhibitors (e.g. crisaborole, roflumilast, difamilast); topical JAK inhibitors (e.g. ruxolitinib, delgocitinib); topical aryl hydrocarbon receptor activators (e.g. tapinarof); and any other well-characterised novel topical anti-inflammatory treatment. As in the Seed, each drug and concentration is a separate treatment node (topical corticosteroids by potency class). New drugs are added as new nodes at the same level of detail.

**Excluded:**

> Emollients alone; topical antibiotics alone; complementary therapies; topical probiotics; bandaging or wet wraps; phototherapy; lasers; systemic treatments, including trials that combine a systemic treatment with the topical treatment; historical treatments no longer used (e.g. coal tar); regimens used for less than one week or outside licensed frequency; trials where both arms use oral antihistamines; trials comparing the same treatment applied in different ways.

### Comparator(s) or control(s)

**Included:**

> Another eligible topical anti-inflammatory treatment; placebo, vehicle or emollient (one combined node); or no treatment (a separate node; where both arms of a no-treatment trial allow emollient, the control arm joins the placebo/vehicle/emollient node).

**Excluded:**

> Comparisons of the same treatment with a different method of application.

### Study design

> Randomised controlled trials, including within-participant (e.g. left-right) trials, multi-arm trials, crossover trials and cluster-randomised trials (handled by the design rules in the data extraction field). Results from journal publications and results posted on ClinicalTrials.gov are eligible. Excluded: non-randomised or quasi-randomised studies, and preprints.

### Context

> This Living Meta-analysis is the topical atopic dermatitis pilot of the Meta Project, a website of autonomously updated living network meta-analyses. Its Seed Meta-analysis is the Cochrane review by Lax et al., "Topical anti-inflammatory treatments for eczema: network meta-analysis" (Cochrane Database Syst Rev 2024;8:CD015064, doi:10.1002/14651858.CD015064.pub2; search 29 June 2023; data in OSF project doi:10.17605/OSF.IO/6UJGA). This is an independent review by a different team. It re-uses the Seed's published data and methods so that its results are directly comparable with the Seed.

---

## Outcomes to be analysed

The outcomes are the Seed's network outcomes. Time point: short-term, 1 to 16 weeks after starting treatment, using the time point closest to 12 weeks, with the Seed's rules for choosing between equidistant time points. Each outcome uses the Seed's hierarchy of measurement instruments (for example POEM before PP-NRS for symptoms, and EASI before SCORAD for signs).

### Main outcomes

> 1. Patient-reported symptoms of eczema, binary (odds ratio) and continuous (standardised mean difference, re-expressed on the POEM scale).
> 2. Clinician-reported signs of eczema, binary using instruments other than IGA (odds ratio) and continuous (standardised mean difference, re-expressed on the EASI scale).
> 3. Investigator Global Assessment: proportion clear or almost clear (odds ratio).
>
> All with 95% confidence intervals.

### Additional outcomes

> Local adverse effects (odds ratios with 95% confidence intervals, short-term): application-site reactions; pigmentation changes; skin thinning or atrophy; withdrawal due to adverse events.
>
> Health-related quality of life and long-term eczema control are not analysed, because the Seed could not form networks for them; they will be added by amendment if enough trials accumulate.

---

## Timeline of the review

### Review timeline

> Start date: `⟨FILL: the date you submit⟩`. End date: `⟨CONFIRM: suggested 31 December 2028⟩`. This is a living network meta-analysis: it is updated daily for as long as it runs, and the end date marks the end of the planned evaluation period. It will be extended by amendment if the review continues.

---

## Searching and screening

### Search date restrictions

> Only records added to the databases (or updated, for ClinicalTrials.gov) after the Seed Meta-analysis's last search on 29 June 2023 are searched. Earlier studies come from the Seed Meta-analysis.

### Other relevant information about searching and screening

Paste after the common text from `common-fields.md`:

> Accuracy of the frozen screening prompt set on held-out records: the screening prompts were developed on records from this review's search period (29 June 2023 to 5 December 2026) scored against a reference screening: two independent AI reviewers (Claude models, like the pipeline's, so they may share its blind spots), with every disagreement between them, every included record and a random sample of 100 records both excluded checked by a human reviewer. About a fifth of those records (800, in batches drawn at random before development began) were held out of development. After the prompts were frozen (prompt set screening-4), they were screened once: sensitivity 8 of 8 included studies (100%), specificity 788 of 790 records (99.7%), and 1 record (0.1%) held for a human as uncertain (a report of an included trial, so it counts as found). The two records wrongly kept were a trial report retracted after publication (retractions are raised to a human reviewer once known) and an economic model built on two trials' data.

---

## Data collection process

### Data extraction from published articles and reports

Paste after the common text from `common-fields.md`. These are the rules the extraction model reads, word for word (the Living Meta-analysis's `extraction_rule`):

> Time point: short-term, 1 to 16 weeks after starting treatment: of the visits at which the trial reports the Outcome, the one closest to 12 weeks (a visit after treatment ended counts, if it is in the window); between two equally close, the later. An Outcome reported only outside the window is reported without numbers.
>
> Which numbers: the randomised comparison of the trial's first randomised period, in its primary analysis set (full analysis set or intention to treat), with its primary handling of missing data (for responders, non-responder imputation when that is primary). The number analysed is the number in that analysis for that Outcome and arm. A responder percentage gives events = percentage x number analysed, rounded half up; when the source gives no number analysed for an arm, the number randomised to it (from the total and the allocation ratio, if that is all it gives). Responder rates given only as a model's estimates (adjusted, imputed or posterior proportions) are used as given. Adverse events (application-site reactions, pigmentation changes, skin thinning, withdrawals due to adverse events) are counted in the safety population over the same period.
>
> Outcomes, each with one instrument, chosen in this order: IGA success is IGA (or vIGA-AD) clear or almost clear (0 or 1), with at least a 2-point improvement when the trial defines success that way; an IGA given only as a mean score is reported without numbers. Clinician-reported signs (binary): responders on a signs instrument other than IGA: EASI, then SCORAD, SASSAD, other; of several thresholds, EASI-75 (otherwise the trial's primary one). Patient-reported symptoms (binary): responders on POEM, then peak itch NRS (at least a 4-point improvement; a 3-point improvement when no 4-point rate is given), then PO-SCORAD, then other itch scales. Application-site reactions are participants with burning, stinging, pain, pruritus or irritation at the application site, however the trial records them (as adverse events or in a local tolerability assessment); pigmentation changes, with hypo- or hyperpigmentation; skin thinning, with skin atrophy or thinning, including striae and telangiectasia; withdrawals due to adverse events, participants who stopped the study treatment because of an adverse event. Clinician-reported signs (score): EASI, then SCORAD, SASSAD, body surface area, other. Patient-reported symptoms (score): POEM, then peak itch NRS, PO-SCORAD, other itch scales (LIS, ISS, VAS), self-administered EASI, other. Both scores are end-of-treatment (follow-up) scores; a change from baseline does not give them.
>
> Treatments: each arm maps to its drug and concentration; topical corticosteroids by potency class (mild, moderate, potent, very potent); vehicle is placebo. Rescue treatment that every arm may get is ignored. An arm outside the eligibility rule is left out.
>
> Spread: a spread a trial registry gives without saying what it is is the standard error for least-squares means and the standard deviation otherwise.

---

## Planned data synthesis

### Strategy for data synthesis

> Each outcome is analysed by random-effects network meta-analysis in the Seed's statistical framework: a frequentist, contrast-based multivariate meta-analysis estimated by restricted maximum likelihood, as in Stata's `network`/`mvmeta` commands used by the Seed, with a common heterogeneity variance across comparisons. It is reimplemented in Python and checked against the Seed's published results. Binary outcomes use odds ratios with a 0.5 continuity correction for studies with zero events in some but not all arms (studies with no events in any arm are excluded from that analysis). Continuous outcomes use standardised mean differences of end-of-treatment scores where instruments differ, re-expressed on the POEM or EASI scale. Within-participant trials use paired data with the Seed's correlation assumption. Results are reported as odds ratios or SMDs with 95% confidence intervals for every pair of treatments (league table), and treatments are ranked by SUCRA. Heterogeneity is reported as tau for each network, and as I² for each pairwise comparison.
>
> Before any new evidence is added, the Seed's published results are reproduced from its own dataset (Seed Reproduction). The tolerance is ±0.01 on the ratio scale for each pooled estimate and confidence interval bound, and ±2 percentage points for I². Differences that remain are traced to data entry, estimator differences or errors in the Seed, and are published with the review.
>
> Every time evidence changes, each affected outcome's network is re-fitted. Network connectivity is re-checked; studies that do not connect are included but not pooled. Consistency is assessed locally by node-splitting (separating indirect from direct evidence) and globally by the design-by-treatment interaction model. If an update introduces significant inconsistency (a node-split p < 0.05, or a significant global design-by-treatment test), the update is held and raised to a human reviewer. If an update moves any treatment-versus-placebo confidence interval across the null, reverses the direction of an effect, or changes the top-ranked treatment (a Conclusion Flip), it is published with a visible "pending human check" marker.
>
> Each update is published as a new dated, citable version with an Update Note. Its facts (the Included Study added, the outcomes it entered, and how each estimate and ranking moved) are generated by code from the difference between versions. A language model writes 2 to 3 sentences of prose limited to those facts.
>
> Sensitivity analysis: the Seed's class-level analysis (topical corticosteroids as mild/moderate and potent/very potent; calcineurin inhibitors as mild and potent; one node per other drug class). Where data are insufficient for a network, results are described narratively.

### Analysis of subgroups or subsets

> None planned for the automated updates. The class-level sensitivity analysis is described above.

---

## Additional information

### Check for similar records already in PROSPERO

PROSPERO may flag other topical eczema NMAs. Reason to give:

> This review deliberately re-uses the eligibility criteria, treatment definitions, outcomes and statistical model of the Cochrane NMA by Lax et al. 2024 (CD015064), starting from its published data, so that its results stay comparable with it. It is distinct in being a living network meta-analysis maintained by a fully automated pipeline (machine screening, extraction and risk of bias assessment, with humans only for pre-specified Escalations), run by an independent team, with the methodological aim of testing autonomous updating.

### Details of any existing review of the same topic by the same authors

> None. The Seed Meta-analysis is by a different team (see "Context").
