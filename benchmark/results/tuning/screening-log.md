# Screening prompt tuning log (#96)

Each screening Prompt Set tried while tuning (PRD #89, #96), what it targeted, and its scores on the tuning Batches. Reports are the JSON files beside this log. Held-out Batches (systemic 2, 5, 9, 19; topical 7, 8, 9, 12) are never run here: they belong to #97.

Thresholds agreed on #89 (Dhruvik chose the defaults, 2026-12-10), on all tuning Batches together: sensitivity at least 95% overall and 98% at triage, uncertain at most 5% of records, specificity at least 90%. Sensitivity is per included study; specificity per record of no included study; "uncertain" counts as kept.

Regression check: the Seed-study check (ADR-0029, `seed-studies--<pilot>--<set>.json`). A candidate must keep every back-test Seed study the live set keeps under the same rule, unless this log names the protocol criterion, read strictly, that excludes it.

## Eligibility rule

Until 2026-12-10 the models read a short summary of each pilot's criteria. From then on they read the protocol's eligibility criteria (ADR-0029), as the reference reviewers did. Each report records its rule (`eligibilityRule`); the tables below mark it **summary** or **protocol**.

## Baseline: screening-2 (the live set)

| Pilot | Rule | Batches | Sensitivity (triage) | Specificity | Uncertain |
|---|---|---|---|---|---|
| Systemic | summary | 1 | 4/5 (5/5) | 192/194 | 0/200 |
| Topical | summary | 1 | 2/2 (2/2) | 197/198 | 1/200 |
| Systemic | protocol | 1, 3 | 8/9 (9/9) | 368/372 | 0/400 |
| Topical | protocol | 1, 2 | 4/4 (4/4) | 394/395 | 0/400 |

Seed-study check (protocol rule): systemic 16/16 and topical 11/11 Seed studies kept.

Against the thresholds (on these few Batches only, so a single study moves sensitivity by 10 points): systemic sensitivity 8/9 (89%) is below 95%; topical 4/4 meets it. Triage sensitivity, specificity and uncertain records meet theirs in both pilots.

Disagreements on these Batches, by cause:
- **A secondary analysis of one named trial's data was excluded** because the record itself compares no treatments (two measurement analyses of one phase 2b trial). The reference counts any analysis of an eligible trial's data as a report of it. This lost a study.
- **Pooled analyses of several trials each reported on its own were included** (four systemic records, one topical). The reference excludes them: the trials' own reports carry their data.
- **Under the summary rule only:** a follow-up report of a topical trial comparing proactive with reactive use of the same corticosteroid was held as uncertain; the protocol excludes the same treatment applied in different ways, and the summary rule did not say so.
- The Maintainer's strict readings of the criteria (#93) are not written anywhere the model sees them.

The systemic back-test with the live set (#95's set, real models, summary rule, run 2026-12-10 to 11) is `../back-test--systemic-ad--screening-2-triage-claude-haiku-5-5-eligibility-claude-opus-5-5-extraction-extraction-9-claude-opus-5-5.json`: the daily search over the Seed's window found 2,036 records and screening kept all 16 Seed studies (triage 16/16); specificity against the Seed 1,944/2,010 = 96.7%, with 18 records held for a human. Most of the 66 records it kept that the Seed did not include are secondary, post hoc or pooled analyses of trials the Seed counts through their main report (the back-test scores those as Seed exclusions); a handful are short or early-phase trials the Seed left out. This run used the summary rule and screening-2, so it is the live set's baseline, not a score of screening-4. Its extraction scores (outcomes 29/93, arms 97/267, mostly dose arms and outcomes the Seed did not use) belong to extraction tuning (#100); its risk of bias is not scored, since the Seed used RoB 1. The topical back-test's real run is `../back-test--topical-ad--screening-2-triage-claude-haiku-5-5-eligibility-claude-opus-5-5-extraction-extraction-9-claude-opus-5-5.json` (PR 109, 2026-12-07, summary rule): 10/11 Seed studies kept, the miss a search miss.

## Candidate 1: screening-3

**What it changes.** The eligibility call's system text only; triage, models and effort levels are screening-2's. It tells the model what counts as a report of a trial (any analysis of one identified trial's data, including a measurement analysis, a period or arm inside its protocol, a joint first report of several trials), that pooled analyses of separately reported trials are excluded, and the Maintainer's strict readings (#93), phrased for any rule that uses the term: a minimum treatment duration is the planned treatment period, a trial limited to one body site's eczema is that form of eczema, every histamine receptor antagonist is an antihistamine, cosmetic products are not recognised anti-inflammatory treatments, a population restriction excludes only a trial limited to the excluded group, and outcomes are not a criterion. No trial or drug is named.

**Targets.** The two baseline causes above: the lost measurement analysis, and included pooled analyses.

**Batches.** screening-3 was scored on the baseline's Batches (systemic 1, 3; topical 1, 2), then on every tuning Batch at once rather than one more Batch at a time: on so few studies one study moves sensitivity by 10 points, and each extra step costs a share of the plan's usage window. Every later candidate is scored on all tuning Batches.

| Pilot | Batches | Sensitivity (triage) | Specificity | Uncertain | screening-2, same Batches |
|---|---|---|---|---|---|
| Systemic | 1, 3 | 9/9 (9/9) | 371/372 | 0/400 | 8/9 (9/9), 368/372, 0/400 |
| Topical | 1, 2 | 4/4 (4/4) | 394/395 | 0/400 | 4/4 (4/4), 394/395, 0/400 |
| Systemic | all 15 tuning Batches | 66/67 = 98.5% (67/67 = 100%) | 2,822/2,836 = 99.5% | 13/2,996 = 0.4% | see candidate 2 |
| Topical | all 17 tuning Batches | 33/33 = 100% (33/33 = 100%) | 3,326/3,336 = 99.7% | 11/3,396 = 0.3% | see candidate 2 |

screening-2's scores on all tuning Batches were run with candidate 2, and are in its table below.

Seed-study check: systemic 16/16, topical 11/11, the same as screening-2; no study lost.

**Against the thresholds, on every tuning Batch together:** sensitivity at least 95% overall (98.5%, 100%) and 98% at triage (100%, 100%), uncertain at most 5% (0.4%, 0.3%), specificity at least 90% (99.5%, 99.7%). Both pilots meet all four.

What it still gets wrong on the tuning Batches:
- **One systemic study lost:** a trial comparing an eligible biologic with a non-drug procedure. The model read the procedure arm as an ineligible comparator; the protocol accepts any comparator.
- **Pooled analyses still included** (five systemic records, one topical). Two systemic ones add a trial reported on its own to trials first published together; two more (one systemic, one topical) give results trial by trial, which the prompt did not say still makes them pooled; one is a reanalysis notice with no abstract, kept as a correction that reports new results.
- **Held for a human (uncertain), 9 systemic and 9 topical records the reference excludes:** half have no abstract (untitled items, letters, a commentary); the rest are trial records that don't give the treatment length, part or drug class, a long-term extension that re-randomised some participants, two laboratory studies, a probiotic-type gel, and a measurement analysis whose abstract doesn't name the trial's treatment.

**Strict 8-week reading at abstract level.** The reference excludes three registry entries whose records don't show 8 weeks of treatment. screening-3 holds them as uncertain instead: a record that doesn't give the treatment period can't show it is shorter, and the human check that follows an uncertain decision reads the full record. This keeps the strict reading (nothing short is included) without excluding trials on what an abstract leaves out.

**Review findings carried to candidate 2.** Reviewing this prompt found two readings wider than the Maintainer's: "one body site's eczema" would exclude a trial of facial atopic dermatitis, where the Maintainer excluded hand and foot eczema only; and the population line could override the topical protocol's "unless reported separately". screening-4 narrows both, and targets the lost comparator study and the pooled analyses with per-trial results.

## Candidate 2: screening-4 (chosen)

**What it changes.** screening-3's eligibility text with four lines changed; triage, models and effort levels are still screening-2's. The hand-eczema reading says the hands (or hands and feet) only, as the Maintainer read it, not any one body site; the population line becomes a severity line, so it can't override a rule's "unless reported separately"; where the comparator may be any comparator, a trial is not excluded for what its eligible treatment is compared with (a procedure, another drug, no treatment); and a pooled analysis stays pooled when it gives results trial by trial or adds a separately reported trial to trials first published together. No trial or drug is named.

**Targets.** The two readings review found too wide (no tuning record turned on them), the lost study whose comparator was a procedure, and the included pooled analyses.

All three sets on every tuning Batch (systemic 15 Batches, 67 included studies, 2,996 records; topical 17 Batches, 33 studies, 3,396 records):

| Pilot | Set | Sensitivity (triage) | Specificity | Uncertain | Seed-study check |
|---|---|---|---|---|---|
| Systemic | screening-2 (live) | 65/67 = 97.0% (100%) | 2,789/2,836 = 98.3% | 28/2,996 = 0.9% | 16/16 |
| Systemic | screening-3 | 66/67 = 98.5% (100%) | 2,822/2,836 = 99.5% | 13/2,996 = 0.4% | 16/16 |
| Systemic | **screening-4** | **67/67 = 100% (100%)** | **2,826/2,836 = 99.6%** | **15/2,996 = 0.5%** | **16/16** |
| Topical | screening-2 (live) | 33/33 = 100% (100%) | 3,324/3,336 = 99.6% | 14/3,396 = 0.4% | 11/11 |
| Topical | screening-3 | 33/33 = 100% (100%) | 3,326/3,336 = 99.7% | 11/3,396 = 0.3% | 11/11 |
| Topical | **screening-4** | **33/33 = 100% (100%)** | **3,329/3,336 = 99.8%** | **10/3,396 = 0.3%** | **11/11** |

On all tuning Batches the live set also meets the thresholds, narrowly on systemic sensitivity: it loses two studies (the measurement analyses of one trial, and the trial compared with a procedure) and includes 26 systemic records the reference excludes, all of them pooled analyses. screening-3 removed most of those; screening-4 removes the rest.

**Against the thresholds, on every tuning Batch together:** sensitivity at least 95% overall (100%, 100%) and 98% at triage (100%, 100%), uncertain at most 5% (0.5%, 0.3%), specificity at least 90% (99.6%, 99.8%). It keeps every Seed study the live set keeps in the Seed-study check, which stands in for the back-tests here (ADR-0029). screening-4 is the set #97 locks and scores on the Held-out Batches, and tuning stops here (#96: "Stop when a candidate meets the thresholds ... without losing a back-test study the live set kept"), and the systemic back-test with the live set confirms it: the live set kept all 16 of its Seed studies, and the Seed-study check covers each of those 16 (none left unchecked), all kept by screening-4.

The Seed-study checks ran before the set's file was committed; their reports carry the same Prompt Set fingerprint as the Tuning Runs, so they scored the committed text.

What it still gets wrong: nothing is lost or wrongly included. Its disagreements are all records held for a human that the reference excludes (10 systemic, 7 topical): records with no abstract (untitled items, letters, a commentary, a reanalysis notice), trial records that don't give the treatment length, part or drug class (three of them under the Maintainer's strict 8-week reading, held as uncertain for the reason given under candidate 1), a long-term extension that re-randomised some participants, a laboratory letter, a probiotic-type gel, and a measurement analysis whose abstract doesn't name the trial's treatment. Each is a record a human settles in seconds from the full text.

**Overfitting.** screening-4's comparator and pooled-analysis lines answer disagreements seen on the tuning Batches, so its tuning scores flatter it more than screening-3's. They are worded as general readings of the protocol, and #97's Held-out Batches (never run here) measure whether they generalise.

## Held-out run: screening-4, frozen (#97)

#97 locked screening-4 (its fingerprint `sha256:65e2bbdb16f7e0ab63c99831972250a2c21f0038228aebc9b048b0553fdd6285`, the one every tuning report above carries, is in `lock.json`) and made it the live set, then ran it once on each pilot's Held-out Batches, which no Tuning Run had seen. These are the screening figures for the paper and PROSPERO, apart from the tuning scores above. A miss would be reported as it is: the Held-out Batches are not tuned on, and another attempt would need new held-out records.

| Pilot | Held-out Batches | Records | Sensitivity (triage) | Specificity | Uncertain | Report |
|---|---|---|---|---|---|---|
| Topical | 7, 8, 9, 12 | 800 | 8/8 = 100% (8/8) | 788/790 = 99.7% | 1/800 = 0.1% | `screening--topical-ad--screening-4--held-out.json` |
| Systemic | 2, 5, 9, 19 | 799 | 19/19 = 100% (19/19) | 758/763 = 99.3% | 3/799 = 0.4% | `screening--systemic-ad--screening-4--held-out.json` |

**Topical, against the thresholds:** sensitivity at least 95% overall (100%) and 98% at triage (100%), uncertain at most 5% (0.1%), specificity at least 90% (99.7%). It meets all four. Its two disagreements with the reference, both records it included that the reference excludes:
- **A retracted trial kept.** The reference excludes a tacrolimus versus hydrocortisone trial in children because a later notice retracts it; the trial's own abstract doesn't say so, and the model can't see the notice. In the daily run a retraction raises an Escalation once it is known (ADR-0009).
- **An economic model kept.** A cost comparison built on two trials' data, which the model read as a secondary analysis of those trials; the reference reads it as a model that only takes trial results as inputs.

Its one record held as uncertain agrees with the reference: a five-year questionnaire follow-up, with no abstract, of a randomised trial of tacrolimus or corticosteroids in children, which the reference includes (itself unsure) and the model held because the title doesn't say whether it reports by randomised group. An uncertain record counts as kept (ADR-0027), so it is one of the 8 studies found.

**Systemic, against the thresholds:** sensitivity at least 95% overall (100%) and 98% at triage (100%), uncertain at most 5% (0.4%), specificity at least 90% (99.3%). It meets all four. It ran only after the Maintainer confirmed, on 2026-12-11, that systemic screening includes trials of any age, as the protocol says (#96, ADR-0029): three of the studies its Held-out Batches include are child-only trials, and the Held-out Batches are run once, so they had to run under the final rule. Its five disagreements with the reference:
- **Two secondary analyses of a four-week trial kept.** Two biomarker papers from a dupilumab trial that treated for four weeks, which the Maintainer's strict reading excludes (8 weeks at least, #93). Neither abstract gives the treatment period, so the model judged them by the trial's other features.
- **Three records held as uncertain:** two with a title but no abstract (an evaluation of dupilumab, and the metabolic effects of upadacitinib in psoriasis and atopic dermatitis), whose design can't be told from the title, and one untitled item with no abstract.

Both pilots meet every threshold on their held-out records, so screening-4 stays frozen and live. The PROSPERO drafts name it with its fingerprint (`docs/prospero/common-fields.md`) and give each pilot's held-out figure (`docs/prospero/systemic-ad.md`, `docs/prospero/topical-ad.md`).

## Cost

Tuning Runs and Seed-study checks on the Claude subscription, 2026-12-10 and 11, logged in `llm-spend/benchmark/2026-12.jsonl` at API-equivalent prices: about $22 for screening-3 and the baselines' Batches (7,207 calls), about $29 more for screening-4 and screening-2 on all tuning Batches (1,258 calls, nearly all eligibility calls, since triage replies were reused), and about $11 for the first baseline runs and the systemic back-test (2,781 calls, run from a checkout of the old rule's evidence and merged into the same log). Replies were shared between Prompt Sets through one reply file per pilot, so each candidate reused earlier triage answers wherever the request was the same.

The held-out runs (#97) cost about $1.75 topical (860 calls) and $2.58 systemic (895 calls) at API-equivalent prices, in the same spend log.
