"""Reviewing an update: the Conclusion Flip marker (soft) and the inconsistency gate (hard).

`review_update` compares each Outcome's fit before and after an update. It only reads the
engine-neutral `NetworkFit`, so the same rules hold for the frequentist and Bayesian engines.
Most tests describe the fits directly, so each rule is checked on exactly the numbers it reads;
the last test runs the real engine on a network that a new trial makes inconsistent.
"""

from dataclasses import replace

import pytest

from meta_project.reporting import (
    EffectFlip,
    NewGlobalInconsistency,
    NewNodeSplitInconsistency,
    TopRankFlip,
    UpdateReview,
    review_update,
)
from meta_project.stats import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    Comparison,
    FrequentistDiagnostics,
    FrequentistModel,
    GlobalInconsistencyTest,
    LogInterval,
    NetworkFit,
    NodeSplit,
    Ranking,
    RankScore,
    RelativeEffect,
    fit,
)

OUTCOME = "responder"
PLACEBO = "placebo"
ENGINES = ["frequentist", "bayesian"]

Interval = tuple[float, float, float]
"""(log estimate, lower, upper)."""


def _fit(
    vs_placebo: dict[str, Interval],
    *,
    engine: str = "frequentist",
    ranking: tuple[str, ...] | None = None,
    drug_vs_drug: dict[tuple[str, str], Interval] | None = None,
    node_splits: dict[tuple[str, str], float] | None = None,
    global_p: float | None = None,
) -> NetworkFit:
    """A fit with these Treatment-vs-placebo log odds ratios, best first in `ranking`,
    node-split p-values by comparison, and a global test p-value. The two engines' fits
    differ only where the engines do: the ranking method, and no global test (Bayesian)."""
    effects = tuple(
        RelativeEffect(t, est, standard_error=0.1, lower=lo, upper=hi)
        for t, (est, lo, hi) in vs_placebo.items()
    )
    order = ranking or (*vs_placebo, PLACEBO)
    league = tuple(
        Comparison(t, v, est, lo, hi) for (t, v), (est, lo, hi) in (drug_vs_drug or {}).items()
    )
    splits = tuple(
        NodeSplit(t, v, LogInterval(0.0, -1.0, 1.0), LogInterval(0.0, -1.0, 1.0), p)
        for (t, v), p in (node_splits or {}).items()
    )
    bayesian = engine == "bayesian"
    return NetworkFit(
        reference=PLACEBO,
        effects=effects,
        league=league,
        ranking=Ranking(
            method="SUCRA" if bayesian else "P-score",
            scores=tuple(RankScore(t, 1 - i / len(order)) for i, t in enumerate(order)),
        ),
        node_splits=splits,
        tau2=0.0,
        diagnostics=FrequentistDiagnostics(
            q=0.0,
            df=1,
            i2=0.0,
            design_by_treatment=(
                None
                if bayesian or global_p is None
                else GlobalInconsistencyTest(q=1.0, df=1, p_value=global_p)
            ),
        ),
        not_pooled=(),
    )


BENEFIT = (0.6, 0.2, 1.0)
"""Interval entirely above the null (log OR 0)."""
UNCLEAR_BENEFIT = (0.3, -0.1, 0.7)
"""Same direction, but the interval spans the null."""
UNCLEAR_HARM = (-0.1, -0.5, 0.3)
"""Opposite direction, interval spans the null."""
HARM = (-0.6, -1.0, -0.2)


# --- Conclusion Flip (soft: the update publishes, marked pending a human check) ---------


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize(
    ("before", "after", "rules"),
    [
        pytest.param(UNCLEAR_BENEFIT, BENEFIT, {"interval-crossed-null"}, id="becomes-clear"),
        pytest.param(BENEFIT, UNCLEAR_BENEFIT, {"interval-crossed-null"}, id="stops-being-clear"),
        pytest.param(UNCLEAR_BENEFIT, UNCLEAR_HARM, {"direction-reversed"}, id="reverses"),
        pytest.param(
            BENEFIT, HARM, {"interval-crossed-null", "direction-reversed"}, id="benefit-to-harm"
        ),
    ],
)
def test_a_treatment_vs_placebo_change_across_the_null_is_a_conclusion_flip(
    engine: str, before: Interval, after: Interval, rules: set[str]
) -> None:
    old = _fit({"alfadrug": before, "betadrug": (0.4, 0.1, 0.7)}, engine=engine)
    new = _fit({"alfadrug": after, "betadrug": (0.4, 0.1, 0.7)}, engine=engine)
    # Keep the top-ranked Treatment fixed so only the effect rules can fire.
    old, new = _same_top_rank(old, new)

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert review.pending_human_check
    assert not review.held
    assert {(f.rule, f.treatment, f.versus) for f in _effect_flips(review)} == {
        (rule, "alfadrug", PLACEBO) for rule in rules
    }
    [flip, *_] = _effect_flips(review)
    assert flip.outcome_id == OUTCOME
    assert (flip.before.log_estimate, flip.after.log_estimate) == (before[0], after[0])


@pytest.mark.parametrize("engine", ENGINES)
def test_a_new_top_ranked_treatment_is_a_conclusion_flip(engine: str) -> None:
    effects = {"alfadrug": BENEFIT, "betadrug": BENEFIT}
    old = _fit(effects, engine=engine, ranking=("alfadrug", "betadrug", PLACEBO))
    new = _fit(effects, engine=engine, ranking=("betadrug", "alfadrug", PLACEBO))

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert review.pending_human_check
    assert review.conclusion_flips == (TopRankFlip(OUTCOME, before="alfadrug", after="betadrug"),)


@pytest.mark.parametrize("engine", ENGINES)
def test_drug_vs_drug_changes_and_reranking_below_the_top_are_not_flips(engine: str) -> None:
    old = _fit(
        {"alfadrug": BENEFIT, "betadrug": (0.5, 0.1, 0.9), "gammadrug": (0.3, 0.05, 0.55)},
        engine=engine,
        ranking=("alfadrug", "betadrug", "gammadrug", PLACEBO),
        drug_vs_drug={("alfadrug", "betadrug"): (0.1, 0.02, 0.18)},
    )
    new = _fit(
        # Every vs-placebo interval moves, but stays on its side of the null.
        {"alfadrug": (0.7, 0.3, 1.1), "betadrug": (0.2, 0.01, 0.39), "gammadrug": (0.4, 0.1, 0.7)},
        engine=engine,
        ranking=("alfadrug", "gammadrug", "betadrug", PLACEBO),
        # The drug-vs-drug interval now spans the null and its direction reverses.
        drug_vs_drug={("alfadrug", "betadrug"): (-0.05, -0.3, 0.2)},
    )

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert review.conclusion_flips == ()
    assert not review.pending_human_check


def test_an_outcome_fitted_for_the_first_time_has_nothing_to_flip_from() -> None:
    review = review_update({}, {OUTCOME: _fit({"alfadrug": BENEFIT})})

    assert review.conclusion_flips == ()


def test_a_new_treatment_is_compared_only_from_the_next_update_on() -> None:
    old = _fit({"alfadrug": BENEFIT}, ranking=("alfadrug", PLACEBO))
    new = _fit({"alfadrug": BENEFIT, "newdrug": HARM}, ranking=("alfadrug", PLACEBO, "newdrug"))

    assert review_update({OUTCOME: old}, {OUTCOME: new}).conclusion_flips == ()


# --- Inconsistency gate (hard: the whole update is held and an Escalation is raised) ---


@pytest.mark.parametrize("engine", ENGINES)
def test_a_node_split_that_becomes_significant_holds_the_update(engine: str) -> None:
    effects = {"alfadrug": BENEFIT, "betadrug": BENEFIT}
    old = _fit(effects, engine=engine, node_splits={("alfadrug", "betadrug"): 0.30})
    # The engine may name the pair the other way round in the next fit.
    new = _fit(effects, engine=engine, node_splits={("betadrug", "alfadrug"): 0.01})

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert review.held
    [found] = review.new_inconsistency
    assert isinstance(found, NewNodeSplitInconsistency)
    assert (found.outcome_id, found.node_split.p_value, found.previous_p_value) == (
        OUTCOME,
        0.01,
        0.30,
    )


def test_a_significant_node_split_on_a_comparison_that_had_none_holds_the_update() -> None:
    old = _fit({"alfadrug": BENEFIT, "betadrug": BENEFIT})
    new = _fit(
        {"alfadrug": BENEFIT, "betadrug": BENEFIT}, node_splits={("alfadrug", PLACEBO): 0.04}
    )

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert review.held
    [found] = review.new_inconsistency
    assert isinstance(found, NewNodeSplitInconsistency)
    assert found.previous_p_value is None


@pytest.mark.parametrize("before_p", [0.5, None])
def test_a_global_test_that_becomes_significant_holds_the_update(before_p: float | None) -> None:
    effects = {"alfadrug": BENEFIT, "betadrug": BENEFIT}
    old = _fit(effects, global_p=before_p)
    new = _fit(effects, global_p=0.003)

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert review.held
    assert review.new_inconsistency == (
        NewGlobalInconsistency(
            OUTCOME, GlobalInconsistencyTest(q=1.0, df=1, p_value=0.003), previous_p_value=before_p
        ),
    )


def test_inconsistency_that_was_already_there_does_not_hold_the_update_again() -> None:
    effects = {"alfadrug": BENEFIT, "betadrug": BENEFIT}
    old = _fit(effects, node_splits={("alfadrug", "betadrug"): 0.01}, global_p=0.02)
    new = _fit(effects, node_splits={("alfadrug", "betadrug"): 0.03}, global_p=0.04)

    review = review_update({OUTCOME: old}, {OUTCOME: new})

    assert not review.held
    assert review.new_inconsistency == ()


def test_p_values_at_or_above_005_are_not_significant() -> None:
    effects = {"alfadrug": BENEFIT, "betadrug": BENEFIT}
    new = _fit(effects, node_splits={("alfadrug", "betadrug"): 0.05}, global_p=0.05)

    assert not review_update({OUTCOME: _fit(effects)}, {OUTCOME: new}).held


def test_an_outcome_fitted_for_the_first_time_with_inconsistency_holds_the_update() -> None:
    new = _fit({"alfadrug": BENEFIT}, node_splits={("alfadrug", PLACEBO): 0.001})

    assert review_update({}, {OUTCOME: new}).held


def test_a_trial_that_contradicts_the_network_holds_the_update_on_the_real_engine() -> None:
    # A consistent triangle: alfadrug beats placebo, betadrug beats placebo by about as much,
    # and alfadrug vs betadrug head-to-head is about even.
    def arms(*arms: tuple[str, int, int]) -> tuple[BinaryArm, ...]:
        return tuple(BinaryArm(t, e, n) for t, e, n in arms)

    consistent = BinaryNetwork(
        reference=PLACEBO,
        better="higher",
        studies=(
            BinaryStudy("a1", arms((PLACEBO, 20, 100), ("alfadrug", 40, 100))),
            BinaryStudy("a2", arms((PLACEBO, 22, 100), ("alfadrug", 41, 100))),
            BinaryStudy("b1", arms((PLACEBO, 21, 100), ("betadrug", 39, 100))),
            BinaryStudy("b2", arms((PLACEBO, 19, 100), ("betadrug", 40, 100))),
            BinaryStudy("ab1", arms(("alfadrug", 40, 100), ("betadrug", 41, 100))),
        ),
    )
    # A large new head-to-head trial in which betadrug is far better than alfadrug.
    contradicted = replace(
        consistent,
        studies=(
            *consistent.studies,
            BinaryStudy("ab2", arms(("alfadrug", 20, 300), ("betadrug", 150, 300))),
        ),
    )
    model = FrequentistModel(effects="common")

    review = review_update({OUTCOME: fit(consistent, model)}, {OUTCOME: fit(contradicted, model)})

    assert review.held
    kinds = {type(i) for i in review.new_inconsistency}
    assert NewNodeSplitInconsistency in kinds
    assert NewGlobalInconsistency in kinds


# --- helpers ---------------------------------------------------------------------------


def _effect_flips(review: UpdateReview) -> list[EffectFlip]:
    return sorted(
        (f for f in review.conclusion_flips if isinstance(f, EffectFlip)),
        key=lambda f: (f.treatment, f.rule),
    )


def _same_top_rank(old: NetworkFit, new: NetworkFit) -> tuple[NetworkFit, NetworkFit]:
    return old, replace(new, ranking=old.ranking)
