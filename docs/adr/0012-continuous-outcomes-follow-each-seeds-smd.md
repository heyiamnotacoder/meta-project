# Continuous Outcomes: each frequentist style computes the SMD as its Seed's software does

Two of the Cochrane topical Seed's short-term NMAs and four of the Drucker systemic Seed's Outcomes are continuous. An Outcome now has a `kind` (`binary` or `continuous`) and an `effect_measure`: `OR` for binary Outcomes; `MD` (one scale across the network) or `SMD` (different scales) for continuous ones. A continuous Outcome's study files hold `mean`, `sd` and `total` per arm, and `evidence` rejects arms that don't fit the Outcome's kind.

`stats` takes a `BinaryNetwork` or a `ContinuousNetwork`, and every estimate it returns is on the **analysis scale**, where no effect is 0: the log odds ratio, or the difference itself. `reporting` alone turns that into what readers see (odds ratios exponentiated; MD and SMD as they are), and the site draws ratios on a log axis around 1 and differences on a linear axis around 0. The Conclusion Flip rules already worked on the sign and on intervals around 0, so they needed no change.

"SMD" is not one estimator. Each frequentist style computes it as the software of the Seeds it reproduces does, because a Seed Reproduction must match to ±0.01:

- **`netmeta` style** (R `meta::pairwise`, netmeta ≥ 2.0): Cohen's d, the SD pooled over all of a study's arms, Var = 1/n₁ + 1/n₂ + d²/(2N) with N the study's total (Crippa & Orsini 2016).
- **Stata-REML style** (`network setup`, version 1.4.1, `smd` with its default `sdpool(on)`): Hedges' g = J(df)·d, the SD pooled over all arms with df = Σ(n − 1), Var = 1/n₁ + 1/n₂ + K(df)·g², and covariance 1/n_base + K·g₁g₂ between a study's contrasts (White & Thomas 2005, equations 9 and 14). Stata sets up every study in its augmented format first, so a study without the reference Treatment gets a reference arm of 10⁻⁵ participants with the study's n-weighted mean SD. That arm's contrasts cancel when Stata converts to the standard format, but it stays in the pooled SD and lowers its degrees of freedom by almost 1, so we pool it too. This is unlike ADR-0009, where augmentation was an approximation we could drop: here it is part of the SMD the Seed analysed.

The MD is the same in both: each arm keeps its own SD (`meta`'s default, and Stata's default `sdpool(off)` for `md`).

## Considered options

- **One SMD for every engine.** Simpler, but every Seed Reproduction would then carry a systematic gap (Hedges' J shrinks a small trial's SMD by a few percent), which would be indistinguishable from an automation error.
- **Keep `log_estimate` and document that it holds a difference for continuous Outcomes.** No rename for the other engines, but a field that says "log" and holds an SMD would mislead every future reader of the code.

## Consequences

The reference fixtures are R `netmeta` 3.7-0 (with `meta` 9.0) on the Stowe 2010 Parkinson's network for both measures, and R `metafor` REML on contrasts built from `network_setup.ado`'s formulas (`tests/fixtures/stata/stowe-reml.R`); both styles match them to 1e-6. There is no Stata output for a continuous network yet: Seed Reproduction (#9) checks the Stata SMD against the Cochrane Seed's published numbers.

The Bayesian engine (#8) takes continuous data as contrasts, as `gemtc`'s `data.re` does for the Drucker Seed's MD Outcomes; it adds that to `fit` for `ContinuousNetwork`. The daily update does not yet extract continuous data or apply the design rules to it (#48): until then, a new study enters a continuous Outcome only when added by hand.
