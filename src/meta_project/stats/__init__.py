"""`stats`: fit one Outcome's network with one model specification (ADR-0002).

Every engine sits behind `fit` and returns the same `NetworkFit`: estimates vs the
reference, the league table, rankings, heterogeneity, consistency diagnostics and the
studies that could not be pooled. The model specification's type picks the engine:
`FrequentistModel` (`netmeta`-style or Stata-REML-style) or `BayesianModel` (`gemtc`).
"""

from meta_project.stats._bayesian import fit_bayesian
from meta_project.stats._frequentist import fit_frequentist
from meta_project.stats._types import (
    BayesianDiagnostics,
    BayesianModel,
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    Comparison,
    Diagnostics,
    Direction,
    Effects,
    FrequentistDiagnostics,
    FrequentistModel,
    FrequentistStyle,
    GlobalInconsistencyTest,
    LogInterval,
    ModelSpec,
    MonteCarloStandardErrors,
    NetworkFit,
    NoConnectedEvidenceError,
    NodeSplit,
    NotConvergedError,
    NotPooled,
    NotPooledReason,
    ParameterConvergence,
    Ranking,
    RankScore,
    RelativeEffect,
    SamplerSettings,
    UnsupportedNetworkError,
)

__all__ = [
    "BayesianDiagnostics",
    "BayesianModel",
    "BinaryArm",
    "BinaryNetwork",
    "BinaryStudy",
    "Comparison",
    "Diagnostics",
    "Direction",
    "Effects",
    "FrequentistDiagnostics",
    "FrequentistModel",
    "FrequentistStyle",
    "GlobalInconsistencyTest",
    "LogInterval",
    "ModelSpec",
    "MonteCarloStandardErrors",
    "NetworkFit",
    "NoConnectedEvidenceError",
    "NodeSplit",
    "NotConvergedError",
    "NotPooled",
    "NotPooledReason",
    "ParameterConvergence",
    "RankScore",
    "Ranking",
    "RelativeEffect",
    "SamplerSettings",
    "UnsupportedNetworkError",
    "fit",
]


def fit(network: BinaryNetwork, model: ModelSpec) -> NetworkFit:
    """Fit `network` with `model`.

    Studies that cannot be pooled (fewer than two arms, not connected to the reference,
    or engine-specific reasons) are left out and listed in `NetworkFit.not_pooled`.
    Raises `UnsupportedNetworkError` if nothing can be fitted faithfully;
    `NoConnectedEvidenceError` (a subclass) means no poolable study includes the
    reference yet, and lists every study and why it was not pooled. Raises
    `NotConvergedError` if a Bayesian run does not converge.
    """
    match model:
        case BayesianModel():
            return fit_bayesian(network, model)
        case FrequentistModel():
            return fit_frequentist(network, model)
