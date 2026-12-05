# The Bayesian engine fits continuous Outcomes with gemtc's arm-based normal likelihood

The Drucker systemic Seed analyses EASI, POEM, DLQI and PP-NRS as mean differences in `gemtc`, and the Bayesian engine (ADR-0013) fitted binary Outcomes only. It now fits a `ContinuousNetwork` with the model `gemtc` itself fits to arm-level continuous data, `likelihood = "normal"` with one of two links:

- **MD, `link = "identity"`:** `m[i,k] ~ N(mu[i] + delta[i,k], se[i,k]²)` with each arm's SE = sd / √n. This is how the Drucker Seed's code fits its mean-difference Outcomes (`mtc.network(data.ab = …)` with per-arm `mean` and `std.err`).
- **SMD, `link = "smd"`:** `m[i,k] ~ N((mu[i] + delta[i,k]) · s[i] / J[i], sd[i,k]² / n[i,k])`, with `s[i]` the SD pooled over study i's arms and `J = 1 − 3 / (4 (N − arms) − 1)`. `delta` is then Hedges' g with the approximate J. As in ADR-0014, the engine computes the SMD as its software does, so this is a third SMD estimator next to `netmeta`'s Cohen's d and Stata's Hedges' g with the exact J.

The rest of gemtc's model is unchanged: study baselines and effects `~ N(0, (15 · om.scale)²)`, `sd ~ U(0, om.scale)`. `om.scale` is gemtc's `guess.scale`, which for continuous arms is the largest difference between two raw means in one study. gemtc uses that raw-scale value for the SMD too, which makes the heterogeneity prior very wide on the SMD scale; we copy it, because the Seed Reproduction must match gemtc, not a better prior. A node-split model drops or splits a multi-arm study's arms as for binary data, so the smd link pools the SD over each rewritten study's own arms, as gemtc's rewritten data does.

NUTS now targets an acceptance rate of 0.95 (`SamplerSettings.target_accept`) instead of NumPyro's 0.8. On the Parkinson's network (7 studies), 0.8 mixed poorly in the heterogeneity SD's tail and gave credible interval bounds up to 0.13 off, or runs that never converged; at 0.95, six seeds all converged at the default run length, and a long run matches gemtc within 0.015 for MD and SMD. The setting applies to binary Outcomes too: on the smoking network their results move only within Monte Carlo error, every one of six seeds still converges, and runs take about as long.

## Considered options

- **Feed the engine contrasts, as `gemtc`'s `data.re`** (what ADR-0014 expected). For an MD built from arm means it is the same model up to the vague baseline prior; gemtc's two forms of its Parkinson's data agree within 0.03, and the fixture checks our arm-level fit against both. But for the SMD it would mean picking an estimator gemtc does not use, and the evidence store holds arms, not contrasts. Contrast-level studies (`data.re`, mixed with arm-level ones as gemtc allows) arrive with #33, as a second likelihood block in the same design.
- **A dense mass matrix in NUTS.** It mixed the SMD model at the default acceptance rate, but was less reliable than a 0.95 target across seeds on both measures and on the smoking network.

## Consequences

The Seam 2 fixture is gemtc's own Parkinson's network (`tests/fixtures/gemtc/parkinson.R`), MD and SMD, common and random effects, with node-splits, plus gemtc's fit of the same data as relative effects. Seven studies barely inform the heterogeneity SD, so the random-effects tests run four times longer than the default, and node-split bounds are checked to 3% of the interval's width (both samplers' tails differ by up to 0.075 there, and gemtc's own SMD heterogeneity SD has R̂ 1.03). Certainty ratings for MD and SMD still wait on clinical thresholds (#51).
