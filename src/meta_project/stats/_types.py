"""Inputs and outputs of the `stats` interface (ADR-0002, ADR-0003).

The input is one Outcome's network: binary (`BinaryNetwork`, odds ratios) or continuous
(`ContinuousNetwork`, mean or standardised mean differences). Each study gives arm-level
data (`BinaryStudy`, `ContinuousStudy`) or contrast-level data (`ContrastStudy`: effect
estimates vs a baseline arm with standard errors, ADR-0017). The outputs are
engine-neutral: the frequentist and Bayesian engines both fill a `NetworkFit`. Only
`diagnostics` differs by engine. For the Bayesian engine, estimates are posterior medians
and intervals are 95% credible intervals.

Every estimate is on the analysis scale, where no effect is 0: the log odds ratio for OR,
the difference itself for MD and SMD. Reporting turns it into the scale readers see.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, assert_never

Effects = Literal["common", "random"]
"""Common (fixed) effect or random effects model."""

FrequentistStyle = Literal["netmeta", "stata-reml"]
"""Which frequentist model (ADR-0002): graph-theoretical `netmeta` with DerSimonian-Laird τ²,
or Stata `network`/`mvmeta`'s contrast-based multivariate model with REML τ²."""

Direction = Literal["higher", "lower"]
"""Which direction of the effect measure is better for patients. Rankings need it."""


class UnsupportedNetworkError(ValueError):
    """The network cannot be fitted faithfully, so no estimates are produced."""


@dataclass(frozen=True)
class BinaryArm:
    """One arm of a study for a binary Outcome: `events` of `total` participants."""

    treatment: str
    events: int
    total: int


@dataclass(frozen=True)
class BinaryStudy:
    study_id: str
    arms: tuple[BinaryArm, ...]

    @property
    def treatments(self) -> tuple[str, ...]:
        return tuple(arm.treatment for arm in self.arms)

    @property
    def participants(self) -> tuple[tuple[str, int | None], ...]:
        """Each Treatment's participants, for display."""
        return tuple((arm.treatment, arm.total) for arm in self.arms)


@dataclass(frozen=True)
class ContinuousArm:
    """One arm of a study for a continuous Outcome: the mean and standard deviation of
    `total` participants' scores."""

    treatment: str
    mean: float
    sd: float
    total: int


@dataclass(frozen=True)
class ContinuousStudy:
    study_id: str
    arms: tuple[ContinuousArm, ...]

    @property
    def treatments(self) -> tuple[str, ...]:
        return tuple(arm.treatment for arm in self.arms)

    @property
    def participants(self) -> tuple[tuple[str, int | None], ...]:
        """Each Treatment's participants, for display."""
        return tuple((arm.treatment, arm.total) for arm in self.arms)


@dataclass(frozen=True)
class ArmContrast:
    """One arm of a contrast-level study: its effect vs the study's baseline arm on the
    analysis scale (log odds ratio, mean difference or SMD), with its standard error."""

    treatment: str
    estimate: float
    standard_error: float
    total: int | None = None
    """Participants on the arm, where reported. For display only; no engine uses it."""

    def __post_init__(self) -> None:
        if not math.isfinite(self.estimate):
            raise UnsupportedNetworkError(f"{self.treatment}: the estimate must be a number")
        if not (math.isfinite(self.standard_error) and self.standard_error > 0):
            raise UnsupportedNetworkError(
                f"{self.treatment}: the standard error must be a number above 0, "
                f"got {self.standard_error}"
            )


@dataclass(frozen=True)
class ContrastStudy:
    """A study that reports effect estimates instead of arm data (ADR-0017), as `gemtc`'s
    `data.re` takes it: each other arm vs the `baseline` arm, with standard errors.

    Two contrasts of one study share the baseline arm, so they are correlated: their
    covariance is the square of `baseline_standard_error` (the baseline arm's own standard
    error on the analysis scale), which a study with two or more contrasts must give.
    Equivalently, the study is independent arms with effects 0 (baseline) and `estimate`,
    and variances `baseline_standard_error`² and `standard_error`² - `baseline_standard_error`².
    """

    study_id: str
    baseline: str
    contrasts: tuple[ArmContrast, ...]
    baseline_standard_error: float | None = None
    baseline_total: int | None = None
    """Participants on the baseline arm, where reported. For display only."""

    def __post_init__(self) -> None:
        se = self.baseline_standard_error
        if se is None:
            if len(self.contrasts) > 1:
                raise UnsupportedNetworkError(
                    f"{self.study_id}: two or more contrasts need the baseline arm's standard "
                    "error, their covariance"
                )
            return
        if not (math.isfinite(se) and se >= 0):
            raise UnsupportedNetworkError(
                f"{self.study_id}: the baseline arm's standard error must be a number of at "
                f"least 0, got {se}"
            )
        if any(c.standard_error <= se for c in self.contrasts):
            raise UnsupportedNetworkError(
                f"{self.study_id}: the baseline arm's standard error ({se}) must be below every "
                "contrast's, or an arm's own variance would be zero or negative"
            )

    @property
    def treatments(self) -> tuple[str, ...]:
        """The baseline first, then the contrasts' Treatments in order."""
        return (self.baseline, *(c.treatment for c in self.contrasts))

    @property
    def participants(self) -> tuple[tuple[str, int | None], ...]:
        """Each Treatment's participants where reported, for display."""
        return (
            (self.baseline, self.baseline_total),
            *((c.treatment, c.total) for c in self.contrasts),
        )

    @property
    def baseline_variance(self) -> float:
        """The covariance of two of the study's contrasts; 0 when it has only one."""
        return 0.0 if self.baseline_standard_error is None else self.baseline_standard_error**2


@dataclass(frozen=True)
class BinaryNetwork:
    """Binary data for one Outcome's treatment network, analysed as odds ratios. A
    contrast-level study gives log odds ratios."""

    reference: str
    studies: tuple[BinaryStudy | ContrastStudy, ...]
    better: Direction
    """Whether a higher or a lower odds ratio is better for patients."""

    @property
    def treatments(self) -> tuple[str, ...]:
        """Every Treatment in the data, reference first, then sorted by id."""
        return _treatments(self.reference, self.studies)


ContinuousMeasure = Literal["MD", "SMD"]
"""Mean difference (one scale across the network) or standardised mean difference
(for Outcomes measured on different scales; each style computes it as its Seed's
software does, ADR-0014)."""


@dataclass(frozen=True)
class ContinuousNetwork:
    """Continuous data for one Outcome's treatment network. A contrast-level study gives
    differences on the network's measure (MD or SMD), used as they are by both styles."""

    reference: str
    studies: tuple[ContinuousStudy | ContrastStudy, ...]
    better: Direction
    """Whether a higher or a lower difference is better for patients."""
    measure: ContinuousMeasure

    @property
    def treatments(self) -> tuple[str, ...]:
        """Every Treatment in the data, reference first, then sorted by id."""
        return _treatments(self.reference, self.studies)


Study = BinaryStudy | ContinuousStudy | ContrastStudy
Network = BinaryNetwork | ContinuousNetwork
"""One Outcome's network, as `fit` accepts it."""


def _treatments(reference: str, studies: tuple[Study, ...]) -> tuple[str, ...]:
    seen = {treatment for study in studies for treatment in study.treatments}
    return (reference, *sorted(seen - {reference}))


@dataclass(frozen=True)
class FrequentistModel:
    """Frequentist NMA with a common or random effects model, in the chosen style."""

    effects: Effects
    style: FrequentistStyle = "netmeta"


@dataclass(frozen=True)
class SamplerSettings:
    """MCMC run length: `chains` chains, each `warmup` tuning draws then `draws` kept draws.

    A run that has not converged is repeated with twice the draws, up to `max_draws`.
    """

    chains: int = 4
    warmup: int = 1000
    draws: int = 2500
    max_draws: int = 20000
    target_accept: float = 0.95
    """NUTS's target acceptance rate. Above NumPyro's 0.8, so the step size stays small
    enough for the heterogeneity SD's tail in sparse random-effects networks; at 0.8 some
    credible interval bounds of the Parkinson's network were 0.13 off (ADR-0019)."""


@dataclass(frozen=True)
class UniformSD:
    """gemtc's default heterogeneity prior: the between-study SD ~ U(0, om.scale)."""


@dataclass(frozen=True)
class LogNormalVariance:
    """The between-study variance ~ log-normal(`meanlog`, `sdlog`²), as gemtc's
    `mtc.hy.prior("var", "dlnorm", meanlog, 1 / sdlog^2)`."""

    meanlog: float
    sdlog: float


HeterogeneityPrior = UniformSD | LogNormalVariance


@dataclass(frozen=True)
class BayesianPriors:
    """gemtc's priors, as `mtc.model`'s `om.scale` and `hy.prior` set them. The defaults
    are gemtc's own; a Seed that set others is reproduced with its own (ADR-0013)."""

    om_scale: float | None = None
    """Fixed outcome-measure scale; None for gemtc's `guess.scale` from the data. Study
    baselines and effects are ~ N(0, (15 · om.scale)²)."""
    heterogeneity: HeterogeneityPrior = UniformSD()
    """Random effects only."""


@dataclass(frozen=True)
class BayesianModel:
    """Bayesian NMA matching R `gemtc`: binomial likelihood with a logit link for binary
    Outcomes, normal likelihood with an identity (MD) or smd (SMD) link for continuous
    ones, with gemtc's priors unless `priors` sets the Seed's own.

    `random_seed` fixes the random numbers, so a re-run gives identical output (ADR-0002).
    """

    effects: Effects
    random_seed: int
    sampler: SamplerSettings = SamplerSettings()
    priors: BayesianPriors = BayesianPriors()
    """For the consistency model, as `mtc.model` takes them."""
    node_split_priors: BayesianPriors = BayesianPriors()
    """For each node-split model, as `mtc.nodesplit` takes them: set apart, since a Seed may
    have run its node-splits with other priors than its consistency model (ADR-0013)."""


ModelSpec = FrequentistModel | BayesianModel
"""Every model specification `fit` accepts; its type picks the engine."""


@dataclass(frozen=True)
class RelativeEffect:
    """One Treatment's effect vs the reference, on the analysis scale, with a 95% interval."""

    treatment: str
    estimate: float
    standard_error: float
    lower: float
    upper: float


@dataclass(frozen=True)
class Comparison:
    """`treatment` vs `versus` on the analysis scale, with a 95% interval. One league table cell."""

    treatment: str
    versus: str
    estimate: float
    lower: float
    upper: float


@dataclass(frozen=True)
class RankScore:
    treatment: str
    score: float
    """From 0 (certainly worst) to 1 (certainly best)."""


@dataclass(frozen=True)
class Ranking:
    method: Literal["P-score", "SUCRA"]
    scores: tuple[RankScore, ...]
    """Best first."""


@dataclass(frozen=True)
class Interval:
    """An estimate on the analysis scale with its 95% interval."""

    estimate: float
    lower: float
    upper: float


@dataclass(frozen=True)
class NodeSplit:
    """Direct vs indirect evidence for one comparison that has both."""

    treatment: str
    versus: str
    direct: Interval
    indirect: Interval
    p_value: float
    """Two-sided test of direct = indirect. A small value means local inconsistency."""


@dataclass(frozen=True)
class GlobalInconsistencyTest:
    """Design-by-treatment interaction test: do designs disagree beyond heterogeneity?"""

    q: float
    df: int
    p_value: float


@dataclass(frozen=True)
class FrequentistDiagnostics:
    q: float
    """Total Cochran's Q of the network (common effects weights)."""
    df: int
    i2: float | None
    """I² from Q and df, from 0 to 1; None when df is 0."""
    design_by_treatment: GlobalInconsistencyTest | None
    """For the fitted model's effects; None when no two designs can disagree (df 0).

    `netmeta` style: Q between designs (`decomp.design`). Stata-REML style: the Wald test
    of the design-by-treatment interaction model (`network meta inconsistency`).
    """


MAX_RHAT = 1.01
MIN_ESS = 1000
"""Convergence thresholds every reported Bayesian parameter must meet (spec #1)."""


@dataclass(frozen=True)
class ParameterConvergence:
    """One sampled parameter's split R-hat and effective sample size."""

    name: str
    rhat: float
    ess: float

    @property
    def converged(self) -> bool:
        return self.rhat < MAX_RHAT and self.ess > MIN_ESS


@dataclass(frozen=True)
class MonteCarloStandardErrors:
    """Monte Carlo standard errors of one Treatment's median and 95% CrI bounds vs reference."""

    treatment: str
    estimate: float
    lower: float
    upper: float


@dataclass(frozen=True)
class IntervalErrors:
    """Monte Carlo standard errors of a posterior median and its 95% CrI bounds."""

    estimate: float
    lower: float
    upper: float


@dataclass(frozen=True)
class NodeSplitMonteCarloErrors:
    """Monte Carlo standard errors of one node-split's direct and indirect estimates, for
    `treatment` vs `versus` as in its `NodeSplit`."""

    treatment: str
    versus: str
    direct: IntervalErrors
    indirect: IntervalErrors


@dataclass(frozen=True)
class BayesianDiagnostics:
    random_seed: int
    sampler: SamplerSettings
    om_scale: float
    """gemtc's outcome-measure scale, which sets the vague priors: the model's fixed one,
    or else gemtc's `guess.scale` from the data."""
    convergence: tuple[ParameterConvergence, ...]
    """Every reported parameter of the consistency model and of each node-split model."""
    monte_carlo_error: tuple[MonteCarloStandardErrors, ...]
    node_split_monte_carlo_error: tuple[NodeSplitMonteCarloErrors, ...]
    """Spec #1 allows a reproduced bound to miss by 2 of these where that exceeds ±0.02."""


class NotConvergedError(RuntimeError):
    """A Bayesian run did not converge, so no estimates are produced (spec #1)."""

    def __init__(self, model: str, convergence: tuple[ParameterConvergence, ...]) -> None:
        failing = ", ".join(
            f"{p.name} (R-hat {p.rhat:.3f}, effective sample size {p.ess:.0f})"
            for p in convergence
            if not p.converged
        )
        super().__init__(
            f"{model} did not converge (needs R-hat < {MAX_RHAT} and effective sample size "
            f"> {MIN_ESS}): {failing}"
        )
        self.convergence = convergence


Diagnostics = FrequentistDiagnostics | BayesianDiagnostics

NotPooledReason = Literal[
    "not-connected", "fewer-than-two-arms", "no-events-in-any-arm", "no-events-in-two-arms"
]


@dataclass(frozen=True)
class NotPooled:
    """A study in the input that contributes nothing to the estimates, and why."""

    study_id: str
    reason: NotPooledReason


class NoConnectedEvidenceError(UnsupportedNetworkError):
    """No poolable study includes the reference Treatment, so nothing can be estimated yet.

    Not a data error: an Outcome's first trials may all compare active drugs. Every study
    is listed in `not_pooled` with its reason, so the Outcome can still be reported.
    """

    def __init__(self, message: str, not_pooled: tuple[NotPooled, ...]) -> None:
        super().__init__(message)
        self.not_pooled = not_pooled


@dataclass(frozen=True)
class NetworkFit:
    reference: str
    effects: tuple[RelativeEffect, ...]
    """Each pooled Treatment vs the reference."""
    league: tuple[Comparison, ...]
    """Every ordered pair of pooled Treatments."""
    ranking: Ranking
    node_splits: tuple[NodeSplit, ...]
    tau2: float
    diagnostics: Diagnostics
    not_pooled: tuple[NotPooled, ...]


@dataclass(frozen=True)
class StudyEstimate:
    """One study's own estimate of a comparison, on the analysis scale."""

    study_id: str
    estimate: float
    standard_error: float


@dataclass(frozen=True)
class ComparisonEvidence:
    """What one network estimate (`treatment` vs `versus`) rests on (ADR-0012)."""

    treatment: str
    versus: str
    contributions: Mapping[str, float]
    """Each contributing study's share of the estimate, by study id. The shares sum to 1."""
    direct: tuple[StudyEstimate, ...]
    """The studies that compare the two Treatments directly, as `treatment` vs `versus`."""


def global_inconsistency_test(fit: NetworkFit) -> GlobalInconsistencyTest | None:
    """The engine's global inconsistency test, if it has one. A new engine's diagnostics
    must be added here (the type checker enforces it)."""
    diagnostics = fit.diagnostics
    if isinstance(diagnostics, FrequentistDiagnostics):
        return diagnostics.design_by_treatment
    if isinstance(diagnostics, BayesianDiagnostics):
        return None  # gemtc has no global test; node-splits only (ADR-0013)
    assert_never(diagnostics)
