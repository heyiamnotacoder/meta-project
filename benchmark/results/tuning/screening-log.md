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

The full systemic back-test with the live set (#95's set, real models) is running; its report is added when it finishes. The topical back-test's real run is `../back-test--topical-ad--screening-2-triage-claude-haiku-5-5-eligibility-claude-opus-5-5-extraction-extraction-9-claude-opus-5-5.json` (PR 109, 2026-12-07, summary rule): 10/11 Seed studies kept, the miss a search miss.

## Candidate 1: screening-3 (chosen)

**What it changes.** The eligibility call's system text only; triage, models and effort levels are screening-2's. It tells the model what counts as a report of a trial (any analysis of one identified trial's data, including a measurement analysis, a period or arm inside its protocol, a joint first report of several trials), that pooled analyses of separately reported trials are excluded, and the Maintainer's strict readings (#93), phrased for any rule that uses the term: a minimum treatment duration is the planned treatment period, a trial limited to one body site's eczema is that form of eczema, every histamine receptor antagonist is an antihistamine, cosmetic products are not recognised anti-inflammatory treatments, a population restriction excludes only a trial limited to the excluded group, and outcomes are not a criterion. No trial or drug is named.

**Targets.** The two baseline causes above: the lost measurement analysis, and included pooled analyses.

| Pilot | Batches | Sensitivity (triage) | Specificity | Uncertain | screening-2, same Batches |
|---|---|---|---|---|---|
| Systemic | 1, 3 | 9/9 (9/9) | 371/372 | 0/400 | 8/9 (9/9), 368/372, 0/400 |
| Topical | 1, 2 | 4/4 (4/4) | 394/395 | 0/400 | 4/4 (4/4), 394/395, 0/400 |
| **Systemic** | **all 15 tuning Batches** | **66/67 = 98.5% (67/67 = 100%)** | **2,822/2,836 = 99.5%** | **13/2,996 = 0.4%** | not run |
| **Topical** | **all 17 tuning Batches** | **33/33 = 100% (33/33 = 100%)** | **3,326/3,336 = 99.7%** | **11/3,396 = 0.3%** | not run |

Seed-study check: systemic 16/16, topical 11/11, the same as screening-2; no study lost.

**Against the thresholds, on every tuning Batch together:** sensitivity at least 95% overall (98.5%, 100%) and 98% at triage (100%, 100%), uncertain at most 5% (0.4%, 0.3%), specificity at least 90% (99.5%, 99.7%). Both pilots meet all four, so tuning stops here (#96: "Stop when a candidate meets the thresholds"). screening-3 is the candidate #97 locks and scores on the Held-out Batches.

What it still gets wrong on the tuning Batches:
- **One systemic study lost:** a trial comparing an eligible biologic with a non-drug procedure. The model read the procedure arm as an ineligible comparator; the protocol accepts any comparator.
- **Pooled analyses still included** (five systemic records, one topical), each reading as an analysis of trials first published together plus one more reported on its own.
- **Held for a human (uncertain):** mostly records with no abstract (untitled items, letters, a commentary), and registry entries that don't show treatment length, part, or drug class; the reference excludes them, three of them under the Maintainer's strict 8-week reading.

These are left as they are: the thresholds are met, and chasing each one would tune to single records. #97's held-out score will show whether they generalise.

## Cost

Tuning Runs and Seed-study checks on the Claude subscription, 2026-12-10, logged in `llm-spend/benchmark/2026-12.jsonl` at API-equivalent prices: about $22 for tuning (7,207 calls), and about $4 for the first baseline runs and the systemic back-test so far. Replies were shared between Prompt Sets through one reply file per pilot, so screening-3 reused screening-2's triage answers wherever the request was the same.
