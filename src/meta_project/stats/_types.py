"""Inputs and outputs of the `stats` interface (ADR-0002, ADR-0003)."""

from dataclasses import dataclass
from typing import Literal

Effects = Literal["common", "random"]
"""Common (fixed) effect or random effects model."""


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
    """Arm-level data for one Outcome's treatment network."""

    reference: str
    studies: tuple[BinaryStudy, ...]

    @property
    def treatments(self) -> tuple[str, ...]:
        seen = {arm.treatment for study in self.studies for arm in study.arms}
        return (self.reference, *sorted(seen - {self.reference}))


@dataclass(frozen=True)
class FrequentistModel:
    """Frequentist NMA, `netmeta`-style, with a common or random effects model."""

    effects: Effects


# Every model specification `fit` accepts. The Bayesian engine (#8) adds its own here.
ModelSpec = FrequentistModel


@dataclass(frozen=True)
class RelativeEffect:
    """One Treatment's effect vs the reference, on the log scale, with a 95% interval."""

    treatment: str
    log_estimate: float
    standard_error: float
    lower: float
    upper: float


@dataclass(frozen=True)
class NetworkFit:
    reference: str
    effects: tuple[RelativeEffect, ...]
    tau2: float
    q: float
    df: int
