"""The `gemtc` model specification, as arrays the sampler can use (ADR-0002).

R `gemtc` (consistency and node-split models) on arm-level data, with the likelihood and
link that fit the Outcome (ADR-0013, ADR-0019):

    binary, OR:  r[i,k] ~ Binomial(n[i,k], p[i,k]),  logit p[i,k] = mu[i] + delta[i,k]
    MD:          m[i,k] ~ N(mu[i] + delta[i,k], sd[i,k]^2 / n[i,k])                (identity)
    SMD:         m[i,k] ~ N((mu[i] + delta[i,k]) * s[i] / J[i], sd[i,k]^2 / n[i,k])  (smd)

    delta[i,1] = 0
    delta[i,2..] ~ MVN(d[t_i1, t_ik], sd^2 * (1 on the diagonal, 1/2 off it))   (random)
    delta[i,k] = d[t_i1, t_ik]                                                (common)
    mu[i], basic parameters ~ N(0, (15 * om.scale)^2),  sd ~ U(0, om.scale)

For the SMD, s[i] is the SD pooled over study i's arms and J[i] = 1 - 3 / (4 df - 1) with
df = N - arms, so delta is Hedges' g. `om.scale` is gemtc's `guess.scale`: the largest
absolute difference between two arms of one study, in log odds (each arm corrected by
+0.5) or in raw means, also for the SMD. Each arm's contrast with its study's first arm
is a linear function of the parameter vector; `Design` holds those coefficients, so the
consistency and node-split models share one sampler.

One deliberate difference: gemtc puts the N(0, (15 * om.scale)^2) prior on the edges of a
spanning tree, we put it on each Treatment's effect vs the reference. With a prior this
vague the posteriors agree within Monte Carlo error (checked by the Seam 2 fixture; ADR-0013).
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import combinations
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from meta_project.stats._network import PooledNetwork
from meta_project.stats._smd import hedges_j_approximate, pooled_sd
from meta_project.stats._types import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    ContinuousArm,
    ContinuousNetwork,
    ContinuousStudy,
    Network,
)

RE_PRIOR_SD_FACTOR = 15.0

Link = Literal["logit", "identity", "smd"]
"""gemtc's link: `logit` (binomial likelihood) for OR, `identity` (normal) for MD, `smd`
(normal) for SMD."""


def link(network: Network) -> Link:
    match network:
        case BinaryNetwork():
            return "logit"
        case ContinuousNetwork(measure="MD"):
            return "identity"
        case ContinuousNetwork(measure="SMD"):
            return "smd"
    raise AssertionError(f"no gemtc link for {network!r}")


@dataclass(frozen=True)
class BinomialArms:
    """Each arm's `events` of `totals` participants (logit link)."""

    events: NDArray[np.int64]  # (studies, max_arms)
    totals: NDArray[np.int64]  # (studies, max_arms)


@dataclass(frozen=True)
class NormalArms:
    """Each arm's mean and its standard error; the linear predictor of study s is
    multiplied by `multiplier[s]` (1 for the identity link, s_pooled / J for the smd link)."""

    means: NDArray[np.float64]  # (studies, max_arms)
    standard_errors: NDArray[np.float64]  # (studies, max_arms)
    multiplier: NDArray[np.float64]  # (studies,)


@dataclass(frozen=True)
class Design:
    """Arm-level data padded to `max_arms`, plus each arm's contrast coefficients.

    `contrast[s, k] @ theta` is the mean effect of arm k vs arm 0 of study s, on the
    analysis scale (log OR, MD or SMD).
    """

    arms: BinomialArms | NormalArms
    observed: NDArray[np.bool_]  # (studies, max_arms): False for padding
    contrast: NDArray[np.float64]  # (studies, max_arms, parameters)
    parameters: tuple[str, ...]


type GemtcStudy = BinaryStudy | ContinuousStudy


def om_scale[S: (BinaryStudy, ContinuousStudy)](network: PooledNetwork[S]) -> float:
    """gemtc's `guess.scale`: the largest difference between two arms of one study, in
    log odds for binary arms and in raw means for continuous ones (whatever the link)."""
    return max(
        abs(_arm_scale_value(second) - _arm_scale_value(first))
        for study in network.studies
        for first, second in combinations(study.arms, 2)
    )


def consistency_design[S: (BinaryStudy, ContinuousStudy)](
    network: PooledNetwork[S], link: Link
) -> Design:
    """Parameters: each non-reference Treatment's effect vs the reference."""
    parameters = tuple(effect_parameter(t) for t in network.treatments[1:])
    column = {t: i for i, t in enumerate(network.treatments[1:])}

    def coefficients(base: str, arm: str) -> NDArray[np.float64]:
        return _difference(column, len(parameters), base, arm)

    return _design(network.studies, link, parameters, coefficients)


def splittable_comparisons[S: (BinaryStudy, ContinuousStudy)](
    network: PooledNetwork[S],
) -> tuple[tuple[str, str], ...]:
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


def node_split_design[S: (BinaryStudy, ContinuousStudy)](
    network: PooledNetwork[S], link: Link, t1: str, t2: str
) -> Design:
    """gemtc's node-split model for `t2` vs `t1`.

    Studies with both arms are rewritten as gemtc does: a three-arm study keeps only the two
    split arms; a larger one becomes two studies, the split arms and the rest (for the smd
    link, each then pools its SD over its own arms, as gemtc's rewritten data does). Their t2-vs-t1
    contrast gets its own parameter, `direct`; everything else follows consistency
    parameters, which only the indirect evidence then informs.
    """
    others: tuple[str, ...] = network.treatments[1:]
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
    return _design(studies, link, parameters, coefficients)


def re_prior_sd(scale: float) -> float:
    return RE_PRIOR_SD_FACTOR * scale


def effect_parameter(treatment: str) -> str:
    """The name of `treatment`'s effect vs the reference in `Design.parameters`."""
    return f"d[{treatment}]"


def _arm_scale_value(arm: BinaryArm | ContinuousArm) -> float:
    """What gemtc's `guess.scale` differences: corrected log odds, or the raw mean."""
    match arm:
        case BinaryArm():
            return math.log((arm.events + 0.5) / (arm.total - arm.events + 0.5))
        case ContinuousArm():
            return arm.mean


def _difference(column: dict[str, int], size: int, base: str, arm: str) -> NDArray[np.float64]:
    row = np.zeros(size)
    if arm in column:
        row[column[arm]] += 1.0
    if base in column:
        row[column[base]] -= 1.0
    return row


def _design[S: (BinaryStudy, ContinuousStudy)](
    studies: tuple[S, ...],
    link: Link,
    parameters: tuple[str, ...],
    coefficients: Callable[[str, str], NDArray[np.float64]],
) -> Design:
    max_arms = max(len(s.arms) for s in studies)
    shape: tuple[int, int] = (len(studies), max_arms)
    observed = np.zeros(shape, dtype=np.bool_)
    contrast = np.zeros((*shape, len(parameters)))
    for s, study in enumerate(studies):
        base = study.arms[0].treatment
        for k, arm in enumerate(study.arms):
            observed[s, k] = True
            if k > 0:
                contrast[s, k] = coefficients(base, arm.treatment)
    return Design(_arm_data(studies, link, shape), observed, contrast, parameters)


def _arm_data(
    studies: tuple[GemtcStudy, ...], link: Link, shape: tuple[int, int]
) -> BinomialArms | NormalArms:
    """The likelihood's data, padded with harmless values the sampler masks out."""
    if link == "logit":
        return _binomial_arms(_only(BinaryStudy, studies), shape)
    return _normal_arms(_only(ContinuousStudy, studies), shape, standardised=link == "smd")


def _binomial_arms(studies: tuple[BinaryStudy, ...], shape: tuple[int, int]) -> BinomialArms:
    events = np.zeros(shape, dtype=np.int64)
    totals = np.ones(shape, dtype=np.int64)
    for s, study in enumerate(studies):
        for k, arm in enumerate(study.arms):
            events[s, k], totals[s, k] = arm.events, arm.total
    return BinomialArms(events, totals)


def _normal_arms(
    studies: tuple[ContinuousStudy, ...], shape: tuple[int, int], *, standardised: bool
) -> NormalArms:
    """Each arm's mean and its SE, sd / sqrt(n). For the smd link, each study's linear
    predictor is scaled by s_pooled / J, so that delta is Hedges' g (gemtc's `ll.normal.smd`)."""
    means = np.zeros(shape)
    standard_errors = np.ones(shape)
    multiplier = np.ones(shape[0])
    for s, study in enumerate(studies):
        for k, arm in enumerate(study.arms):
            means[s, k], standard_errors[s, k] = arm.mean, arm.sd / math.sqrt(arm.total)
        if standardised:
            sd, df = pooled_sd([a.sd for a in study.arms], [a.total for a in study.arms])
            multiplier[s] = sd / hedges_j_approximate(df)
    return NormalArms(means, standard_errors, multiplier)


def _only[S: (BinaryStudy, ContinuousStudy)](
    kind: type[S], studies: tuple[GemtcStudy, ...]
) -> tuple[S, ...]:
    """`studies`, checked to be all of the kind the link fits."""
    if not all(isinstance(study, kind) for study in studies):
        raise AssertionError(f"this link fits {kind.__name__} data only")
    return tuple(study for study in studies if isinstance(study, kind))


def _split_study[S: (BinaryStudy, ContinuousStudy)](study: S, t1: str, t2: str) -> tuple[S, ...]:
    names = {arm.treatment for arm in study.arms}
    if not {t1, t2} <= names or len(study.arms) == 2:
        return (study,)
    pair = tuple(a for a in study.arms if a.treatment in (t1, t2))
    rest = tuple(a for a in study.arms if a.treatment not in (t1, t2))
    if len(study.arms) == 3:
        return (replace(study, arms=pair),)
    return (
        replace(study, study_id=f"{study.study_id}*", arms=pair),
        replace(study, study_id=f"{study.study_id}**", arms=rest),
    )


def _connected_without(studies: tuple[GemtcStudy, ...], t1: str, t2: str) -> bool:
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
