"""`stats`: fit one Outcome's network with one model specification (ADR-0002).

Every engine sits behind `fit`. The model specification picks the engine.
"""

from meta_project.stats._frequentist import fit_frequentist
from meta_project.stats._types import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    FrequentistModel,
    ModelSpec,
    NetworkFit,
    RelativeEffect,
    UnsupportedNetworkError,
)

__all__ = [
    "BinaryArm",
    "BinaryNetwork",
    "BinaryStudy",
    "FrequentistModel",
    "ModelSpec",
    "NetworkFit",
    "RelativeEffect",
    "UnsupportedNetworkError",
    "fit",
]


def fit(network: BinaryNetwork, model: ModelSpec) -> NetworkFit:
    """Fit `network` with `model`, or raise `UnsupportedNetworkError`."""
    return fit_frequentist(network, model)
