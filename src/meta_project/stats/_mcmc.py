"""Sampling the `gemtc` model with NumPyro's NUTS, with fixed seeds and convergence checks.

The likelihood follows the design's arm data: binomial with a logit link, or normal with
an identity or smd link (`_gemtc`).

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

from meta_project.stats._gemtc import BinomialArms, Design, NormalArms, re_prior_sd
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
    prior_sd: float,
    heterogeneity: HeterogeneityPrior,
    om_scale: float,
    random: bool,
) -> None:
    studies, max_arms, parameters = contrast.shape
    theta = numpyro.sample("theta", dist.Normal(0.0, prior_sd).expand([parameters]).to_event(1))
    mu = numpyro.sample("mu", dist.Normal(0.0, prior_sd).expand([studies]).to_event(1))
    mean = contrast @ theta  # (studies, max_arms); arm 0 is 0
    if random:
        sd = _heterogeneity_sd(heterogeneity, om_scale)
        z = numpyro.sample("z", dist.Normal(0.0, 1.0).expand([studies, max_arms - 1]).to_event(2))
        delta = mean[:, 1:] + sd * z @ _multi_arm_cholesky(max_arms - 1).T
        mean = jnp.concatenate([jnp.zeros((studies, 1)), delta], axis=1)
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
