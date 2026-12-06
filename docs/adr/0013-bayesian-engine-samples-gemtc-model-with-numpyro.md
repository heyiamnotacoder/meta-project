# The Bayesian engine samples gemtc's model with NumPyro NUTS, puts the vague prior on effects vs the reference, and extends short runs before failing

ADR-0002 asks for a Bayesian engine with `gemtc`'s likelihood, link and priors, in our own Python. `stats._gemtc` writes gemtc's consistency and node-split models as arrays: binomial likelihood, logit link, multi-arm random effects with correlation 1/2, study baselines and effects `~ N(0, (15 · om.scale)²)`, `sd ~ U(0, om.scale)`, and `om.scale` computed as gemtc's `guess.scale`. `stats._mcmc` samples them with NumPyro's NUTS (4 chains, non-centred random effects, double precision, a fixed `model.random_seed` from the Living Meta-analysis definition; named so it is never confused with the Seed Meta-analysis).

Four choices differ from running gemtc by hand:

- **Where the vague prior sits.** gemtc puts `N(0, (15 · om.scale)²)` on the edges of a minimum-diameter spanning tree of the network (and, in a node-split model, on the indirect tree plus the direct parameter). We put it on each Treatment's effect vs the reference. With a prior this vague the posteriors agree within Monte Carlo error, which the Seam 2 fixture checks, and the model needs no spanning tree.
- **Short runs are extended before they fail.** Every reported parameter must reach R̂ < 1.01 and an effective sample size > 1000 (spec #1). A run that falls short is repeated with twice the draws, up to `SamplerSettings.max_draws`, as an analyst would do by hand; every attempt uses the same seed, so the result is still reproducible. If the longest run still falls short, `NotConvergedError` is raised and there are no estimates.
- **No global inconsistency test.** gemtc has none for this model, so a Bayesian fit reports node-splits only and the inconsistency gate uses those.
- **A node-split re-bases a contrast-level study on variances.** gemtc 1.1-2 re-bases a multi-arm `data.re` study that holds both split Treatments on its standard errors as if they were variances, which gives its direct comparison the wrong standard error when neither split Treatment is the study's baseline. We do it on variances (ADR-0017).

## A Seed's own priors

A Seed that set its own gemtc priors is fitted with them, so that its Seed Reproduction compares like with like. The definition records them by Outcome kind (`model.priors`), as the Seed passed them to `mtc.model`: a fixed `om.scale`, and a log-normal prior on the between-study variance in place of `sd ~ U(0, om.scale)`, as gemtc's `mtc.hy.prior("var", "dlnorm", meanlog, 1/sdlog²)`. The systemic Seed sets both for its binary Outcomes (#10). `stats.BayesianModel` takes the consistency model's priors (`priors`) and the node-splits' (`node_split_priors`) apart, as gemtc's `mtc.model` and `mtc.nodesplit` do; the systemic Seed ran `mtc.nodesplit` without priors, so its node-splits keep gemtc's defaults. `tests/fixtures/gemtc/smoking-seed-priors.R` is the reference.

With an effect prior as tight as this Seed's (SD 3.0), where the prior sits (the first choice above) starts to matter. On the smoking network the consistency estimates still match gemtc's within the Seed Reproduction tolerance, but a node-split's wide indirect estimate under these priors missed gemtc's by about 0.06 on the log-OR scale. That case does not arise with the Seed's own node-split settings. The Seed Reproduction on the Seed's much larger networks is the check that the placement still holds there.

## Considered Options

- **PyMC**: also fine statistically, but compiles through a C toolchain at run time; NumPyro (JAX) is lighter and reproducible from a single PRNG key.
- **JAGS through `rjags` or a Python binding**: the exact sampler gemtc uses, but a second runtime language in every update, which ADR-0002 rules out.
- **Copying gemtc's spanning-tree prior exactly**: more code for a difference far below the Seed Reproduction tolerance.
- **Failing as soon as one run falls short**: simpler, but small random-effects networks (where τ is weakly identified) would fail routinely for want of draws, not for a real convergence problem.
