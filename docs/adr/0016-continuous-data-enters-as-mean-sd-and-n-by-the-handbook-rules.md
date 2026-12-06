# Continuous data enters the evidence store as mean, SD and n per arm, by the Handbook's rules

The daily update extracts continuous Outcomes (ADR-0014) as well as binary ones. The model copies, per arm, the mean, the number analysed and whichever measure of spread the source gives: the SD, the standard error of the arm's mean, or the 95% confidence interval of the arm's mean. It never computes one from another. Code then works out the SD by the Cochrane Handbook's formulas (section 6.5.2.2): SD = SE × √n, or SD = √n × (upper − lower) / 3.92 (a CI that doesn't hold the mean is unusable), with 3.92 replaced by twice the t distribution's 97.5% point when the arm has fewer than 60 participants. An arm whose SD was derived is named in the study's provenance and the Update Note. A median, a range or an interquartile range is not converted: the Outcome is "reported, data not extractable".

The design rules of ADR-0006 take continuous arms too:

- **Multi-arm:** arms on one Treatment are combined into one group by the Handbook formula for means and SDs (section 6.5.2.10), applied in turn, which gives exactly the summary of all their participants' scores. The shared control is still never split.
- **Crossover:** first-period means, as for counts.
- **Cluster and split-body:** only n is divided by the design effect (Handbook section 23.1.4); the mean and SD stay as reported. An arm left with fewer than two participants makes the Outcome unusable, because an SD needs two.

The answer schema gives each Outcome's arms the shape of its kind (`anyOf` a binary and a continuous form when the definition has both), so the model cannot answer counts for a continuous Outcome. A trial may give the other score type than the Outcome's definition: follow-up scores for a change-from-baseline Outcome, or the reverse. The model says which score its numbers are and whether the definition asks for the other one; code decides. For an MD Outcome the data is pooled, as the Cochrane Handbook allows (section 10.5.2), and the study's provenance and Update Note say so: the Maintainer chose this on 2026-12-05 over escalating every such trial. An SMD never mixes the two (same section), so there it is an Outcome definition mismatch.

Other data that may be defined differently from its Outcome (another scale for an MD Outcome, or a scale that runs the other way) is an Outcome definition mismatch, as for binary data (ADR-0009). It is kept as means, with the note on any derived SD or design rule, and the Maintainer can map it only to an Outcome of the same kind. The note goes into the study's provenance when the Maintainer places the data.

Every design rule adjustment and SD derivation is now also a fact of the Update Note that adds the study, for binary Outcomes as well.

## Considered options

- **Let the model give the SD, converting an SE or CI itself.** One field fewer, but arithmetic by the model would enter the pooled estimate without a trace, and the choice between 1.96 and the t quantile would be the model's.
- **Negate the means of a scale that runs the other way** (the Handbook's approach for an SMD). It is a judgement about the scale that a person should confirm, so it goes to the Maintainer instead, as any other definition mismatch.
- **Escalate every change-versus-follow-up difference, for MD too.** The first version did this. It kept a person on every such trial although the Handbook allows the MD to pool them, so the Maintainer chose automatic pooling.
