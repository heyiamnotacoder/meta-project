"""Bayesian NMA, matching R `gemtc` (ADR-0002).

Fits the consistency model for estimates, the league table and SUCRA, then one node-split
model per comparison with both direct and indirect evidence. Every run must converge
(R-hat < 1.01 and effective sample size > 1000 for every reported parameter) or the fit
fails with `NotConvergedError`; there is no silent result.

The likelihood and link follow the Outcome, as gemtc's: binomial with a logit link for odds
ratios; normal with an identity link for mean differences and with gemtc's `smd` link
(Hedges' g) for standardised mean differences (ADR-0019).

Unlike the frequentist engine, no study is left out for having no events: the arm-based
binomial likelihood fits zero cells as they are, as gemtc does.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import permutations

import numpy as np
from numpy.typing import NDArray

from meta_project.stats._gemtc import (
    DIRECT,
    Design,
    Link,
    consistency_design,
    effect_parameter,
    link,
    node_split_design,
    om_scale,
    splittable_comparisons,
)
from meta_project.stats._mcmc import Posterior, convergence, sample
from meta_project.stats._network import PooledNetwork, pooled_network
from meta_project.stats._posterior import interval, interval_mcse, sucra, tail_p_value
from meta_project.stats._types import (
    BayesianDiagnostics,
    BayesianModel,
    BayesianPriors,
    BinaryNetwork,
    BinaryStudy,
    Comparison,
    ContinuousNetwork,
    ContinuousStudy,
    Direction,
    IntervalErrors,
    MonteCarloStandardErrors,
    Network,
    NetworkFit,
    NodeSplit,
    NodeSplitMonteCarloErrors,
    NotConvergedError,
    ParameterConvergence,
    Ranking,
    RankScore,
    RelativeEffect,
    UnsupportedNetworkError,
)

__all__ = ["fit_bayesian"]


def fit_bayesian(network: Network, model: BayesianModel) -> NetworkFit:
    # Two identical arms, so the type checker sees one study type per call of `_fit`.
    match network:
        case BinaryNetwork():
            studies = _arm_level_studies(network.studies, BinaryStudy)
            return _fit(_pooled(network.reference, studies), network.better, link(network), model)
        case ContinuousNetwork():
            continuous = _arm_level_studies(network.studies, ContinuousStudy)
            return _fit(
                _pooled(network.reference, continuous), network.better, link(network), model
            )


def _fit[S: (BinaryStudy, ContinuousStudy)](
    pooled: PooledNetwork[S], better: Direction, gemtc_link: Link, model: BayesianModel
) -> NetworkFit:
    guessed = om_scale(pooled)
    scale = _scale(model.priors, guessed)
    consistency = _fit_consistency(
        consistency_design(pooled, gemtc_link), pooled.treatments, model, scale
    )
    node_split_model = replace(model, priors=model.node_split_priors)
    splits = tuple(
        _fit_node_split(
            node_split_design(pooled, gemtc_link, t1, t2),
            pooled.reference,
            node_split_model,
            _scale(model.node_split_priors, guessed),
            t1,
            t2,
        )
        for t1, t2 in splittable_comparisons(pooled)
    )
    return NetworkFit(
        reference=pooled.reference,
        effects=consistency.effects,
        league=consistency.league,
        ranking=_ranking(pooled.treatments, consistency.draws, better),
        node_splits=tuple(s.result for s in splits),
        tau2=consistency.tau2,
        diagnostics=BayesianDiagnostics(
            random_seed=model.random_seed,
            sampler=model.sampler,
            om_scale=scale,
            convergence=consistency.convergence + tuple(c for s in splits for c in s.convergence),
            monte_carlo_error=consistency.monte_carlo_error,
            node_split_monte_carlo_error=tuple(s.monte_carlo_error for s in splits),
        ),
        not_pooled=pooled.not_pooled,
    )


def _scale(priors: BayesianPriors, guessed: float) -> float:
    """gemtc's `om.scale`: the priors' fixed one, or else `guess.scale` from the data."""
    return guessed if priors.om_scale is None else priors.om_scale


@dataclass(frozen=True)
class _ArmLevel[S: (BinaryStudy, ContinuousStudy)]:
    reference: str
    studies: tuple[S, ...]


def _pooled[S: (BinaryStudy, ContinuousStudy)](
    reference: str, studies: tuple[S, ...]
) -> PooledNetwork[S]:
    return pooled_network(_ArmLevel(reference, studies))


def _arm_level_studies[S: (BinaryStudy, ContinuousStudy)](
    studies: tuple[object, ...], kind: type[S]
) -> tuple[S, ...]:
    arm_level = tuple(s for s in studies if isinstance(s, kind))
    if len(arm_level) < len(studies):
        raise UnsupportedNetworkError(
            "the Bayesian engine fits arm-level studies only so far; contrast-level ones "
            "(gemtc's data.re) are #33"
        )
    return arm_level


@dataclass(frozen=True)
class _Consistency:
    draws: NDArray[np.float64]
    """(draws, treatments): each Treatment's effect vs the reference, all chains pooled."""
    effects: tuple[RelativeEffect, ...]
    league: tuple[Comparison, ...]
    tau2: float
    convergence: tuple[ParameterConvergence, ...]
    monte_carlo_error: tuple[MonteCarloStandardErrors, ...]


@dataclass(frozen=True)
class _NodeSplitRun:
    result: NodeSplit
    convergence: tuple[ParameterConvergence, ...]
    monte_carlo_error: NodeSplitMonteCarloErrors


def _fit_consistency(
    design: Design, treatments: tuple[str, ...], model: BayesianModel, scale: float
) -> _Consistency:
    """`treatments`: the reference first, then the Treatments of `design`'s parameters."""
    reference, *others = treatments
    posterior, checks = _converged_run(
        design,
        model,
        scale,
        "the consistency model",
        lambda p: {effect_parameter(t): p.theta[:, :, i] for i, t in enumerate(others)},
    )
    # (chains, draws, treatments), the reference's column all zeros.
    by_chain = np.concatenate([np.zeros((*posterior.theta.shape[:2], 1)), posterior.theta], axis=2)
    draws = by_chain.reshape(-1, by_chain.shape[-1])
    league = _league(treatments, draws)
    vs_reference = {c.treatment: c for c in league if c.versus == reference}
    return _Consistency(
        draws=draws,
        effects=tuple(
            RelativeEffect(
                treatment=t,
                estimate=vs_reference[t].estimate,
                standard_error=float(np.std(draws[:, i + 1], ddof=1)),
                lower=vs_reference[t].lower,
                upper=vs_reference[t].upper,
            )
            for i, t in enumerate(others)
        ),
        league=league,
        tau2=0.0 if posterior.sd is None else float(np.median(posterior.sd)) ** 2,
        convergence=checks,
        monte_carlo_error=tuple(
            MonteCarloStandardErrors(t, *interval_mcse(by_chain[:, :, i + 1]))
            for i, t in enumerate(others)
        ),
    )


def _fit_node_split(
    design: Design, reference: str, model: BayesianModel, scale: float, t1: str, t2: str
) -> _NodeSplitRun:
    column = {name: i for i, name in enumerate(design.parameters)}

    def vs_reference(posterior: Posterior, treatment: str) -> NDArray[np.float64]:
        if treatment == reference:
            return np.zeros(posterior.theta.shape[:2])
        return posterior.theta[:, :, column[effect_parameter(treatment)]]

    def direct_and_indirect(posterior: Posterior) -> dict[str, NDArray[np.float64]]:
        return {
            "direct": posterior.theta[:, :, column[DIRECT]],
            "indirect": vs_reference(posterior, t2) - vs_reference(posterior, t1),
        }

    label = f"node-split {t2} vs {t1}"
    posterior, checks = _converged_run(
        design, model, scale, f"the {label} model", direct_and_indirect
    )
    split = direct_and_indirect(posterior)
    return _NodeSplitRun(
        result=NodeSplit(
            treatment=t2,
            versus=t1,
            direct=interval(split["direct"]),
            indirect=interval(split["indirect"]),
            p_value=tail_p_value(split["direct"], split["indirect"]),
        ),
        convergence=tuple(replace(c, name=f"{label}: {c.name}") for c in checks),
        monte_carlo_error=NodeSplitMonteCarloErrors(
            treatment=t2,
            versus=t1,
            direct=IntervalErrors(*interval_mcse(split["direct"])),
            indirect=IntervalErrors(*interval_mcse(split["indirect"])),
        ),
    )


def _converged_run(
    design: Design,
    model: BayesianModel,
    scale: float,
    label: str,
    reported: Callable[[Posterior], dict[str, NDArray[np.float64]]],
) -> tuple[Posterior, tuple[ParameterConvergence, ...]]:
    """Sample until every reported parameter (and sd) converges, or fail.

    A run that falls short is repeated with twice the draws, up to `sampler.max_draws`, as
    one would by hand. Every attempt uses the same seed, so the outcome stays reproducible.
    """
    settings = model.sampler
    while True:
        posterior = sample(
            design, model.effects, scale, model.priors.heterogeneity, model.random_seed, settings
        )
        parameters = reported(posterior)
        if posterior.sd is not None:
            parameters["sd"] = posterior.sd
        checks = tuple(convergence(name, draws) for name, draws in parameters.items())
        if all(c.converged for c in checks):
            return posterior, checks
        if settings.draws >= settings.max_draws:
            raise NotConvergedError(label, checks)
        settings = replace(settings, draws=min(2 * settings.draws, settings.max_draws))


def _league(treatments: tuple[str, ...], draws: NDArray[np.float64]) -> tuple[Comparison, ...]:
    index = {t: i for i, t in enumerate(treatments)}
    league = []
    for t, v in permutations(treatments, 2):
        summary = interval(draws[:, index[t]] - draws[:, index[v]])
        league.append(Comparison(t, v, summary.estimate, summary.lower, summary.upper))
    return tuple(league)


def _ranking(treatments: tuple[str, ...], draws: NDArray[np.float64], better: Direction) -> Ranking:
    scores = sucra(draws, better)
    ranked = sorted(zip(treatments, scores, strict=True), key=lambda pair: -pair[1])
    return Ranking(method="SUCRA", scores=tuple(RankScore(t, float(s)) for t, s in ranked))
