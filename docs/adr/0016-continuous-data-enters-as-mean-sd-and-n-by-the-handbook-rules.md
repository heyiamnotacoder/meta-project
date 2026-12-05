# Continuous data enters the evidence store as mean, SD and n per arm, by the Handbook's rules

The daily update extracts continuous Outcomes (ADR-0014) as well as binary ones. The model copies, per arm, the mean, the number analysed and whichever measure of spread the source gives: the SD, the standard error of the arm's mean, or the 95% confidence interval of the arm's mean. It never computes one from another. Code then works out the SD by the Cochrane Handbook's formulas (section 6.5.2.2): SD = SE × √n, or SD = √n × (upper − lower) / 3.92 (a CI that doesn't hold the mean is unusable), with 3.92 replaced by twice the t distribution's 97.5% point when the arm has fewer than 60 participants. An arm whose SD was derived is named in the study's provenance and the Update Note. A median, a range or an interquartile range is not converted: the Outcome is "reported, data not extractable".

The design rules of ADR-0006 take continuous arms too:

- **Multi-arm:** arms on one Treatment are combined into one group by the Handbook formula for means and SDs (section 6.5.2.10), applied in turn, which gives exactly the summary of all their participants' scores. The shared control is still never split.
- **Crossover:** first-period means, as for counts.
- **Cluster and split-body:** only n is divided by the design effect (Handbook section 23.1.4); the mean and SD stay as reported. An arm left with fewer than two participants makes the Outcome unusable, because an SD needs two.

The answer schema gives each Outcome's arms the shape of its kind (`anyOf` a binary and a continuous form when the definition has both), so the model cannot answer counts for a continuous Outcome. Data that may be defined differently from its Outcome (a follow-up score for a change-from-baseline Outcome, another scale for an MD Outcome, or a scale that runs the other way) is an Outcome definition mismatch, as for binary data (ADR-0009). It is kept as means, with the note on any derived SD or design rule, and the Maintainer can map it only to an Outcome of the same kind. The note goes into the study's provenance when the Maintainer places the data.

Every design rule adjustment and SD derivation is now also a fact of the Update Note that adds the study, for binary Outcomes as well.

## Considered options

- **Let the model give the SD, converting an SE or CI itself.** One field fewer, but arithmetic by the model would enter the pooled estimate without a trace, and the choice between 1.96 and the t quantile would be the model's.
- **Negate the means of a scale that runs the other way** (the Handbook's approach for an SMD). It is a judgement about the scale that a person should confirm, so it goes to the Maintainer instead, as any other definition mismatch.
