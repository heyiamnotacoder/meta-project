# Living Meta-analyses are network meta-analyses in the Seed's own statistical framework

Each Living Meta-analysis covers one condition and many treatments, so its statistics are a network meta-analysis, not a set of pairwise meta-analyses. Wide "many drugs" Seeds are almost always NMAs, so only an NMA engine can do a faithful Seed Reproduction. NMA also lets autonomous updates move drug-vs-drug estimates and rankings even where no head-to-head trial exists.

Each Living Meta-analysis uses the **same statistical framework as its Seed**: Bayesian (matching R `gemtc`: same likelihood, priors and link) or frequentist (matching R `netmeta`). The paper compares our autonomous updates against manually maintained versions of the same NMA. If the model differed, any gap between the two would be a mix of model effects and automation effects. So the engine supports both, and we run one pilot in each: systemic atopic dermatitis (Bayesian Seed: the Drucker living NMA, `gemtc`) and topical atopic dermatitis (frequentist Seed: Cochrane, Lax 2024, Stata `network`/`mvmeta` with REML).

Both engines are our own Python code. They are checked against saved reference outputs, used as test fixtures:
- **Bayesian:** `gemtc`, within Monte Carlo error, with fixed seeds.
- **Frequentist:** Stata multivariate REML (the Cochrane Seed's published results) and `netmeta`. The `netmeta` fixture is the public BMJ 2024 acute migraine dataset.

## Considered Options

- **Frequentist only**: a simpler single engine, but a Bayesian Seed cannot be reproduced exactly, and the head-to-head comparison becomes confounded by the model difference.
- **Pairwise MA per drug vs placebo**: cannot reproduce an NMA Seed and cannot compare drugs with each other.
- **Call R `gemtc`/`netmeta` at runtime**: these are the reference implementations, but they would add a second runtime language to every automated update.

## Consequences

Every update must re-check network connectivity and consistency. A trial that doesn't connect to the network is included but not pooled. Bayesian updates are reproducible only with fixed random seeds and a stated Monte Carlo tolerance.
