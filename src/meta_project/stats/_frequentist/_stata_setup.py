"""Arm-level data to each study's contrasts vs its first arm, with their within-study
covariance, as Stata `network setup` makes them in the "standard" format (White 2015).

A study's arms are put in network order (reference first, then sorted by id), and every
other arm is contrasted with its first:

- OR: log odds ratios; 0.5 added to every cell of a study with a zero cell
  (`zeroadd(0.5)`), even when no arm has events.
- MD: differences in means, each arm with its own SD (`md`, default `sdpool(off)`).
- SMD: Hedges' g with the SD pooled over all of the study's arms, and the exact
  corrections of White & Thomas (2005), equations (9) and (14) (`smd`, default
  `sdpool(on)`). Pooling over all arms keeps a multi-arm study's contrasts consistent.
  A study without the reference also pools the near-empty reference arm Stata adds to
  it before converting to the standard format (`_augmented_sd`).

A contrast-level study (ADR-0017) is set up from its reported estimates, as Stata
`network import` takes them: its arms are the independent arms the contrasts stand for
(`independent_arms`), re-based to the first in network order.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from meta_project.stats._contrast_level import independent_arms
from meta_project.stats._frequentist._contrasts import corrected_cells
from meta_project.stats._frequentist._mvmeta import FloatArray, StudyData
from meta_project.stats._frequentist._smd import hedges_j, hedges_k, pooled_sd
from meta_project.stats._network import PooledNetwork, pooled_network
from meta_project.stats._types import (
    BinaryNetwork,
    BinaryStudy,
    ContinuousNetwork,
    ContinuousStudy,
    ContrastStudy,
    Network,
    NotPooled,
)


@dataclass(frozen=True)
class StudyContrasts:
    """One study's contrasts vs its first Treatment (in network order)."""

    study_id: str
    treatments: tuple[str, ...]
    """The study's Treatments in network order; the first is the base of the contrasts."""
    estimates: FloatArray
    """Each later Treatment vs the first, shape (arms - 1,)."""
    covariance: FloatArray
    """Their within-study covariance, shape (arms - 1, arms - 1)."""

    def data(self, design: FloatArray) -> StudyData:
        return StudyData(self.estimates, self.covariance, design)


@dataclass(frozen=True)
class SetUpNetwork:
    """The poolable part of a network, set up for `mvmeta`."""

    reference: str
    treatments: tuple[str, ...]
    """Reference first, then sorted by id."""
    studies: tuple[StudyContrasts, ...]
    not_pooled: tuple[NotPooled, ...]


def network_setup(network: Network) -> SetUpNetwork:
    """Every poolable study's contrasts on the network's effect measure."""
    match network:
        case BinaryNetwork():
            return _set_up(pooled_network(network), _log_odds_ratios)
        case ContinuousNetwork(measure=measure):
            if measure == "MD":
                return _set_up(pooled_network(network), _mean_differences)
            return _set_up(pooled_network(network), lambda s: _hedges_g(s, network.reference))


def _set_up[S: (BinaryStudy, ContinuousStudy)](
    pooled: PooledNetwork[S | ContrastStudy],
    arm_level: Callable[[S], tuple[FloatArray, FloatArray]],
) -> SetUpNetwork:
    rank = {t: i for i, t in enumerate(pooled.treatments)}
    studies = []
    for study in pooled.studies:
        if isinstance(study, ContrastStudy):
            studies.append(_reported_vs_first(study, rank))
            continue
        ordered = replace(study, arms=tuple(sorted(study.arms, key=lambda a: rank[a.treatment])))
        estimates, covariance = arm_level(ordered)
        treatments = tuple(arm.treatment for arm in ordered.arms)
        studies.append(StudyContrasts(study.study_id, treatments, estimates, covariance))
    return SetUpNetwork(pooled.reference, pooled.treatments, tuple(studies), pooled.not_pooled)


def _reported_vs_first(study: ContrastStudy, rank: dict[str, int]) -> StudyContrasts:
    arms = sorted(independent_arms(study), key=lambda a: rank[a.treatment])
    effects = np.array([arm.effect for arm in arms])
    variances = np.array([arm.variance for arm in arms])
    return StudyContrasts(
        study.study_id,
        tuple(arm.treatment for arm in arms),
        effects[1:] - effects[0],
        np.diag(variances[1:]) + variances[0],
    )


def _log_odds_ratios(study: BinaryStudy) -> tuple[FloatArray, FloatArray]:
    cells = corrected_cells(study)
    log_odds = np.array([math.log(events / non_events) for events, non_events in cells])
    variances = np.array([1 / events + 1 / non_events for events, non_events in cells])
    return log_odds[1:] - log_odds[0], np.diag(variances[1:]) + variances[0]


def _mean_differences(study: ContinuousStudy) -> tuple[FloatArray, FloatArray]:
    means = np.array([arm.mean for arm in study.arms])
    variances = np.array([arm.sd**2 / arm.total for arm in study.arms])
    return means[1:] - means[0], np.diag(variances[1:]) + variances[0]


def _hedges_g(study: ContinuousStudy, reference: str) -> tuple[FloatArray, FloatArray]:
    sds = [arm.sd for arm in study.arms]
    totals: list[float] = [arm.total for arm in study.arms]
    if all(arm.treatment != reference for arm in study.arms):
        sds.append(_augmented_sd(study))
        totals.append(AUGMENT)
    sd, df = pooled_sd(sds, totals)
    means = np.array([arm.mean for arm in study.arms])
    g = hedges_j(df) * (means[1:] - means[0]) / sd
    inverse_totals = np.array([1 / arm.total for arm in study.arms])
    covariance = np.diag(inverse_totals[1:]) + inverse_totals[0] + hedges_k(df) * np.outer(g, g)
    return g, covariance


AUGMENT = 1e-5
"""Participants in the reference arm `network setup` adds to a study without the reference
(its default `augment()` since version 1.4.1)."""


def _augmented_sd(study: ContinuousStudy) -> float:
    """The SD of the near-empty reference arm (n = `AUGMENT`) Stata gives a study without
    the reference, before it converts to the standard format: the arms' n-weighted mean SD
    (`augsd` default). The arm's contrasts cancel in the conversion, but it stays in the
    pooled SD and its degrees of freedom, so it moves Hedges' g slightly."""
    return sum(arm.sd * arm.total for arm in study.arms) / sum(arm.total for arm in study.arms)
