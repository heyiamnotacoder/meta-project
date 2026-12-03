"""Reviewing an update before it publishes (spec #1, "Decision rules"; ticket #18).

Two rules compare each Outcome's fit before and after an update:

- **Conclusion Flip** (soft): a Treatment-vs-placebo interval moves across the null, a
  Treatment-vs-placebo effect reverses direction, or the top-ranked Treatment changes. The
  update still publishes, marked as pending a human check.
- **New inconsistency** (hard): a node-split, or the global design-by-treatment test, becomes
  significant (p < 0.05). The whole update is held and an Escalation is raised.

Placebo is each network's reference Treatment. Only the engine-neutral parts of `NetworkFit`
are read, plus the global test where an engine has one, so both engines are reviewed alike.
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
    before: Mapping[str, NetworkFit], after: Mapping[str, NetworkFit]
) -> UpdateReview:
    """Review an update from each Outcome's fit before and after it, keyed by Outcome id.

    An Outcome fitted for the first time has nothing to flip from, and any significant
    inconsistency in it is new.
    """
    flips: list[ConclusionFlip] = []
    inconsistency: list[NewInconsistency] = []
    for outcome_id, new in after.items():
        old = before.get(outcome_id)
        if old is not None:
            flips.extend(_conclusion_flips(outcome_id, old, new))
        inconsistency.extend(_new_inconsistency(outcome_id, old, new))
    return UpdateReview(tuple(flips), tuple(inconsistency))


def _conclusion_flips(outcome_id: str, old: NetworkFit, new: NetworkFit) -> list[ConclusionFlip]:
    if old.reference != new.reference:
        raise ValueError(
            f"{outcome_id}: the reference changed from {old.reference} to {new.reference}"
        )
    flips: list[ConclusionFlip] = []
    previous = {e.treatment: e for e in old.effects}
    for effect in new.effects:
        if (was := previous.get(effect.treatment)) is None:
            continue  # A new Treatment: compared from the next update on.
        before = LogInterval(was.log_estimate, was.lower, was.upper)
        after = LogInterval(effect.log_estimate, effect.lower, effect.upper)
        for rule in _effect_rules(before, after):
            flips.append(
                EffectFlip(outcome_id, rule, effect.treatment, new.reference, before, after)
            )
    old_top, new_top = _top_ranked(old), _top_ranked(new)
    if old_top is not None and new_top is not None and old_top != new_top:
        flips.append(TopRankFlip(outcome_id, before=old_top, after=new_top))
    return flips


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
    outcome_id: str, old: NetworkFit | None, new: NetworkFit
) -> list[NewInconsistency]:
    found: list[NewInconsistency] = []
    previous = {} if old is None else {_pair(s): s.p_value for s in old.node_splits}
    for split in new.node_splits:
        was = previous.get(_pair(split))
        if _significant(split.p_value) and not _significant(was):
            found.append(NewNodeSplitInconsistency(outcome_id, split, previous_p_value=was))
    test = _global_test(new)
    was_global = None if old is None or (t := _global_test(old)) is None else t.p_value
    if test is not None and _significant(test.p_value) and not _significant(was_global):
        found.append(NewGlobalInconsistency(outcome_id, test, previous_p_value=was_global))
    return found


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
