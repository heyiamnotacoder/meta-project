# The Stata-REML model is fitted in its exact form, not Stata's augmented approximation

The topical atopic dermatitis Seed (Cochrane, Lax 2024) was analysed with Stata `network`/`mvmeta`: a contrast-based multivariate random-effects model with one τ² for every comparison (`bscov(exch 0.5)`), fitted by REML. Each Living Meta-analysis definition picks this model with `model.style: stata-reml` (the default stays `netmeta`). Where our engine could follow Stata's defaults or the model behind them, it follows the model:

- **Exact ("standard") data format, no augmentation.** By default Stata gives every study without the reference Treatment a near-empty reference arm (`augment(0.001)`) so that all studies can be written as contrasts vs one Treatment. White (2015) shows this moves results in the fifth or sixth decimal; our fit matches Stata's printed standard-format output to 1e-5, and its augmented node-splits and inconsistency test to 1e-4.
- **A node-split is reported only where there is indirect evidence.** With augmentation, Stata can return a "split" for a comparison with no indirect evidence, estimated from the near-empty arms alone (the Cochrane Seed's `NMA_direct_indirect_*` files have indirect intervals like 0 to 2×10¹³⁰). Our engine reports no split there, because there is nothing to compare. This is not a mismatch to chase in Seed Reproduction.
- **Rankings are P-scores, not simulated SUCRA.** Stata's `network rank` draws from the estimates' normal distribution, so its SUCRA has Monte Carlo error. A P-score is the exact value that SUCRA estimates (Rücker & Schwarzer 2015), so Stata's SUCRA should agree within its simulation error.

We do follow Stata where it is a modelling choice: standard errors allow for the uncertainty in τ² (mvmeta's default, slightly wider than R `metafor`'s), node-splits are the symmetric `network sidesplit` with τ² refitted for each comparison, the global inconsistency test is the Wald test of the design-by-treatment interaction model, and studies with no events in any arm are pooled with 0.5 added to every cell (`network setup`'s `zeroadd`).

## Considered options

- **Replicate augmentation.** Bit-for-bit closer to Stata's default output, but it adds an arbitrary tuning constant to the model and produces meaningless node-splits that the inconsistency gate would then have to ignore.

## Consequences

Seed Reproduction (#9) compares against numbers Stata produced with augmentation; the expected gap is well inside the ±0.01 tolerance. The reference fixtures are Stata's published output for the smoking network (White 2015, Stata Journal) and R `metafor` REML on the migraine network, in `tests/fixtures/stata/`.
