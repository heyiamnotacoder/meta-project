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

## Candidate 1: extraction-11

**What it changes.** Each pilot's definition gains an `extraction_rule`: the protocol's rules for the data each Outcome takes (time window, analysis set, instruments and their order, how arms map to Treatments, and the Maintainer's general answers from the Reference Extraction, #98). It is the PROSPERO draft's new data extraction field word for word (ADR-0032). extraction-11 sends it beside the Outcomes and takes each Outcome's time point and analysis from it instead of the trial's primary time point. Everything else is extraction-10's. No trial or drug is named.

**Targets.** The baseline's time-point disagreements and the rules the model could not see (children's DLQI, weekly worst itch, percentages without arm sizes, model-estimated responder rates).

| Pilot | Reference Outcomes | Arms | RoB 2 overall | Seed Outcomes | extraction-10 |
|---|---|---|---|---|---|
| Systemic | 147/157 = 93.6% | 471/487 | 148/155, kappa 0.74 | 31/95 | 128/157 |
| Topical | 29/34 = 85.3% | 68/79 | 26/30, kappa 0.71 | 2/22 | 28/34 |

Seed check: systemic lost one Seed Outcome the baseline agreed on (a rocatinlimab phase 2b trial's EASI change, now not extracted, with no note) and gained one (JADE DARE EASI-90); topical the same Outcomes as the baseline.

**Against the threshold:** neither pilot reaches 95%. Every time-point disagreement of the baseline is gone, as are the CDLQI, percentage and model-estimate ones. But candidate 1 also lost Outcomes the baseline agreed on, so the gains are net of these regressions:

- **Systemic, regression, 8 Outcomes:** STREAM-AD gives the same doses as a Treatment the network has, but subcutaneously where the network's name says intravenous; extraction-10 mapped them to it, extraction-11 made a new Treatment for one arm (`different_arms`).
- **Topical, regressions, 3 held for a person:** an IGA reported at day 14 but not at the visit closest to 12 weeks (the model read the rule as asking for that visit, which has no IGA); a registry EASI-75 whose title says "moderate subgroup" while its denominators are the whole trial's; an abstract that says only that no application-site irritation occurred. extraction-10 extracted all three.
- **Systemic, carried over, 2 held:** STREAM-AD's weekly average of daily itch, not called "peak" in the registry; a randomised-withdrawal trial that gives DLQI for its adults and CDLQI for its adolescents (the reference uses the adults').
- **Topical, carried over, 2:** an investigator-graded application-site tolerability scale (held); the reference's judgement that a column header's n is a typo (40/90 against the printed 89).

Most of what is left is data the model held for a person although its measure fits the Outcome, which counts as not extracted. Candidate 2 targets that and the route.

**Awaiting the Maintainer.** Some of the rules in `extraction_rule` generalise answers the Maintainer gave for one trial in #98 (calls 1, 2, 5 and 7) and two readings of the reference extractors (time from randomisation; model-estimated rates go to a person). They are asked whether these hold for every trial; if not, the rules change and the candidate that uses them is rerun before it is chosen.

## Candidate 2: extraction-12

**What it changes.** Two things, scored together:

- **Prompt Set extraction-12:** extraction-11 plus two sentences: hold data for a person only when its measure differs from the Outcome's (a fitting measure is extracted even when a label is unclear, as long as the source's own numbers or definitions, or the protocol's rules, settle it), and a source that says no participant in an arm had the outcome gives 0 events.
- **Clarified extraction rules** (ADR-0032), with the PROSPERO drafts kept equal: the time point is chosen among the visits at which the trial reports the Outcome; a Treatment is drug, dose and frequency whatever the route, loading dose included; application-site reactions count however the trial records them. Each says how the reference was built; extraction-11 would now read them too, so gains from them are the rule's, not extraction-12's. They go to the Maintainer with candidate 1's rules.

No trial or drug is named.

**Targets.** Candidate 1's holds of fitting data, and STREAM-AD's route.

| Pilot | Reference Outcomes | Arms | RoB 2 overall | Seed Outcomes | extraction-11 |
|---|---|---|---|---|---|
| Systemic | 155/157 = 98.7% | 479/487 | 147/156, kappa 0.69 | 32/95 | 147/157 |
| Topical | 30/34 = 88.2% | 71/79 | 30/32, kappa 0.84 | 2/22 | 29/34 |

Seed check: systemic regained the rocatinlimab phase 2b EASI change candidate 1 lost, and lost none; topical the same Outcomes as before.

**Against the threshold:** systemic passes; topical does not (95% of 34 is 33, so one miss at most).

- **Systemic, 2 left:** JADE REGIMEN's DLQI, now extracted but pooling its adults' DLQI with its adolescents' CDLQI where the reference takes the adults' alone (`different_numbers`); STREAM-AD's weekly average of daily itch, still held because the source never calls it "peak" or "worst" itch.
- **Topical, regression, 1:** a facial ruxolitinib trial's EASI-75: extraction-12 took overall EASI-75, the reference (and extraction-11) the trial's primary head-and-neck EASI-75, whose denominators match the arms.
- **Topical, carried over, 3:** the day-14 IGA held because the visit closest to 12 weeks has no IGA 0/1; an abstract that says only that no application-site irritation occurred, held because it names irritation alone and no period; the reference's judgement that a column header's n is a typo (40/90 against the printed 89).
- **Gained, systemic, 8:** STREAM-AD's subcutaneous arms now map to the network's Treatment of the same doses (the route clarification in the rule, not the prompt).
- **Gained, topical, 2:** the application-site tolerability scale and the "moderate subgroup" EASI-75 are now extracted.

The model still holds data the rules settle (the IGA visit, irritation as an application-site reaction). Candidate 3 targets that for the topical pilot, with systemic as the regression check.

Spend: about $21 for this candidate; December's Benchmark spend is about $130 of its $200 cap, room for about three more candidates and the held-out runs.

## Candidate 3: extraction-13

**What it changes.** extraction-12 plus three sentences in the Prompt Set (the extraction rules are unchanged): the visit the protocol's rules choose is not a different timepoint, since a visit reports an Outcome only when it gives numbers the Outcome can use; one listed event meets an Outcome defined by a list of events; none over a longer period that contains the Outcome's period is none over it too. No trial or drug is named.

**Targets.** extraction-12's topical holds of data the rules settle: an IGA whose rule-chosen visit is not the nearest one, and an abstract that names only application-site irritation (one of the listed events) and says none occurred over the whole trial. The visit sentence restates, for the model, how the rules choose a visit (candidate 2's clarification); the list sentence covers a source that names one listed event, and says nothing about adding up several.

| Pilot | Reference Outcomes | Arms | RoB 2 overall | Seed Outcomes | extraction-12 |
|---|---|---|---|---|---|
| Systemic | 155/157 = 98.7% | 479/487 | 148/155, kappa 0.74 | 32/95 | 155/157 |
| Topical | 31/34 = 91.2% | 74/79 | 28/33, kappa 0.66 | 2/22 | 30/34 |

Seed check: the same number of Seed Outcomes agree as under extraction-12 on both pilots; one topical Seed Outcome moved from held to `different_numbers` (Saeki 2019 IGA success). Topical RoB 2 agreement fell (30/32, kappa 0.84, to 28/33, kappa 0.66); systemic rose (147/156, 0.69, to 148/155, 0.74).

Run note: Europe PMC answered 503 for two topical studies during the first pass; they were run again once it was back, and the report is the full run.

**Against the threshold:** systemic passes again; topical does not (it needs 33 of 34).

- **Gained, topical, 2:** the day-14 IGA is now extracted (the rules choose among visits that give IGA success); the "no application-site irritation" trial now gives 0 events per arm.
- **Systemic, 2 left, the same Outcomes as extraction-12's:** JADE REGIMEN's DLQI is now held (adults' DLQI and adolescents' CDLQI reported apart; extraction-12 pooled them, the reference takes the adults'), and STREAM-AD's itch scale is still held (never called peak or worst itch).
- **Topical, regression, 1:** the tofacitinib trial's application-site reactions: the comparator's two adverse events are described only as "mainly pyrexia", which the reference reads as no application-site reaction and extraction-13 reports without numbers.
- **Topical, carried over, 2:** the facial ruxolitinib trial's overall EASI-75 against the reference's primary head-and-neck EASI-75; the tofacitinib trial's column-header n (89) that the reference takes as a typo for 90 from the printed percentage.

All three topical misses are the reference's judgement on one trial's reporting, and ADR-0032 keeps one-trial answers out of the rules: a sentence for any of them would fit the prompt to that trial. Two of them vary from run to run (extraction-11 agreed on the facial trial's EASI-75, extraction-11 and extraction-12 on the tofacitinib trial's site reactions); only the column-header typo has been missed by every candidate. So 33/34 is within reach of a run's chance reading, but no general fix left targets these misses.

Spend: about $21 for this candidate; December's Benchmark spend is about $151 of its $200 cap.
