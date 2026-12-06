# A crossover's paired estimate and a cluster trial's adjusted estimate are copied by the model, converted in code, and preferred by the design rules

The Cochrane Handbook prefers a crossover trial's paired (within-participant) estimate to its first-period data, and a cluster trial's cluster-adjusted estimate to dividing its arms by a design effect (chapter 23). Study files and both engines take contrast-level data (ADR-0017), so the extraction now asks for these estimates and the design rules (ADR-0006) prefer them.

**The model copies, code converts.** For a crossover or cluster trial the extraction asks for one `estimate` per Outcome: the two Treatments it compares (mapped to the Living Meta-analysis's Treatments as arms are), its measure (`odds_ratio`, `mean_difference`, `standardised_mean_difference`, or `other`), its value, and its 95% confidence interval and standard error exactly as the source gives them, null where it gives none. The model never computes one from another. `extraction.on_analysis_scale` then puts it on the Outcome's analysis scale by the Handbook's 6.3.1 arithmetic: a difference's standard error is the one reported, else its 95% CI's width over 3.92; an odds ratio becomes its log, with the log CI's width over 3.92. An odds ratio needs its CI, since a reported SE could be on either scale.

**The design rules take the estimate when it can be used**, as contrast-level data with one contrast (`treatment` vs the baseline `versus`), and say so in the provenance note ("Paired estimate used: odds ratio 4.1 (95% CI 1.9 to 8.8)."). It can't be used when:

- its measure is not the Outcome's (a risk ratio for an OR Outcome, an MD for an SMD Outcome);
- its numbers are missing, not finite, or inconsistent (an odds ratio at or below 0, a CI that doesn't hold the value, an SE at or below 0, neither SE nor CI);
- a Treatment is outside the network, or both are the same Treatment;
- it is a crossover's paired SMD, which is standardised by the within-participant SD and so is on a different scale from every parallel trial's SMD.

Then the trial falls back to the existing rule (first-period data, or the design effect), and if that has no data either, the Outcome is unusable with both reasons ("Crossover trial's paired estimate can't be used (it is another measure, not an odds ratio), and it reports no first-period data.").

**One estimate of two Treatments.** A crossover or cluster trial of three or more Treatments that reports adjusted estimates for each pair is rare; the model gives null and the trial falls back to its arms. Supporting it needs the estimates' covariance, which trials almost never report.

## Considered Options

- **Let the model put the estimate on the analysis scale**: one step fewer, but a log, a CI-to-SE conversion and a direction would be done by a model and could not be checked; copying what the source says and converting in code can be.
- **Prefer first-period data when both are reported**: simpler to explain, but it throws away the second period and the Handbook prefers the paired analysis.
- **Accept a paired SMD as is**: it would pool a within-participant SMD with between-participant ones, which overstates the crossover's effect.
- **Keep the old `paired_estimate` / `cluster_adjusted_estimate` flags and list such trials as unusable**: what the rules did before; it drops the evidence the Handbook prefers.
