"""Frequentist NMA, matching R `netmeta` (graph-theoretical, inverse variance).

Scope of this first engine: two-arm studies, binary Outcomes on the log odds ratio
scale, no zero cells. Anything else raises `UnsupportedNetworkError` rather than
being fitted approximately.

Known gap vs ADR-0002: a trial that doesn't connect to the network should be
included but not pooled. Here a disconnected network is refused outright; the
network growth rules (#15) and the full engine (#6) replace this.
"""

import math

import numpy as np
from numpy.typing import NDArray

from meta_project.stats._types import (
    BinaryNetwork,
    BinaryStudy,
    FrequentistModel,
    NetworkFit,
    RelativeEffect,
    UnsupportedNetworkError,
)

Z_975 = 1.959963984540054


def fit_frequentist(network: BinaryNetwork, model: FrequentistModel) -> NetworkFit:
    _check_supported(network)
    treatments = network.treatments
    column = {t: i for i, t in enumerate(treatments[1:])}  # parameter: effect vs reference

    design = np.zeros((len(network.studies), len(column)))
    log_or = np.empty(len(network.studies))
    variance = np.empty(len(network.studies))
    for row, study in enumerate(network.studies):
        first, second = study.arms
        log_or[row], variance[row] = _log_odds_ratio(study)
        if second.treatment in column:
            design[row, column[second.treatment]] = 1.0
        if first.treatment in column:
            design[row, column[first.treatment]] = -1.0

    weights = 1.0 / variance
    estimate, _ = _weighted_least_squares(design, log_or, weights)
    residual = log_or - design @ estimate
    q = float(residual @ (weights * residual))
    df = len(network.studies) - len(column)
    tau2 = _dersimonian_laird_tau2(design, weights, q, df)

    if model.effects == "random":
        weights = 1.0 / (variance + tau2)
    estimate, covariance = _weighted_least_squares(design, log_or, weights)

    effects = tuple(
        _relative_effect(treatment, float(estimate[i]), float(covariance[i, i]))
        for treatment, i in column.items()
    )
    return NetworkFit(reference=network.reference, effects=effects, tau2=tau2, q=q, df=df)


def _check_supported(network: BinaryNetwork) -> None:
    for study in network.studies:
        if len(study.arms) != 2:
            raise UnsupportedNetworkError(
                f"{study.study_id}: only two-arm studies are supported, got {len(study.arms)} arms"
            )
        if any(arm.events in (0, arm.total) for arm in study.arms):
            raise UnsupportedNetworkError(f"{study.study_id}: zero cells are not supported yet")
    if not _is_connected(network):
        raise UnsupportedNetworkError("the treatment network is not connected")


def _is_connected(network: BinaryNetwork) -> bool:
    neighbours: dict[str, set[str]] = {t: set() for t in network.treatments}
    for study in network.studies:
        names = {arm.treatment for arm in study.arms}
        for name in names:
            neighbours[name] |= names - {name}
    reached, frontier = {network.reference}, [network.reference]
    while frontier:
        for nxt in neighbours[frontier.pop()] - reached:
            reached.add(nxt)
            frontier.append(nxt)
    return reached == set(network.treatments)


def _log_odds_ratio(study: BinaryStudy) -> tuple[float, float]:
    """Log odds ratio of the second arm vs the first, and its variance."""
    first, second = study.arms
    a, b = second.events, second.total - second.events
    c, d = first.events, first.total - first.events
    return math.log((a * d) / (b * c)), 1 / a + 1 / b + 1 / c + 1 / d


def _weighted_least_squares(
    design: NDArray[np.float64], y: NDArray[np.float64], weights: NDArray[np.float64]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    covariance = np.linalg.inv(design.T @ (weights[:, None] * design))
    return covariance @ design.T @ (weights * y), covariance


def _dersimonian_laird_tau2(
    design: NDArray[np.float64], weights: NDArray[np.float64], q: float, df: int
) -> float:
    """Generalised DerSimonian-Laird estimator, as in `netmeta` (Jackson et al. 2012)."""
    if df <= 0:
        return 0.0
    information = design.T @ (weights[:, None] * design)
    leverage = np.trace(np.linalg.inv(information) @ design.T @ ((weights**2)[:, None] * design))
    return max(0.0, (q - df) / (float(weights.sum()) - float(leverage)))


def _relative_effect(treatment: str, log_estimate: float, variance: float) -> RelativeEffect:
    se = math.sqrt(variance)
    return RelativeEffect(
        treatment=treatment,
        log_estimate=log_estimate,
        standard_error=se,
        lower=log_estimate - Z_975 * se,
        upper=log_estimate + Z_975 * se,
    )
