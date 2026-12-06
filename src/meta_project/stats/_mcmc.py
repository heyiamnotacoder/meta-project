"""Sampling the `gemtc` model with NumPyro's NUTS, with fixed seeds and convergence checks.

The likelihood follows the design's arm data: binomial with a logit link, or normal with
an identity or smd link (`_gemtc`). Contrast-level studies add a multivariate normal
likelihood on their reported effects (gemtc's `data.re`), with their own random effects.

Random effects are sampled non-centred: delta = mean + sd * L z, where L L' is gemtc's
multi-arm correlation (1 on the diagonal, 1/2 off it). L is lower triangular, so a study
with fewer arms than the widest one uses exactly the leading block it needs; the padding
draws of z have no likelihood and are not reported.
"""

from dataclasses import dataclass

import jax
import jax.numpy as jnp
import numpy as np
import numpyro
import numpyro.distributions as dist
from numpy.typing import NDArray
from numpyro.diagnostics import effective_sample_size, split_gelman_rubin
from numpyro.infer import MCMC, NUTS

from meta_project.stats._gemtc import (
    BinomialArms,
    Design,
    NormalArms,
    RelativeEffects,
    re_prior_sd,
)
from meta_project.stats._types import (
    Effects,
    HeterogeneityPrior,
    LogNormalVariance,
    ParameterConvergence,
    SamplerSettings,
    UniformSD,
)


@dataclass(frozen=True)
class Posterior:
    """Draws of the contrast parameters, and of the heterogeneity SD under random effects."""

    theta: NDArray[np.float64]  # (chains, draws, parameters)
    sd: NDArray[np.float64] | None  # (chains, draws)


def sample(
    design: Design,
    effects: Effects,
    scale: float,
    heterogeneity: HeterogeneityPrior,
    random_seed: int,
    sampler: SamplerSettings,
) -> Posterior:
    # Double precision, so results do not hinge on float32 rounding. JAX's precision is
    # process-wide, so it is switched on only when the Bayesian engine actually samples.
    numpyro.enable_x64()
    kernel = NUTS(_model, target_accept_prob=sampler.target_accept)
    mcmc = MCMC(
        kernel,
        num_warmup=sampler.warmup,
        num_samples=sampler.draws,
        num_chains=sampler.chains,
        chain_method="vectorized",
        progress_bar=False,
    )
    mcmc.run(
        jax.random.PRNGKey(random_seed),
        arms=design.arms,
        observed=jnp.asarray(design.observed),
        contrast=jnp.asarray(design.contrast),
        relative=design.relative,
        prior_sd=re_prior_sd(scale),
        heterogeneity=heterogeneity,
        om_scale=scale,
        random=effects == "random",
    )
    draws = mcmc.get_samples(group_by_chain=True)
    return Posterior(
        theta=np.asarray(draws["theta"], dtype=np.float64),
        sd=np.asarray(draws["sd"], dtype=np.float64) if effects == "random" else None,
    )


def release_compiled_models() -> None:
    """Drop every model XLA has compiled, once a network's fit is done.

    XLA keeps each compiled program mapped into memory: about 5,000 memory maps for one
    network (its consistency model and node-splits, which reuse each other's programs).
    Linux allows 65,530 per process by default, so a process that fits a dozen networks
    would otherwise fail with "Failed to materialize symbols".
    """
    jax.clear_caches()  # type: ignore[no-untyped-call]


def convergence(name: str, draws: NDArray[np.float64]) -> ParameterConvergence:
    """Split R-hat and effective sample size of one parameter's (chains, draws) array."""
    return ParameterConvergence(
        name=name,
        rhat=float(split_gelman_rubin(draws)),
        ess=float(effective_sample_size(draws)),
    )


def _model(
    arms: BinomialArms | NormalArms,
    observed: jax.Array,
    contrast: jax.Array,
    relative: RelativeEffects,
    prior_sd: float,
    heterogeneity: HeterogeneityPrior,
    om_scale: float,
    random: bool,
) -> None:
    studies, _, parameters = contrast.shape
    # Sites in the order an arm-level-only model has always had (theta, mu, sd, z), so a
    # seed gives the same draws for it as before contrast-level studies were added.
    theta = numpyro.sample("theta", dist.Normal(0.0, prior_sd).expand([parameters]).to_event(1))
    mu = (
        numpyro.sample("mu", dist.Normal(0.0, prior_sd).expand([studies]).to_event(1))
        if studies > 0
        else None
    )
    sd = _heterogeneity_sd(heterogeneity, om_scale) if random else None
    if mu is not None:
        _arm_level_likelihood(arms, observed, contrast, theta, mu, sd)
    if relative.count > 0:
        _relative_effects_likelihood(relative, theta, sd)


def _deltas(name: str, contrast: jax.Array, theta: jax.Array, sd: jax.Array | None) -> jax.Array:
    """Each study's arms vs its first arm, (studies, max_arms - 1): the mean effects, plus
    gemtc's correlated random effects when `sd` is sampled."""
    studies, max_arms, _ = contrast.shape
    mean = (contrast @ theta)[:, 1:]
    if sd is None:
        return mean
    z = numpyro.sample(name, dist.Normal(0.0, 1.0).expand([studies, max_arms - 1]).to_event(2))
    delta: jax.Array = mean + sd * z @ _multi_arm_cholesky(max_arms - 1).T
    return delta


def _relative_effects_likelihood(
    relative: RelativeEffects, theta: jax.Array, sd: jax.Array | None
) -> None:
    """gemtc's `releffect` likelihood: a study's reported effects vs its baseline arm are
    multivariate normal around its deltas. Padding predicts its own 0 exactly."""
    delta = _deltas("z_relative", jnp.asarray(relative.contrast), theta, sd)
    predicted = jnp.where(jnp.asarray(relative.observed), delta, 0.0)
    numpyro.sample(
        "y",
        dist.MultivariateNormal(predicted, covariance_matrix=jnp.asarray(relative.covariance)),
        obs=jnp.asarray(relative.estimates),
    )


def _arm_level_likelihood(
    arms: BinomialArms | NormalArms,
    observed: jax.Array,
    contrast: jax.Array,
    theta: jax.Array,
    mu: jax.Array,
    sd: jax.Array | None,
) -> None:
    studies = contrast.shape[0]
    delta = _deltas("z", contrast, theta, sd)
    mean = jnp.concatenate([jnp.zeros((studies, 1)), delta], axis=1)  # arm 0 is 0
    linear = mu[:, None] + mean
    with numpyro.handlers.mask(mask=observed):
        match arms:
            case BinomialArms(events=events, totals=totals):
                numpyro.sample(
                    "r",
                    dist.Binomial(total_count=jnp.asarray(totals), logits=linear),
                    obs=jnp.asarray(events),
                )
            case NormalArms(means=means, standard_errors=standard_errors, multiplier=multiplier):
                numpyro.sample(
                    "m",
                    dist.Normal(
                        linear * jnp.asarray(multiplier)[:, None], jnp.asarray(standard_errors)
                    ),
                    obs=jnp.asarray(means),
                )


def _heterogeneity_sd(prior: HeterogeneityPrior, om_scale: float) -> jax.Array:
    """The between-study SD under gemtc's `hy.prior`."""
    match prior:
        case UniformSD():
            uniform: jax.Array = numpyro.sample("sd", dist.Uniform(0.0, om_scale))
            return uniform
        case LogNormalVariance(meanlog=meanlog, sdlog=sdlog):
            variance = numpyro.sample("variance", dist.LogNormal(meanlog, sdlog))
            sd: jax.Array = numpyro.deterministic("sd", jnp.sqrt(variance))
            return sd


def _multi_arm_cholesky(size: int) -> jax.Array:
    correlation = 0.5 * (jnp.eye(size) + jnp.ones((size, size)))
    factor: jax.Array = jnp.linalg.cholesky(correlation)
    return factor
