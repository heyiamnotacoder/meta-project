"""The `gemtc` model specification, as arrays the sampler can use (ADR-0002).

R `gemtc` (consistency and node-split models, binomial likelihood, logit link):

    r[i,k] ~ Binomial(n[i,k], p[i,k]),  logit p[i,k] = mu[i] + delta[i,k],  delta[i,1] = 0
    delta[i,2..] ~ MVN(d[t_i1, t_ik], sd^2 * (1 on the diagonal, 1/2 off it))   (random)
    delta[i,k] = d[t_i1, t_ik]                                                (common)
    mu[i], basic parameters ~ N(0, (15 * om.scale)^2),  sd ~ U(0, om.scale)

`om.scale` is the largest absolute log odds ratio between any two arms of any study,
each arm corrected by +0.5 (`guess.scale`). Each arm's contrast with its study's first arm
is a linear function of the parameter vector; `Design` holds those coefficients, so the
consistency and node-split models share one sampler.

One deliberate difference: gemtc puts the N(0, (15 * om.scale)^2) prior on the edges of a
spanning tree, we put it on each Treatment's effect vs the reference. With a prior this
vague the posteriors agree within Monte Carlo error (checked by the Seam 2 fixture; ADR-0013).
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations

import numpy as np
from numpy.typing import NDArray

from meta_project.stats._network import PooledNetwork
from meta_project.stats._types import BinaryArm, BinaryStudy

RE_PRIOR_SD_FACTOR = 15.0


@dataclass(frozen=True)
class Design:
    """Arm-level data padded to `max_arms`, plus each arm's contrast coefficients.

    `contrast[s, k] @ theta` is the mean log odds ratio of arm k vs arm 0 of study s.
    """

    events: NDArray[np.int64]  # (studies, max_arms)
    totals: NDArray[np.int64]  # (studies, max_arms)
    observed: NDArray[np.bool_]  # (studies, max_arms): False for padding
    contrast: NDArray[np.float64]  # (studies, max_arms, parameters)
    parameters: tuple[str, ...]


def om_scale(network: PooledNetwork[BinaryStudy]) -> float:
    """gemtc's `guess.scale`: the largest |log OR| between two arms of one study."""
    return max(
        abs(_corrected_log_odds(second) - _corrected_log_odds(first))
        for study in network.studies
        for first, second in combinations(study.arms, 2)
    )


def consistency_design(network: PooledNetwork[BinaryStudy]) -> Design:
    """Parameters: each non-reference Treatment's log OR vs the reference."""
    parameters = tuple(effect_parameter(t) for t in network.treatments[1:])
    column = {t: i for i, t in enumerate(network.treatments[1:])}

    def coefficients(base: str, arm: str) -> NDArray[np.float64]:
        return _difference(column, len(parameters), base, arm)

    return _design(network.studies, parameters, coefficients)


def splittable_comparisons(network: PooledNetwork[BinaryStudy]) -> tuple[tuple[str, str], ...]:
    """gemtc's `mtc.nodesplit.comparisons`: pairs with both direct and indirect evidence.

    Direct: some study has both arms. Indirect: the two are still connected once every
    study with both arms is removed. Pairs follow `network.treatments` order.
    """
    order = {t: i for i, t in enumerate(network.treatments)}
    direct = {
        tuple(sorted((a.treatment, b.treatment), key=order.__getitem__))
        for study in network.studies
        for a, b in combinations(study.arms, 2)
    }
    return tuple(
        (t1, t2)
        for t1, t2 in sorted(direct, key=lambda pair: (order[pair[0]], order[pair[1]]))
        if _connected_without(network.studies, t1, t2)
    )


DIRECT = "direct"
"""The name of the node-split model's direct-evidence parameter in `Design.parameters`."""


def node_split_design(network: PooledNetwork[BinaryStudy], t1: str, t2: str) -> Design:
    """gemtc's node-split model for `t2` vs `t1`.

    Studies with both arms are rewritten as gemtc does: a three-arm study keeps only the two
    split arms; a larger one becomes two studies, the split arms and the rest. Their t2-vs-t1
    contrast gets its own parameter, `direct`; everything else follows consistency
    parameters, which only the indirect evidence then informs.
    """
    others = network.treatments[1:]
    column = {t: i for i, t in enumerate(others)}
    direct = len(others)
    parameters = (*(effect_parameter(t) for t in others), DIRECT)

    def coefficients(base: str, arm: str) -> NDArray[np.float64]:
        if {base, arm} == {t1, t2}:
            row = np.zeros(len(parameters))
            row[direct] = 1.0 if (base, arm) == (t1, t2) else -1.0
            return row
        return _difference(column, len(parameters), base, arm)

    studies = tuple(s for study in network.studies for s in _split_study(study, t1, t2))
    return _design(studies, parameters, coefficients)


def re_prior_sd(scale: float) -> float:
    return RE_PRIOR_SD_FACTOR * scale


def effect_parameter(treatment: str) -> str:
    """The name of `treatment`'s log OR vs the reference in `Design.parameters`."""
    return f"d[{treatment}]"


def _corrected_log_odds(arm: BinaryArm) -> float:
    return math.log((arm.events + 0.5) / (arm.total - arm.events + 0.5))


def _difference(column: dict[str, int], size: int, base: str, arm: str) -> NDArray[np.float64]:
    row = np.zeros(size)
    if arm in column:
        row[column[arm]] += 1.0
    if base in column:
        row[column[base]] -= 1.0
    return row


def _design(
    studies: tuple[BinaryStudy, ...],
    parameters: tuple[str, ...],
    coefficients: Callable[[str, str], NDArray[np.float64]],
) -> Design:
    max_arms = max(len(s.arms) for s in studies)
    shape = (len(studies), max_arms)
    events = np.zeros(shape, dtype=np.int64)
    totals = np.ones(shape, dtype=np.int64)
    observed = np.zeros(shape, dtype=np.bool_)
    contrast = np.zeros((*shape, len(parameters)))
    for s, study in enumerate(studies):
        base = study.arms[0].treatment
        for k, arm in enumerate(study.arms):
            events[s, k], totals[s, k], observed[s, k] = arm.events, arm.total, True
            if k > 0:
                contrast[s, k] = coefficients(base, arm.treatment)
    return Design(events, totals, observed, contrast, parameters)


def _split_study(study: BinaryStudy, t1: str, t2: str) -> tuple[BinaryStudy, ...]:
    names = {arm.treatment for arm in study.arms}
    if not {t1, t2} <= names or len(study.arms) == 2:
        return (study,)
    pair = tuple(a for a in study.arms if a.treatment in (t1, t2))
    rest = tuple(a for a in study.arms if a.treatment not in (t1, t2))
    if len(study.arms) == 3:
        return (BinaryStudy(study.study_id, pair),)
    return (BinaryStudy(f"{study.study_id}*", pair), BinaryStudy(f"{study.study_id}**", rest))


def _connected_without(studies: tuple[BinaryStudy, ...], t1: str, t2: str) -> bool:
    neighbours: dict[str, set[str]] = {}
    for study in studies:
        names = {arm.treatment for arm in study.arms}
        if {t1, t2} <= names:
            continue
        for name in names:
            neighbours.setdefault(name, set()).update(names - {name})
    reached, frontier = {t1}, [t1]
    while frontier:
        for nxt in neighbours.get(frontier.pop(), set()) - reached:
            reached.add(nxt)
            frontier.append(nxt)
    return t2 in reached
