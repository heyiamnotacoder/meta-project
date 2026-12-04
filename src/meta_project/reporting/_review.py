"""Reviewing an update before it publishes (spec #1, "Decision rules"; ticket #18).

Two rules compare each Outcome's fit before and after an update:

- **Conclusion Flip** (soft): a Treatment-vs-placebo interval moves across the null, a
  Treatment-vs-placebo effect reverses direction, or the top-ranked Treatment changes. The
  update still publishes, marked as pending a human check.
- **New inconsistency** (hard): a node-split, or the global design-by-treatment test, becomes
  significant (p < 0.05). The whole update is held and an Escalation is raised.

Placebo is the reference Treatment of the network after the update. A Treatment new to an
Outcome is compared with placebo from the next update on, but it can still take the top rank.
The rules follow the spec literally: a point estimate that moves from just above to just below
the null reverses direction even when both intervals are wide, and the top-ranked Treatment is
the first in the engine's ranking.

Only the engine-neutral parts of `NetworkFit` are read, plus the global test where an engine
has one, so both engines are reviewed alike.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, assert_never

from meta_project.stats import (
    FrequentistDiagnostics,
    GlobalInconsistencyTest,
    LogInterval,
    NetworkFit,
    NodeSplit,
)

SIGNIFICANCE = 0.05
"""A consistency test with p below this is significant inconsistency."""

EffectFlipRule = Literal["interval-crossed-null", "direction-reversed"]


@dataclass(frozen=True)
class EffectFlip:
    """A Treatment-vs-placebo effect whose conclusion changed. On the log scale."""

    outcome_id: str
    rule: EffectFlipRule
    treatment: str
    versus: str
    """Placebo: the network's reference Treatment."""
    before: LogInterval
    after: LogInterval


@dataclass(frozen=True)
class TopRankFlip:
    """The top-ranked Treatment of an Outcome changed."""

    outcome_id: str
    before: str
    after: str


ConclusionFlip = EffectFlip | TopRankFlip


@dataclass(frozen=True)
class NewNodeSplitInconsistency:
    """Direct and indirect evidence on one comparison now disagree significantly."""

    outcome_id: str
    node_split: NodeSplit
    previous_p_value: float | None
    """None when the comparison had no node-split before the update."""


@dataclass(frozen=True)
class NewGlobalInconsistency:
    """The network's designs now disagree significantly beyond heterogeneity."""

    outcome_id: str
    test: GlobalInconsistencyTest
    previous_p_value: float | None
    """None when the network had no global test before the update."""


NewInconsistency = NewNodeSplitInconsistency | NewGlobalInconsistency


@dataclass(frozen=True)
class UpdateReview:
    conclusion_flips: tuple[ConclusionFlip, ...]
    new_inconsistency: tuple[NewInconsistency, ...]

    @property
    def held(self) -> bool:
        """The whole update must be held and an Escalation raised."""
        return bool(self.new_inconsistency)

    @property
    def pending_human_check(self) -> bool:
        """The update publishes, marked as a Conclusion Flip pending a human check."""
        return bool(self.conclusion_flips)


def review_update(
    before: Mapping[str, NetworkFit],
    after: Mapping[str, NetworkFit],
    accepted: Mapping[str, NetworkFit] | None = None,
) -> UpdateReview:
    """Review an update from each Outcome's fit before and after it, keyed by Outcome id.

    `accepted` is each Outcome's fit with only the studies the Maintainer has already let
    in despite the inconsistency they bring; inconsistency significant there is not new.
    An Outcome fitted for the first time has nothing to flip from, and any significant
    inconsistency in it is new.
    """
    flips: list[ConclusionFlip] = []
    inconsistency: list[NewInconsistency] = []
    for outcome_id, new in after.items():
        old = before.get(outcome_id)
        if old is not None:
            flips.extend(_conclusion_flips(outcome_id, old, new))
        also_known = None if accepted is None else accepted.get(outcome_id)
        inconsistency.extend(_new_inconsistency(outcome_id, old, also_known, new))
    return UpdateReview(tuple(flips), tuple(inconsistency))


def _conclusion_flips(outcome_id: str, old: NetworkFit, new: NetworkFit) -> list[ConclusionFlip]:
    flips: list[ConclusionFlip] = []
    placebo = new.reference
    previous = _vs(old, placebo)
    for treatment, after in _vs(new, placebo).items():
        if (before := previous.get(treatment)) is None:
            continue  # A new Treatment: compared from the next update on.
        for rule in _effect_rules(before, after):
            flips.append(EffectFlip(outcome_id, rule, treatment, placebo, before, after))
    old_top, new_top = _top_ranked(old), _top_ranked(new)
    if old_top is not None and new_top is not None and old_top != new_top:
        flips.append(TopRankFlip(outcome_id, before=old_top, after=new_top))
    return flips


def _vs(fit: NetworkFit, versus: str) -> dict[str, LogInterval]:
    """Each pooled Treatment vs `versus`, read from the league table so that it does not
    matter which Treatment the engine used as its reference."""
    return {
        c.treatment: LogInterval(c.log_estimate, c.lower, c.upper)
        for c in fit.league
        if c.versus == versus
    }


def _effect_rules(before: LogInterval, after: LogInterval) -> list[EffectFlipRule]:
    rules: list[EffectFlipRule] = []
    if _side_of_null(before) != _side_of_null(after):
        rules.append("interval-crossed-null")
    if before.log_estimate * after.log_estimate < 0:
        rules.append("direction-reversed")
    return rules


def _side_of_null(interval: LogInterval) -> Literal["above", "below", "spans"]:
    """Where the interval lies relative to the null (log ratio 0). Touching it spans it."""
    if interval.lower > 0:
        return "above"
    if interval.upper < 0:
        return "below"
    return "spans"


def _top_ranked(fit: NetworkFit) -> str | None:
    scores = fit.ranking.scores
    return scores[0].treatment if scores else None


def _new_inconsistency(
    outcome_id: str, old: NetworkFit | None, accepted: NetworkFit | None, new: NetworkFit
) -> list[NewInconsistency]:
    """Significant now, and neither before the update nor in what the Maintainer accepted."""
    known = [fit for fit in (old, accepted) if fit is not None]
    found: list[NewInconsistency] = []
    for split in new.node_splits:
        earlier = [_split_p_value(fit, split) for fit in known]
        if _significant(split.p_value) and not any(_significant(p) for p in earlier):
            was = None if old is None else _split_p_value(old, split)
            found.append(NewNodeSplitInconsistency(outcome_id, split, previous_p_value=was))
    test = _global_test(new)
    earlier_global = [_global_p_value(fit) for fit in known]
    if (
        test is not None
        and _significant(test.p_value)
        and not any(_significant(p) for p in earlier_global)
    ):
        was = None if old is None else _global_p_value(old)
        found.append(NewGlobalInconsistency(outcome_id, test, previous_p_value=was))
    return found


def _split_p_value(fit: NetworkFit, split: NodeSplit) -> float | None:
    """The p-value of the same comparison's node-split in `fit`, if it has one."""
    pair = _pair(split)
    return next((s.p_value for s in fit.node_splits if _pair(s) == pair), None)


def _global_p_value(fit: NetworkFit) -> float | None:
    test = _global_test(fit)
    return None if test is None else test.p_value


def _pair(split: NodeSplit) -> frozenset[str]:
    """A comparison regardless of which way round the engine names it."""
    return frozenset((split.treatment, split.versus))


def _significant(p_value: float | None) -> bool:
    return p_value is not None and p_value < SIGNIFICANCE


def _global_test(fit: NetworkFit) -> GlobalInconsistencyTest | None:
    """The engine's global inconsistency test, if it has one. A new engine's diagnostics
    must be added here (the type checker enforces it)."""
    diagnostics = fit.diagnostics
    if isinstance(diagnostics, FrequentistDiagnostics):
        return diagnostics.design_by_treatment
    assert_never(diagnostics)
