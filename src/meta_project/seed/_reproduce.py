"""Seed Reproduction: compare our fits of the loaded Seed data with the Seed's published
pooled estimates (#9)."""

import math
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project import stats
from meta_project.evidence import (
    EffectMeasure,
    EvidenceError,
    LivingMetaAnalysisDefinition,
    Outcome,
    OutcomeReproduction,
    PublishedEstimate,
    ReproducedEstimate,
    ReproducedRank,
    SeedReproduction,
)
from meta_project.reporting import shown
from meta_project.seed._load import dataset
from meta_project.seed._types import NotPublished

TOLERANCE = (
    "Each estimate and 95% CI bound within 0.01 of the Seed's: odds ratios on the ratio "
    "scale, standardised mean differences as they are. Where the "
    "Seed printed fewer than two decimals (35.9), within one unit of the last printed digit. "
    "The Seed did not publish I² or the between-trial variance, so they are not compared."
)
"""For a frequentist Seed."""

BAYESIAN_TOLERANCE = (
    "Each odds ratio's posterior median and 95% credible interval bound within 0.02 on the "
    "log scale of the values that round to the Seed's printed one, or within twice our Monte "
    "Carlo error where that is larger. Each mean difference's within twice our Monte Carlo "
    "error of the values that round to the Seed's printed one. Each SUCRA within 3 "
    "percentage points of the Seed's."
)
"""For a Bayesian Seed (spec #1): two MCMC runs differ by Monte Carlo error alone. The
Seed prints to one decimal, so its own rounding is allowed for on top. Spec #1 gives 0.02
on the log-OR scale; for mean differences, whose scale is the instrument's, it is the
twice-the-MCSE half alone."""

_LOG_TOLERANCE = 0.02
_SUCRA_TOLERANCE = 0.03


def matches(printed: str, ours: float) -> bool:
    """Whether `ours` reproduces a number a frequentist Seed printed as `printed`."""
    decimals = len(printed.partition(".")[2])
    allowed = max(0.01, 10.0**-decimals) + 1e-9
    return abs(ours - float(printed)) <= allowed


def bayesian_matches(printed: str, ours: float, mcse: float, measure: EffectMeasure) -> bool:
    """Whether `ours` reproduces a number a Bayesian Seed printed as `printed`: on the
    analysis scale, where `mcse` is, it lies within twice `mcse` of the interval that
    rounds to `printed`, or for an odds ratio within 0.02 on the log scale if larger."""
    half = 0.5 * 10.0 ** -len(printed.partition(".")[2])
    low, high = float(printed) - half, float(printed) + half
    match measure:
        case "OR":
            if ours <= 0:
                return False
            allowed = max(_LOG_TOLERANCE, 2 * mcse) + 1e-9
            # A bound printed as 0.0 is any small positive ratio: there is no lower limit.
            above_low = low <= 0 or math.log(ours) >= math.log(low) - allowed
            return above_low and math.log(ours) <= math.log(high) + allowed
        case "MD":
            allowed = 2 * mcse + 1e-9
            return low - allowed <= ours <= high + allowed
        case _:
            raise EvidenceError(f"no Bayesian Seed Reproduction tolerance for {measure}")


def sucra_matches(printed: str, ours: float) -> bool:
    """Whether our SUCRA is within 3 percentage points of the Seed's printed one."""
    return abs(ours - float(printed)) <= _SUCRA_TOLERANCE + 1e-9


def reproduce(
    definition: LivingMetaAnalysisDefinition,
    fits: Mapping[str, stats.NetworkFit | None],
    seed_sources: Path,
    run_on: date,
) -> SeedReproduction:
    """`fits` is our fit of each Outcome, from the loaded Seed data and the definition's
    model; None where nothing could be pooled. The tolerance follows the definition's
    framework: a Bayesian fit is judged allowing for its Monte Carlo error."""
    found = dataset(definition)
    published = found.published(found.checked_folder(seed_sources), definition)
    tolerance = _BayesianComparison if definition.framework == "bayesian" else _Comparison
    outcomes = []
    for outcome in definition.outcomes:
        seed = published[outcome.id]
        if isinstance(seed, NotPublished):
            outcomes.append(
                OutcomeReproduction(
                    outcome.id, seed.source, estimates=(), not_published=seed.statement
                )
            )
            continue
        compare = tolerance(outcome, fits[outcome.id])
        outcomes.append(
            OutcomeReproduction(
                outcome=outcome.id,
                source=f"seed-sources/{found.folder}/{seed.source}",
                estimates=tuple(compare.estimate(e) for e in seed.estimates),
                trace=found.traces.get(outcome.id),
                ranks=tuple(compare.rank(t, p) for t, p in seed.sucra.items()),
            )
        )
    return SeedReproduction(run_on=run_on, tolerance=tolerance.text, outcomes=tuple(outcomes))


class _Comparison:
    """Our fit of one Outcome, compared number by number with what a frequentist Seed
    printed."""

    text = TOLERANCE

    def __init__(self, outcome: Outcome, fit: stats.NetworkFit | None) -> None:
        self._measure = outcome.effect_measure
        self._effects = {e.treatment: e for e in fit.effects} if fit else {}
        self._ranking = fit.ranking if fit else None

    def estimate(self, published: PublishedEstimate) -> ReproducedEstimate:
        ours = self._effects.get(published.treatment)
        if ours is None:
            return ReproducedEstimate(published, None, None, None, matches=False)
        # On the scale the Seed printed: odds ratios, mean differences as they are.
        estimate, lower, upper = (
            shown(self._measure, v) for v in (ours.estimate, ours.lower, ours.upper)
        )
        matched = self._matches(published, (estimate, lower, upper))
        return ReproducedEstimate(published, estimate, lower, upper, matches=matched)

    def _matches(self, published: PublishedEstimate, ours: tuple[float, float, float]) -> bool:
        """Whether our estimate and both bounds reproduce the printed ones."""
        printed = (published.estimate, published.lower, published.upper)
        return all(matches(p, v) for p, v in zip(printed, ours, strict=True))

    def rank(self, treatment: str, printed: str) -> ReproducedRank:
        if self._ranking is None:
            return ReproducedRank(treatment, printed, None, matches=False)
        if self._ranking.method != "SUCRA":
            raise EvidenceError(
                f"the Seed printed SUCRAs, and our fit ranks by {self._ranking.method}"
            )
        ours = next((s.score for s in self._ranking.scores if s.treatment == treatment), None)
        matched = ours is not None and sucra_matches(printed, ours)
        return ReproducedRank(treatment, printed, ours, matched)


class _BayesianComparison(_Comparison):
    """As `_Comparison`, allowing for our Monte Carlo error."""

    text = BAYESIAN_TOLERANCE

    def __init__(self, outcome: Outcome, fit: stats.NetworkFit | None) -> None:
        super().__init__(outcome, fit)
        if outcome.effect_measure not in ("OR", "MD"):
            raise EvidenceError(
                f"{outcome.id}: no Bayesian Seed Reproduction tolerance for "
                f"{outcome.effect_measure}"
            )
        self._mcse: dict[str, tuple[float, float, float]] = {}
        if fit is not None:
            if not isinstance(fit.diagnostics, stats.BayesianDiagnostics):
                raise EvidenceError(f"{outcome.id}: a Bayesian Seed needs a Bayesian fit")
            self._mcse = {
                m.treatment: (m.estimate, m.lower, m.upper)
                for m in fit.diagnostics.monte_carlo_error
            }

    def _matches(self, published: PublishedEstimate, ours: tuple[float, float, float]) -> bool:
        errors = self._mcse.get(published.treatment)
        if errors is None:
            raise EvidenceError(f"no Monte Carlo error for {published.treatment}")
        printed = (published.estimate, published.lower, published.upper)
        return all(
            bayesian_matches(p, v, e, self._measure)
            for p, v, e in zip(printed, ours, errors, strict=True)
        )
