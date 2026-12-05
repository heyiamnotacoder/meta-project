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
from dataclasses import dataclass, field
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
Z_975 = 1.959963984540054
I2_TOLERANCE = 0.02
"""Spec #1: I² within ±2 percentage points."""
BAYESIAN_TOLERANCE = 0.02
"""Spec #1, Seed Reproduction (Bayesian): each posterior median and 95% CrI bound within
±0.02 on the log-OR scale, or 2x its Monte Carlo standard error if larger."""
SUCRA_TOLERANCE = 0.03
"""Spec #1: SUCRA within ±3 percentage points."""
NODE_SPLIT_MEDIAN_TOLERANCE = 2 * BAYESIAN_TOLERANCE
NODE_SPLIT_BOUND_TOLERANCE = 3 * BAYESIAN_TOLERANCE
NODE_SPLIT_P_TOLERANCE = 0.05
"""Node-split posteriors come from separate, wider models than the network's, and their
p-values are tail probabilities of separate MCMC runs, so they get the looser checks of
`test_stats_bayesian`. What decides an Escalation, whether p < 0.05, must agree exactly."""
INCONSISTENCY_P = 0.05
"""Spec #1: node-splitting p < 0.05 holds the update."""
GEMTC_RANDOM_SEED = 20261203
"""The sampler's `random_seed`, as in `test_stats_bayesian`, so a run is reproducible."""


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


@dataclass(frozen=True)
class StataRemlSuite:
    """The frequentist engine's Stata-style multivariate REML model (the Cochrane Seed's)
    against Stata's own published output on the smoking network (White 2015) and R
    `metafor` REML on the migraine network, with the fixtures of `test_stats_stata_reml`."""

    fixtures_dir: Path
    """The `tests/fixtures` folder: `stata/` holds the references, `netmeta/` the migraine
    arm-level data."""

    def run(self) -> SuiteResult:
        model = stats.FrequentistModel("random", style="stata-reml")
        smoking = self._load("stata/smoking.json")
        migraine = self._load("stata/migraine-reml.json")
        smoking_fit = stats.fit(_network(smoking), model)
        migraine_fit = stats.fit(_network(self._load("netmeta/migraine.json")), model)
        return SuiteResult(
            reference="Stata multivariate REML",
            engine="Frequentist engine (Stata REML model)",
            status="ran",
            cases=(
                CaseResult(
                    "smoking (Stata network, White 2015)", _stata_checks(smoking, smoking_fit)
                ),
                CaseResult("migraine (R metafor REML)", _metafor_checks(migraine, migraine_fit)),
            ),
            reference_version="; ".join(str(r["source"]) for r in (smoking, migraine)),
        )

    def _load(self, path: str) -> dict[str, Any]:
        reference: dict[str, Any] = json.loads(
            (self.fixtures_dir / path).read_text(encoding="utf-8")
        )
        return reference


@dataclass(frozen=True)
class GemtcSuite:
    """The Bayesian engine against R `gemtc` fixtures made by `tests/fixtures/gemtc/*.R`,
    with common and random effects. The posterior medians and 95% CrI of the effects, τ's
    median (the engine reports no CrI for τ), SUCRA and node-splits are compared; gemtc's
    posterior SDs, PSRF and om.scale are not results the site reports."""

    fixtures_dir: Path
    fixtures: tuple[str, ...] = ("smoking",)
    random_seed: int = GEMTC_RANDOM_SEED
    sampler: stats.SamplerSettings = field(default_factory=stats.SamplerSettings)

    def run(self) -> SuiteResult:
        cases, versions = [], set()
        for name in self.fixtures:
            reference: dict[str, Any] = json.loads(
                (self.fixtures_dir / f"{name}.json").read_text(encoding="utf-8")
            )
            versions.add(str(reference["source"]))
            better = reference["settings"]["preferred_direction"]
            network = _network({**reference, "better": better})
            for effects in ("common", "random"):
                model = stats.BayesianModel(effects, self.random_seed, self.sampler)
                try:
                    checks = _gemtc_checks(reference[effects], stats.fit(network, model))
                except stats.NotConvergedError as failure:
                    # No estimates from a run that didn't converge (spec #1): a failed case.
                    checks = (Check(f"convergence: {failure}", 1, math.inf, 0.0),)
                cases.append(CaseResult(f"{name} ({effects} effects)", checks))
        return SuiteResult(
            reference="R gemtc",
            engine="Bayesian engine (gemtc-style)",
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
        StataRemlSuite(fixtures),
        GemtcSuite(fixtures / "gemtc"),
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


def _frequentist(fit: stats.NetworkFit) -> stats.FrequentistDiagnostics:
    """The diagnostics of a frequentist fit; the frequentist suites only fit those."""
    if not isinstance(fit.diagnostics, stats.FrequentistDiagnostics):
        raise TypeError("expected a frequentist fit")
    return fit.diagnostics


def _netmeta_checks(
    reference: Mapping[str, Any], effects: str, fit: stats.NetworkFit
) -> tuple[Check, ...]:
    expected = reference[effects]
    diagnostics = _frequentist(fit)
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


def _stata_checks(reference: Mapping[str, Any], fit: stats.NetworkFit) -> tuple[Check, ...]:
    """Stata's consistency model (effects vs the reference, τ), its global inconsistency
    test and its side-splits. Stata gives each side's standard error, not its interval."""
    consistency, inconsistency = reference["consistency"], reference["inconsistency"]
    dbt = _frequentist(fit).design_by_treatment
    splits = [
        {
            "treatment": s["treatment"],
            "versus": s["versus"],
            "direct": _interval_from_se(s["direct"]),
            "indirect": _interval_from_se(s["indirect"]),
            "p_value": s["p_value"],
        }
        for s in reference["sidesplit"]
    ]
    return (
        _compare(
            "effects vs reference (odds ratios)",
            {(e.treatment,): (e.log_estimate, e.lower, e.upper) for e in fit.effects},
            {
                (t,): (float(e["log_or"]), float(e["lower"]), float(e["upper"]))
                for t, e in consistency["effects"].items()
            },
            _ratio_difference,
        ),
        _scalar("τ", math.sqrt(fit.tau2), float(consistency["tau"]), TOLERANCE),
        _compare(
            "design-by-treatment test",
            {} if dbt is None else {("Q and p-value",): (dbt.q, dbt.p_value)},
            {("Q and p-value",): (float(inconsistency["chi2"]), float(inconsistency["p_value"]))},
            _absolute_difference,
        ),
        _node_splits(splits, fit.node_splits),
    )


def _metafor_checks(reference: Mapping[str, Any], fit: stats.NetworkFit) -> tuple[Check, ...]:
    return (
        _league(reference["league"], fit.league),
        _scalar("tau²", fit.tau2, float(reference["tau2"]), TOLERANCE),
    )


def _gemtc_checks(reference: Mapping[str, Any], fit: stats.NetworkFit) -> tuple[Check, ...]:
    if not isinstance(fit.diagnostics, stats.BayesianDiagnostics):
        raise TypeError("expected a Bayesian fit")
    mcse = {e.treatment: e for e in fit.diagnostics.monte_carlo_error}
    ours = {e.treatment: e for e in fit.effects}
    effects: list[tuple[float, float]] = []
    for want in reference["effects"]:
        effect, error = ours.get(want["treatment"]), mcse.get(want["treatment"])
        if effect is None or error is None:
            effects.append((math.inf, BAYESIAN_TOLERANCE))  # missing: a failure
            continue
        effects += [
            (abs(value - float(theirs)), max(BAYESIAN_TOLERANCE, 2 * se))
            for value, theirs, se in (
                (effect.log_estimate, want["median"], error.estimate),
                (effect.lower, want["lower"], error.lower),
                (effect.upper, want["upper"], error.upper),
            )
        ]
    if set(ours) - {e["treatment"] for e in reference["effects"]}:
        effects.append((math.inf, BAYESIAN_TOLERANCE))  # extra: a failure
    tau = float(reference["sd"]["median"]) if "sd" in reference else 0.0
    return (
        _worst("posterior medians and 95% CrI vs reference", effects),
        _scalar("τ", math.sqrt(fit.tau2), tau, BAYESIAN_TOLERANCE),
        _compare(
            "SUCRA",
            {(s.treatment,): (s.score,) for s in fit.ranking.scores},
            {(s["treatment"],): (float(s["score"]),) for s in reference["sucra"]},
            _absolute_difference,
            SUCRA_TOLERANCE,
        ),
        *_gemtc_node_splits(reference["node_splits"], fit.node_splits),
    )


def _gemtc_node_splits(
    expected: Iterable[Mapping[str, Any]], splits: Iterable[stats.NodeSplit]
) -> tuple[Check, ...]:
    """Direct and indirect medians, 95% CrI and p-values. gemtc reports d.t1.t2, the
    effect of t2 vs t1; ours is turned to match it (the p-value is two-sided)."""
    theirs = {(s["t1"], s["t2"]): s for s in expected}
    ours: dict[tuple[str, ...], tuple[stats.LogInterval, stats.LogInterval, float, float]] = {}
    for split in splits:
        key, sign = (split.versus, split.treatment), 1.0
        if key not in theirs:
            key, sign = (split.treatment, split.versus), -1.0
        ours[key] = (split.direct, split.indirect, sign, split.p_value)
    sides = ("direct", "indirect")
    oriented = {
        key: (_oriented(direct, sign), _oriented(indirect, sign))
        for key, (direct, indirect, sign, _) in ours.items()
    }
    median_values: Values = {k: (d[0], i[0]) for k, (d, i) in oriented.items()}
    bound_values: Values = {k: (*d[1:], *i[1:]) for k, (d, i) in oriented.items()}
    p_values: Values = {key: (p,) for key, (*_, p) in ours.items()}
    theirs_p = {k: float(s["p_value"]) for k, s in theirs.items()}
    return (
        _compare(
            "node-split medians",
            median_values,
            {k: tuple(float(s[d]["median"]) for d in sides) for k, s in theirs.items()},
            _absolute_difference,
            NODE_SPLIT_MEDIAN_TOLERANCE,
        ),
        _compare(
            "node-split 95% CrI",
            bound_values,
            {
                k: tuple(float(s[d][b]) for d in sides for b in ("lower", "upper"))
                for k, s in theirs.items()
            },
            _absolute_difference,
            NODE_SPLIT_BOUND_TOLERANCE,
        ),
        _compare(
            "node-split p-values",
            p_values,
            {k: (p,) for k, p in theirs_p.items()},
            _absolute_difference,
            NODE_SPLIT_P_TOLERANCE,
        ),
        _compare(
            "node-split verdicts (p < 0.05)",
            {k: (float(p < INCONSISTENCY_P),) for k, (p,) in p_values.items()},
            {k: (float(p < INCONSISTENCY_P),) for k, p in theirs_p.items()},
            _absolute_difference,
            0.0,
        ),
    )


def _worst(quantity: str, values: list[tuple[float, float]]) -> Check:
    """Values that each have their own tolerance, as (difference, tolerance): the check
    reports the value furthest outside its tolerance (or nearest it, when all pass)."""
    if not values:
        return Check(quantity, 0, 0.0, BAYESIAN_TOLERANCE)
    difference, tolerance = max(values, key=lambda v: v[0] - v[1])
    return Check(quantity, len(values), difference, tolerance)


def _interval_from_se(data: Mapping[str, Any]) -> dict[str, float]:
    log_or, half_width = float(data["log_or"]), Z_975 * float(data["se"])
    return {"log_or": log_or, "lower": log_or - half_width, "upper": log_or + half_width}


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
    tolerance: float = TOLERANCE,
) -> Check:
    if set(ours) != set(theirs):
        return Check(quantity, len(theirs), math.inf, tolerance)
    largest = max(
        (difference(a, b) for key in theirs for a, b in zip(ours[key], theirs[key], strict=True)),
        default=0.0,
    )
    return Check(quantity, len(theirs), largest, tolerance)


def _scalar(quantity: str, ours: float | None, theirs: float, tolerance: float) -> Check:
    if ours is None:
        return Check(quantity, 1, math.inf, tolerance)
    return Check(quantity, 1, abs(ours - theirs), tolerance)


def _absolute_difference(ours: float, theirs: float) -> float:
    return abs(ours - theirs)


def _ratio_difference(ours: float, theirs: float) -> float:
    return abs(math.exp(ours) - math.exp(theirs))
