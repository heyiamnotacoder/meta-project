"""Which studies of a network can be pooled. Shared by every engine (ADR-0002).

A study that cannot be pooled is reported with its reason, never silently dropped
(spec #1, stories 12 and 50): a trial that doesn't connect to the reference stays an
Included Study but contributes nothing until a linking trial arrives.
"""

from collections.abc import Callable
from dataclasses import dataclass

from meta_project.stats._types import (
    BinaryNetwork,
    BinaryStudy,
    NoConnectedEvidenceError,
    NotPooled,
    NotPooledReason,
    UnsupportedNetworkError,
)

StudyRule = Callable[[BinaryStudy], NotPooledReason | None]
"""An engine's own reason to leave a study out, or None to keep it."""


@dataclass(frozen=True)
class PooledNetwork:
    """The part of a network an engine fits: the reference's connected component."""

    reference: str
    treatments: tuple[str, ...]
    """Reference first, then sorted by id."""
    studies: tuple[BinaryStudy, ...]
    not_pooled: tuple[NotPooled, ...]
    """In input order."""


def pooled_network(network: BinaryNetwork, engine_rule: StudyRule | None = None) -> PooledNetwork:
    """Keep the studies an engine can pool, or raise `UnsupportedNetworkError`
    (`NoConnectedEvidenceError` when no poolable study includes the reference).

    Applied in order: at least two arms, then `engine_rule`, then connection to the
    reference through the remaining studies.
    """
    reasons: dict[str, NotPooledReason] = {}
    candidates: list[BinaryStudy] = []
    for study in network.studies:
        _check_distinct_treatments(study)
        reason = _fewer_than_two_arms(study) or (engine_rule(study) if engine_rule else None)
        if reason is None:
            candidates.append(study)
        else:
            reasons[study.study_id] = reason

    reached = _reachable(network.reference, candidates)
    pooled = []
    for study in candidates:
        if study.arms[0].treatment in reached:
            pooled.append(study)
        else:
            reasons[study.study_id] = "not-connected"
    not_pooled = tuple(
        NotPooled(s.study_id, reasons[s.study_id]) for s in network.studies if s.study_id in reasons
    )
    if not pooled:
        raise NoConnectedEvidenceError(
            f"no poolable study includes the reference Treatment {network.reference!r}",
            not_pooled,
        )

    return PooledNetwork(
        reference=network.reference,
        treatments=(network.reference, *sorted(reached - {network.reference})),
        studies=tuple(pooled),
        not_pooled=not_pooled,
    )


def _check_distinct_treatments(study: BinaryStudy) -> None:
    treatments = [arm.treatment for arm in study.arms]
    if len(set(treatments)) != len(treatments):
        raise UnsupportedNetworkError(
            f"{study.study_id}: two arms share a Treatment; combine them before fitting"
        )


def _fewer_than_two_arms(study: BinaryStudy) -> NotPooledReason | None:
    return "fewer-than-two-arms" if len(study.arms) < 2 else None


def _reachable(reference: str, studies: list[BinaryStudy]) -> set[str]:
    neighbours: dict[str, set[str]] = {}
    for study in studies:
        names = {arm.treatment for arm in study.arms}
        for name in names:
            neighbours.setdefault(name, set()).update(names - {name})
    reached, frontier = {reference}, [reference]
    while frontier:
        for nxt in neighbours.get(frontier.pop(), set()) - reached:
            reached.add(nxt)
            frontier.append(nxt)
    return reached
