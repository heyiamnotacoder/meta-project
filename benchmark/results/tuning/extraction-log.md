# Extraction prompt tuning log (#100)

Each extraction Prompt Set tried while tuning (PRD #89, #100), what it targeted, and its scores on the tuning studies. Reports are the JSON files beside this log (`extraction--<pilot>--<set>--tuning.json`). The held-out studies (systemic 9, topical 4) are never run here: each pilot's held-out report is written once, with the locked chosen set.

**Threshold** agreed on #89 (Dhruvik chose the defaults, 2026-12-10): at least 95% of the reference extraction's Outcomes agree, in each pilot. An Outcome agrees when the pipeline gives data of the same kind on the same Treatments with the same numbers (counts exactly; means, SDs, estimates and SEs within rounding, ADR-0008). Outcomes the pipeline held for the Maintainer as a possible mismatch count as not extracted. Data for an Outcome the reference has no data for is listed but not counted. Tuning stops at the threshold, or after five candidates without progress.

**Regression check:** the Seeds' own studies (ADR-0025), extracted from each study's own PubMed record, usually only the abstract, while the Seed authors read the full papers, so their agreement is low by construction. A candidate should not lose Seed Outcomes the baseline agrees on, unless the log says why.

**Model and source text:** every set here is Claude Opus at high effort, reading what the daily run reads (`retrieval.best_open_source`: posted registry results, open-access full text including PDFs through Docling, then the abstract).

## Baseline: extraction-10 (the live set)

extraction-10 is extraction-9 plus each trial's age group (#121). It became live while this ticket started, so it is the baseline rather than extraction-9; its extraction rules are extraction-9's, word for word.

| Pilot | Reference Outcomes | Arms (or contrasts) | RoB 2 overall | Seed Outcomes (regression) |
|---|---|---|---|---|
| Systemic | 128/157 = 81.5% (45 studies) | 402/487 | 137/144, kappa 0.74 | 31/95 (13 studies; 2 joint reports not extracted) |
| Topical | 28/34 = 82.4% (19 studies) | 68/79 | 29/33, kappa 0.71 | 2/22 (7 studies) |

Both pilots are well under 95%. The disagreements on the reference studies, by cause:

- **Time point** (systemic 18 Outcomes, topical 2). The model takes the trial's own primary time point; the protocol takes the 8-to-16-week window (systemic: the primary endpoint if inside it, else the latest visit inside it; topical: the visit closest to 12 weeks within 1 to 16). Four rocatinlimab phase 3 trials have a week-24 primary endpoint, so the model gave week 24 where the reference gives week 16 (12 Outcomes). In a randomised-withdrawal trial the reference takes the randomised period, 16 weeks after randomisation; the model gave the open-label induction period's responder rates (4 Outcomes) and held the randomised period's DLQI and POEM for a person, unsure of their baseline (2). A 4-week topical trial: Day 28 against the in-window Day 42 closer to 12 weeks.
- **Rules the model can't see** (systemic 4). The children's DLQI (CDLQI) held as a different scale than DLQI (3 trials), and a weekly average of daily worst itch held as perhaps not the peak pruritus NRS (1). The protocol counts both.
- **Percentages with no number analysed** (systemic 3). The model refused to turn percentages into counts when the arm sizes are not printed with them; the reference uses the arms' randomised numbers (Maintainer's call 2, #98).
- **Model-estimated responder rates** (systemic 4): posterior proportions of a Bayesian analysis, which the model held for a person, and the reference used.
- **A judgement on one source** (topical 3). An investigator-graded application-site tolerability scale held as not an adverse event count (the reference counts it); IGA success with or without the 2-grade improvement (one trial); a column header's n against its own percentages (the reference took the percentages').
- **Misreadings** (topical 1): one application-site count.

All but one of the disagreements are about which numbers the protocol asks for, not numbers copied wrongly from the source.

The Seed studies fail mostly because their PubMed abstracts carry no arm-level numbers (not extracted: 53 of 64 systemic disagreements, 10 of 20 topical), and in the topical Seed also because the Seed analysed fewer arms than the trials report (7 of 20: doses outside its network).

For comparison, the systemic back-test with the live screening set (`screening-log.md`, run with extraction-9 on what blind screening kept) agreed on 29 of 93 Seed Outcomes, for the same reason.

**Runs.** The calls were made from 18:26 to 21:07 UTC on 2026-12-11; the reports were then written again from the kept replies (ADR-0025) on the committed code, so their `codeVersion` is a clean commit. Eleven systemic studies were first asked with extraction-9, before extraction-10 went live and a container restart stopped that run; extraction-10 is a different Prompt Set, so they were asked again under it. Those extraction-9 replies score nothing here.
