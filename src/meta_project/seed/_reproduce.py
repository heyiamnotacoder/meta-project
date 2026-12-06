"""Seed Reproduction: compare our fits of the loaded Seed data with the Seed's published
pooled estimates (#9)."""

from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project import stats
from meta_project.evidence import (
    EffectMeasure,
    LivingMetaAnalysisDefinition,
    OutcomeReproduction,
    PublishedEstimate,
    ReproducedEstimate,
    SeedReproduction,
)
from meta_project.reporting import shown
from meta_project.seed._load import dataset

TOLERANCE = (
    "Each estimate and 95% CI bound within 0.01 of the Seed's: odds ratios on the ratio "
    "scale, standardised mean differences as they are. Where the "
    "Seed printed fewer than two decimals (35.9), within one unit of the last printed digit. "
    "The Seed did not publish I² or the between-trial variance, so they are not compared."
)


def matches(printed: str, ours: float) -> bool:
    """Whether `ours` reproduces a number the Seed printed as `printed`."""
    decimals = len(printed.partition(".")[2])
    allowed = max(0.01, 10.0**-decimals) + 1e-9
    return abs(ours - float(printed)) <= allowed


def reproduce(
    definition: LivingMetaAnalysisDefinition,
    fits: Mapping[str, stats.NetworkFit | None],
    seed_sources: Path,
    run_on: date,
) -> SeedReproduction:
    """`fits` is our fit of each Outcome, from the loaded Seed data and the definition's
    model; None where nothing could be pooled."""
    found = dataset(definition)
    published = found.published(found.checked_folder(seed_sources), definition)
    return SeedReproduction(
        run_on=run_on,
        tolerance=TOLERANCE,
        outcomes=tuple(
            OutcomeReproduction(
                outcome=outcome.id,
                source=f"seed-sources/{found.folder}/{published[outcome.id].source}",
                estimates=tuple(
                    _compare(estimate, fits[outcome.id], outcome.effect_measure)
                    for estimate in published[outcome.id].estimates
                ),
                trace=found.traces.get(outcome.id),
            )
            for outcome in definition.outcomes
        ),
    )


def _compare(
    published: PublishedEstimate, fit: stats.NetworkFit | None, measure: EffectMeasure
) -> ReproducedEstimate:
    """Ours on the scale the Seed printed (`measure`'s)."""
    ours = next(
        (e for e in fit.effects if e.treatment == published.treatment) if fit else iter(()),
        None,
    )
    if ours is None:
        return ReproducedEstimate(published, None, None, None, matches=False)
    values = (
        shown(measure, ours.estimate),
        shown(measure, ours.lower),
        shown(measure, ours.upper),
    )
    printed = (published.estimate, published.lower, published.upper)
    return ReproducedEstimate(
        published,
        *values,
        matches=all(matches(p, v) for p, v in zip(printed, values, strict=True)),
    )
