"""`stats`: fit one Outcome's network with one model specification (ADR-0002).

Every engine sits behind `fit`. There is one engine so far, the frequentist
`netmeta`-style one; when the Bayesian engine (#8) arrives, the model specification
picks the engine.
"""

from meta_project.stats._frequentist import fit_frequentist
from meta_project.stats._types import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    Effects,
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
    "Effects",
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
