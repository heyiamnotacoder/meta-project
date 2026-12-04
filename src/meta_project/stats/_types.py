"""Inputs and outputs of the `stats` interface (ADR-0002, ADR-0003).

The input is one Outcome's arm-level network: binary (`BinaryNetwork`, odds ratios) or
continuous (`ContinuousNetwork`, mean or standardised mean differences). The outputs are
engine-neutral: the frequentist and Bayesian engines both fill a `NetworkFit`. Only
`diagnostics` differs by engine.

Every estimate is on the analysis scale, where no effect is 0: the log odds ratio for OR,
the difference itself for MD and SMD. Reporting turns it into the scale readers see.
"""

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


@dataclass(frozen=True)
class BinaryNetwork:
    """Arm-level binary data for one Outcome's treatment network, analysed as odds ratios."""

    reference: str
    studies: tuple[BinaryStudy, ...]
    better: Direction
    """Whether a higher or a lower odds ratio is better for patients."""

    @property
    def treatments(self) -> tuple[str, ...]:
        """Every Treatment in the data, reference first, then sorted by id."""
        return _treatments(self.reference, self.studies)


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


ContinuousMeasure = Literal["MD", "SMD"]
"""Mean difference (one scale across the network) or standardised mean difference
(for Outcomes measured on different scales; each style computes it as its Seed's
software does, ADR-0013)."""


@dataclass(frozen=True)
class ContinuousNetwork:
    """Arm-level continuous data for one Outcome's treatment network."""

    reference: str
    studies: tuple[ContinuousStudy, ...]
    better: Direction
    """Whether a higher or a lower difference is better for patients."""
    measure: ContinuousMeasure

    @property
    def treatments(self) -> tuple[str, ...]:
        """Every Treatment in the data, reference first, then sorted by id."""
        return _treatments(self.reference, self.studies)


Study = BinaryStudy | ContinuousStudy
Network = BinaryNetwork | ContinuousNetwork
"""One Outcome's arm-level network, as `fit` accepts it."""


def _treatments(reference: str, studies: tuple[Study, ...]) -> tuple[str, ...]:
    seen = {arm.treatment for study in studies for arm in study.arms}
    return (reference, *sorted(seen - {reference}))


@dataclass(frozen=True)
class FrequentistModel:
    """Frequentist NMA with a common or random effects model, in the chosen style."""

    effects: Effects
    style: FrequentistStyle = "netmeta"


# Every model specification `fit` accepts. The Bayesian engine (#8) adds its own here.
ModelSpec = FrequentistModel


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


Diagnostics = FrequentistDiagnostics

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
    assert_never(diagnostics)
