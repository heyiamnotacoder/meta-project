# Design rules apply when data enters the evidence store, and multi-arm trials keep a whole shared control

The Cochrane Handbook rules for multi-arm, crossover and cluster trials are one pure function, `meta_project.extraction.apply_design_rules`. It runs when a study's data enters the evidence store, both for a daily-update extraction and for the Seed at launch, so study files hold arm counts that are ready to analyse. What the study itself reported stays traceable through its stored source text (daily updates) or the data point's provenance note (Seed). An Outcome that a design makes unusable is kept in the study file as reported-without-data with the reason, listed on the site, never pooled and never escalated.

The rules below are written for binary counts; ADR-0016 extends them to a continuous Outcome's means, SDs and participants.

The rules, per Outcome:

- **Multi-arm:** arms not in the network are dropped, and arms on the same Treatment are combined. Arms on different Treatments stay together as one multi-arm study. The shared control is **not split**: both engines model the correlation between a multi-arm study's comparisons (`netmeta` and `gemtc` do too), and both Seeds analysed multi-arm trials that way. Splitting is the pairwise meta-analysis workaround, and in an NMA it would throw away part of the control's information and break Seed Reproduction. No patient is counted twice either way.
- **Crossover:** the paired (within-patient) estimate when the trial reports one the Outcome can use, else first-period data, analysed as a parallel trial. Data pooled over periods counts every patient in every arm and is never used.
- **Cluster:** the cluster-adjusted estimate when the trial reports one the Outcome can use, else events and participants are divided by the design effect 1 + (m − 1) × ICC and rounded half up, with the trial's own ICC or else the default (0.05, overridable per call).
- **Split-body (within-participant):** each participant is a cluster of two sides, so events and sides are divided by 1 + ICC and rounded half up. The caller passes the ICC; the topical Seed assumed 0.5.

The Handbook prefers a paired estimate for a crossover trial and a cluster-adjusted estimate for a cluster trial. Both are effect estimates with a standard error, so they enter the study file as contrast-level data (ADR-0017); ADR-0022 says how the extraction asks for them and when the rules take one.

## Considered Options

- **Store what the study reported and apply the rules when each network is built**: study files would match the source tables exactly, and a change of ICC would re-apply everywhere. But the rules would then run on every fit rather than once, every reader of a study file would need to know them to see what is analysed, and ADR-0003 already gives them to `extraction`.
- **Split the shared control of a multi-arm trial**: the pairwise approach. Rejected for the reasons above.
