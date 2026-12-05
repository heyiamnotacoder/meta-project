"""Summaries of posterior draws: medians, 95% CrIs, their Monte Carlo error, and SUCRA."""

import math

import numpy as np
from numpy.typing import NDArray
from numpyro.diagnostics import effective_sample_size
from scipy.stats import beta

from meta_project.stats._types import Direction, LogInterval

QUANTILES = (0.025, 0.5, 0.975)
# One standard error either side of the estimate, as for a normal distribution.
_ONE_SE = (0.15865525393145707, 0.8413447460685429)


def interval(draws: NDArray[np.float64]) -> LogInterval:
    """Posterior median and 95% equal-tailed CrI (R's default quantile type, as gemtc)."""
    lower, median, upper = np.quantile(draws, QUANTILES)
    return LogInterval(log_estimate=float(median), lower=float(lower), upper=float(upper))


def quantile_mcse(draws: NDArray[np.float64], probability: float) -> float:
    """Monte Carlo standard error of a quantile of a (chains, draws) array.

    Vehtari et al. (2021), as in the R `posterior` package's `mcse_quantile`: the ESS of the
    indicator draws <= quantile gives a beta interval for the quantile's rank, read back
    on the sorted draws.
    """
    flat = np.sort(draws.ravel())
    size = flat.size
    below = (draws <= np.quantile(draws, probability)).astype(np.float64)
    ess = float(effective_sample_size(below))
    if not math.isfinite(ess) or ess <= 0:
        return math.inf
    a, b = beta.ppf(np.array(_ONE_SE), ess * probability + 1, ess * (1 - probability) + 1)
    low = flat[max(math.floor(float(a) * size), 1) - 1]
    high = flat[min(math.ceil(float(b) * size), size) - 1]
    return float(high - low) / 2


def interval_mcse(draws: NDArray[np.float64]) -> tuple[float, float, float]:
    """Monte Carlo standard errors of `interval`'s median, lower and upper bounds."""
    lower, median, upper = QUANTILES
    return (
        quantile_mcse(draws, median),
        quantile_mcse(draws, lower),
        quantile_mcse(draws, upper),
    )


def sucra(effects: NDArray[np.float64], better: Direction) -> NDArray[np.float64]:
    """SUCRA per Treatment from (draws, treatments) effects, as gemtc's `sucra`.

    SUCRA = (T - 1 - mean rank) / (T - 1), ranks counted from 0 for the best Treatment.
    """
    signed = effects if better == "higher" else -effects
    # A Treatment's rank in one draw is the number of Treatments that beat it.
    ranks = (signed[:, None, :] > signed[:, :, None]).sum(axis=2)
    treatments = effects.shape[1]
    result: NDArray[np.float64] = (treatments - 1 - ranks.mean(axis=0)) / (treatments - 1)
    return result


def tail_p_value(direct: NDArray[np.float64], indirect: NDArray[np.float64]) -> float:
    """gemtc's node-split p-value: 2 * min(P(direct > indirect), P(direct <= indirect))."""
    p = float(np.mean(direct > indirect))
    return 2 * min(p, 1 - p)
