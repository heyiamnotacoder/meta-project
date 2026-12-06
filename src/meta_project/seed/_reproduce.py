"""Seed Reproduction: compare our fits of the loaded Seed data with the Seed's published
pooled estimates (#9)."""

import math
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project import stats
from meta_project.evidence import (
    LivingMetaAnalysisDefinition,
    OutcomeReproduction,
    PublishedEstimate,
    ReproducedEstimate,
    ReproducedRank,
    SeedReproduction,
)
from meta_project.seed._load import dataset

TOLERANCE = (
    "Each estimate and 95% CI bound within 0.01 of the Seed's, on the ratio scale. Where the "
    "Seed printed fewer than two decimals (35.9), within one unit of the last printed digit. "
    "The Seed did not publish I² or the between-trial variance, so they are not compared."
)
"""For a frequentist Seed."""

BAYESIAN_TOLERANCE = (
    "Each posterior median and 95% credible interval bound within the rounding of the "
    "Seed's printed value, widened by 0.02 on the log scale for odds ratios (on the "
    "outcome's scale for mean differences), or by twice our Monte Carlo error where that is "
    "larger. Each SUCRA within 3 percentage points of the Seed's."
)
"""For a Bayesian Seed (spec #1): two MCMC runs differ by Monte Carlo error alone."""

_LOG_TOLERANCE = 0.02
_SUCRA_TOLERANCE = 0.03


def matches(printed: str, ours: float) -> bool:
    """Whether `ours` reproduces a number a frequentist Seed printed as `printed`."""
    decimals = len(printed.partition(".")[2])
    allowed = max(0.01, 10.0**-decimals) + 1e-9
    return abs(ours - float(printed)) <= allowed


def bayesian_matches(printed: str, ours: float, mcse: float, *, ratio: bool) -> bool:
    """Whether `ours` reproduces a number a Bayesian Seed printed as `printed`: it lies in
    the interval that rounds to `printed`, widened by 0.02 or twice `mcse`, whichever is
    larger. For a ratio the interval is widened on the log scale, where `mcse` is."""
    half = 0.5 * 10.0 ** -len(printed.partition(".")[2])
    low, high = float(printed) - half, float(printed) + half
    allowed = max(_LOG_TOLERANCE, 2 * mcse) + 1e-9
    if not ratio:
        return low - allowed <= ours <= high + allowed
    if ours <= 0:
        return False
    # A bound printed as 0.0 is any small positive ratio: there is no lower limit.
    above_low = low <= 0 or math.log(ours) >= math.log(low) - allowed
    return above_low and math.log(ours) <= math.log(high) + allowed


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
    published = found.published(seed_sources / found.folder, definition)
    bayesian = definition.framework == "bayesian"
    outcomes = []
    for outcome in definition.outcomes:
        seed = published[outcome.id]
        compare = _Comparison(fits[outcome.id], bayesian, ratio=outcome.effect_measure == "OR")
        outcomes.append(
            OutcomeReproduction(
                outcome=outcome.id,
                source=_source(seed.source, found.folder),
                estimates=tuple(compare.estimate(e) for e in seed.estimates),
                trace=found.traces.get(outcome.id),
                ranks=tuple(compare.rank(t, p) for t, p in seed.sucra.items()),
                not_published=seed.not_published,
            )
        )
    return SeedReproduction(
        run_on=run_on,
        tolerance=BAYESIAN_TOLERANCE if bayesian else TOLERANCE,
        outcomes=tuple(outcomes),
    )


def _source(source: str, folder: str) -> str:
    return source if "://" in source else f"seed-sources/{folder}/{source}"


class _Comparison:
    """Our fit of one Outcome, compared number by number with what the Seed printed."""

    def __init__(self, fit: stats.NetworkFit | None, bayesian: bool, *, ratio: bool) -> None:
        self._effects = {e.treatment: e for e in fit.effects} if fit else {}
        self._scores = {s.treatment: s.score for s in fit.ranking.scores} if fit else {}
        diagnostics = fit.diagnostics if fit else None
        self._mcse = (
            {m.treatment: m for m in diagnostics.monte_carlo_error}
            if isinstance(diagnostics, stats.BayesianDiagnostics)
            else {}
        )
        self._bayesian = bayesian
        self._ratio = ratio

    def estimate(self, published: PublishedEstimate) -> ReproducedEstimate:
        ours = self._effects.get(published.treatment)
        if ours is None:
            return ReproducedEstimate(published, None, None, None, matches=False)
        estimate, lower, upper = (
            math.exp(v) if self._ratio else v for v in (ours.estimate, ours.lower, ours.upper)
        )
        values = (estimate, lower, upper)
        printed = (published.estimate, published.lower, published.upper)
        if self._bayesian:
            mcse = self._mcse.get(published.treatment)
            errors = (mcse.estimate, mcse.lower, mcse.upper) if mcse else (0.0, 0.0, 0.0)
            matched = all(
                bayesian_matches(p, v, e, ratio=self._ratio)
                for p, v, e in zip(printed, values, errors, strict=True)
            )
        else:
            matched = all(matches(p, v) for p, v in zip(printed, values, strict=True))
        return ReproducedEstimate(published, estimate, lower, upper, matches=matched)

    def rank(self, treatment: str, printed: str) -> ReproducedRank:
        ours = self._scores.get(treatment)
        matched = ours is not None and sucra_matches(printed, ours)
        return ReproducedRank(treatment, printed, ours, matched)
