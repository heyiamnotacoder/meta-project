"""Seam 2 of the Benchmark: each NMA engine scored against saved reference outputs.

A suite is one reference program (R `netmeta`, R `gemtc`, Stata REML) and the engine that
must match it. Each fixture is fitted with our engine, every quantity the reference
reports is compared, and the largest difference is scored against the spec's tolerance.
An engine still being built is a `PendingSuite` naming its ticket, so the report shows
the gap instead of hiding it; the ticket swaps in a real suite.
"""

import json
import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from meta_project import stats
from meta_project.benchmark._paths import REPO_ROOT

SuiteStatus = Literal["ran", "pending"]
Values = Mapping[tuple[str, ...], tuple[float, ...]]
"""Compared values keyed by what they belong to, such as (treatment, versus)."""

TOLERANCE = 0.01
"""Spec #1, Seed Reproduction (frequentist): estimates and interval bounds within ±0.01 on
the ratio scale. Used for every other netmeta quantity too, as the Seam 2 tests do."""
I2_TOLERANCE = 0.02
"""Spec #1: I² within ±2 percentage points."""


@dataclass(frozen=True)
class Check:
    """One quantity compared with the reference: the largest difference over `compared`
    values. A value the reference has and we lack (or the reverse) counts as infinite."""

    quantity: str
    compared: int
    max_difference: float
    tolerance: float

    @property
    def passed(self) -> bool:
        return self.max_difference <= self.tolerance


@dataclass(frozen=True)
class CaseResult:
    """One fixture fitted with one model."""

    name: str
    checks: tuple[Check, ...]

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)


@dataclass(frozen=True)
class SuiteResult:
    reference: str
    """The reference program, such as `R netmeta`."""
    engine: str
    """Our engine that must match it."""
    status: SuiteStatus
    cases: tuple[CaseResult, ...] = ()
    reference_version: str | None = None
    """As recorded in the fixtures, such as `R 4.3.3, netmeta 3.7.0`."""
    awaiting: str | None = None
    """For a pending suite, the ticket that builds the engine."""

    @property
    def passed(self) -> bool:
        return self.status == "ran" and all(case.passed for case in self.cases)


class StatisticsSuite(Protocol):
    def run(self) -> SuiteResult: ...


@dataclass(frozen=True)
class PendingSuite:
    """An engine that does not exist yet. The report lists it as not yet benchmarked."""

    reference: str
    engine: str
    awaiting: str

    def run(self) -> SuiteResult:
        return SuiteResult(self.reference, self.engine, "pending", awaiting=self.awaiting)


@dataclass(frozen=True)
class NetmetaSuite:
    """The frequentist (netmeta-style) engine against R `netmeta` fixtures made by
    `tests/fixtures/netmeta/full-nma.R`, with common and random effects. (`skeleton.json`, an
    early fixture with only the estimates vs placebo, is checked by the snapshot contract test
    and is covered here by these fuller ones.)"""

    fixtures_dir: Path
    fixtures: tuple[str, ...] = ("migraine", "edge-cases")

    def run(self) -> SuiteResult:
        cases, versions = [], set()
        for name in self.fixtures:
            reference: dict[str, Any] = json.loads(
                (self.fixtures_dir / f"{name}.json").read_text(encoding="utf-8")
            )
            versions.add(str(reference["source"]))
            network = _network(reference)
            for effects in ("common", "random"):
                fit = stats.fit(network, stats.FrequentistModel(effects))
                cases.append(
                    CaseResult(
                        f"{name} ({effects} effects)", _netmeta_checks(reference, effects, fit)
                    )
                )
        return SuiteResult(
            reference="R netmeta",
            engine="Frequentist engine (netmeta-style)",
            status="ran",
            cases=tuple(cases),
            reference_version=", ".join(sorted(versions)),
        )


def run_statistics(suites: Iterable[StatisticsSuite] | None = None) -> tuple[SuiteResult, ...]:
    return tuple(suite.run() for suite in (default_suites() if suites is None else suites))


def default_suites() -> tuple[StatisticsSuite, ...]:
    """Every reference the spec names (Seam 2), in the order the report lists them."""
    # The reference outputs are the same files the Seam 2 tests check the engines against.
    fixtures = REPO_ROOT / "tests" / "fixtures"
    return (
        NetmetaSuite(fixtures / "netmeta"),
        PendingSuite("R gemtc", "Bayesian engine (gemtc-style)", awaiting="#8"),
        PendingSuite(
            "Stata multivariate REML", "Frequentist engine (Stata REML model)", awaiting="#7"
        ),
    )


def _network(reference: Mapping[str, Any]) -> stats.BinaryNetwork:
    studies: dict[str, list[stats.BinaryArm]] = {}
    for arm in reference["arms"]:
        studies.setdefault(str(arm["study"]), []).append(
            stats.BinaryArm(str(arm["treatment"]), int(arm["events"]), int(arm["total"]))
        )
    return stats.BinaryNetwork(
        reference=str(reference["reference"]),
        studies=tuple(stats.BinaryStudy(s, tuple(arms)) for s, arms in studies.items()),
        better=reference["better"],
    )


def _netmeta_checks(
    reference: Mapping[str, Any], effects: str, fit: stats.NetworkFit
) -> tuple[Check, ...]:
    expected = reference[effects]
    diagnostics = fit.diagnostics
    dbt, want_dbt = diagnostics.design_by_treatment, expected["design_by_treatment"]
    return (
        _league(expected["league"], fit.league),
        _scalar("tau²", fit.tau2, reference["tau2"], TOLERANCE),
        _scalar("Q", diagnostics.q, reference["Q"], TOLERANCE),
        _scalar("I²", diagnostics.i2, reference["I2"], I2_TOLERANCE),
        _compare(
            "P-scores",
            {(s.treatment,): (s.score,) for s in fit.ranking.scores},
            {(t,): (float(v),) for t, v in expected["p_scores"].items()},
            _absolute_difference,
        ),
        _node_splits(expected["node_splits"], fit.node_splits),
        _compare(
            "design-by-treatment test",
            {} if dbt is None else {("Q and p-value",): (dbt.q, dbt.p_value)},
            {("Q and p-value",): (float(want_dbt["q"]), float(want_dbt["p_value"]))},
            _absolute_difference,
        ),
    )


def _league(expected: Iterable[Mapping[str, Any]], league: Iterable[stats.Comparison]) -> Check:
    """Each cell's estimate and bounds, on the ratio scale as the spec's tolerance states."""
    ours: Values = {(c.treatment, c.versus): (c.log_estimate, c.lower, c.upper) for c in league}
    theirs: Values = {
        (c["treatment"], c["versus"]): (c["log_or"], c["lower"], c["upper"]) for c in expected
    }
    return _compare("league table (odds ratios)", ours, theirs, _ratio_difference)


def _node_splits(expected: Iterable[Mapping[str, Any]], splits: Iterable[stats.NodeSplit]) -> Check:
    """Direct and indirect estimates, bounds and p-values. netmeta lists each comparison
    once, in one orientation; ours is turned to match it."""
    theirs: Values = {
        (s["treatment"], s["versus"]): (
            *_interval(s["direct"]),
            *_interval(s["indirect"]),
            s["p_value"],
        )
        for s in expected
    }
    ours: dict[tuple[str, ...], tuple[float, ...]] = {}
    for split in splits:
        key, sign = (split.treatment, split.versus), 1.0
        if key not in theirs and (split.versus, split.treatment) in theirs:
            key, sign = (split.versus, split.treatment), -1.0
        direct, indirect = (_oriented(i, sign) for i in (split.direct, split.indirect))
        ours[key] = (*direct, *indirect, split.p_value)
    return _compare("node-splits", ours, theirs, _absolute_difference)


def _interval(data: Mapping[str, Any]) -> tuple[float, float, float]:
    return float(data["log_or"]), float(data["lower"]), float(data["upper"])


def _oriented(interval: stats.LogInterval, sign: float) -> tuple[float, float, float]:
    low, high = sorted((sign * interval.lower, sign * interval.upper))
    return sign * interval.log_estimate, low, high


def _compare(
    quantity: str,
    ours: Values,
    theirs: Values,
    difference: Callable[[float, float], float],
) -> Check:
    if set(ours) != set(theirs):
        return Check(quantity, len(theirs), math.inf, TOLERANCE)
    largest = max(
        (difference(a, b) for key in theirs for a, b in zip(ours[key], theirs[key], strict=True)),
        default=0.0,
    )
    return Check(quantity, len(theirs), largest, TOLERANCE)


def _scalar(quantity: str, ours: float | None, theirs: float, tolerance: float) -> Check:
    if ours is None:
        return Check(quantity, 1, math.inf, tolerance)
    return Check(quantity, 1, abs(ours - theirs), tolerance)


def _absolute_difference(ours: float, theirs: float) -> float:
    return abs(ours - theirs)


def _ratio_difference(ours: float, theirs: float) -> float:
    return abs(math.exp(ours) - math.exp(theirs))
