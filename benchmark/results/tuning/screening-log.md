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
