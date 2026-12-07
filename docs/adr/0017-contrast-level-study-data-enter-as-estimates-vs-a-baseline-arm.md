# Contrast-level study data enter as estimates vs a baseline arm, as gemtc's data.re

Some evidence comes only as effect estimates with standard errors, not arm counts or means: a crossover trial's paired (within-patient) estimate, a cluster trial's cluster-adjusted estimate (both preferred by ADR-0006's design rules when reported), and Seed rows that give only a between-arm difference. Until #33 these were listed as `unusable-design` or loaded approximately.

An Outcome of a study file can now hold **contrast-level data** instead of arms: a baseline arm, and each other arm's estimate vs it on the Outcome's analysis scale (log odds ratio, MD or SMD) with its standard error. A study with two or more contrasts also gives the baseline arm's own standard error, whose square is the covariance of any two of its contrasts. Participants per arm are optional and only shown on the site.

```yaml
outcomes:
  itch:
    baseline: {treatment: placebo, se: 0.1, total: 40}
    contrasts:
      - {treatment: alfa, estimate: -1.1, se: 0.3, total: 41}
      - {treatment: beta, estimate: -0.7, se: 0.32, total: 39}
```

This is exactly `gemtc`'s `data.re` format (the Drucker Seed's continuous Outcomes use it), and it is the same data as independent arms with effects 0 and e_k and variances se_b² and se_k² − se_b². That equivalence (`stats/_contrast_level.independent_arms`) is how both frequentist styles take a contrast-level study without a second code path for the model: `netmeta` gets every pair of arms as TE/seTE (e_j − e_k, se_j² + se_k² − 2 se_b²), and the Stata-REML style re-bases the arms to the first in network order and builds y and S as `network setup` does for arm data. Both match R (`netmeta` 3.7-0 with TE/seTE rows; `metafor` REML) on the migraine (OR) and Stowe (MD, SMD) networks with made-up contrast-level studies added, to 1e-6.

In `stats`, a `BinaryNetwork` or `ContinuousNetwork` holds arm-level studies and `ContrastStudy`s side by side. Every rule that needs only which Treatments a study compares (connection to the reference, distinct Treatments, contributions for the certainty rules) reads `study.treatments`, so it applies to both. Binary-only rules (no events) never apply to a contrast-level study: it reports its odds ratios. A reported SMD is used as it is by both styles, whichever SMD each computes from arm data (ADR-0014).

## Considered options

- **A full covariance matrix per study** (Stata's `network import`). More general, but trials almost never report one, and every multi-arm estimate set sharing one control has the one-number structure above. One number is what gemtc takes and what a reader can check.
- **Every pair of arms with its own SE** (`netmeta`'s TE/seTE). Redundant for multi-arm studies (k(k−1)/2 numbers that must be mutually consistent) and not what papers report.
- **Back-calculating pseudo arm counts** from an estimate. Invents data, and the result depends on the guessed control risk.

## Consequences

- `evidence.OutcomeData` is `ArmData | ContrastData`; code that needs arms (Dummy Study expectations) treats contrast-level data as having none (extraction agreement compares contrast-level data directly since #99, ADR-0008), and code that needs only the Treatments uses `evidence.treatments_of`.
- The Bayesian engine fits contrast-level studies as gemtc's `data.re` (#33, part 3): a multivariate normal likelihood on a study's reported effects, the covariance between its contrasts being its baseline arm's variance, with its own random effects; gemtc's `guess.scale` takes every pair of a study's arms, the baseline at 0. A node-split re-bases a contrast-level study through its independent arms. Here we differ from gemtc 1.1-2 on purpose: its re-basing (`nodesplit.rewrite.data.re`) treats standard errors as variances, so when a multi-arm contrast-level study holds both split Treatments and neither is its baseline, gemtc gives that study's direct comparison the wrong standard error (0.24 instead of 0.34 in the fixture's example). The reference outputs come from gemtc with that one step done on variances. Checked against R gemtc on the smoking (OR) and Parkinson's (MD) networks with made-up contrast-level studies added, and on Parkinson's given only as relative effects. Part 3 merges before the extraction can write contrast-level data (part 2), so a daily run never gives a Bayesian Living Meta-analysis a study it can't fit.
- The extraction asks for a crossover trial's paired estimate and a cluster trial's cluster-adjusted estimate, and the design rules prefer it to first-period data or the design effect (#33, part 2; ADR-0022).
- The Cochrane topical Seed's 14 rows that give only a between-arm difference (docs/seed-dataset-audit.md) are still loaded as the Seed loader does today; loading them as contrast-level data changes the Seed Reproduction, so it is done with the topical Seed's sign-off work (#9), not here.
- The network diagram's participant counts include a contrast-level study's participants only where the study file gives them.
