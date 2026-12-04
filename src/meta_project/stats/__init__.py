"""`stats`: fit one Outcome's network with one model specification (ADR-0002).

Every engine sits behind `fit` and returns the same `NetworkFit`: estimates vs the
reference, the league table, rankings, heterogeneity, consistency diagnostics and the
studies that could not be pooled. There is one engine so far, the frequentist one,
in two styles (`netmeta` or Stata-REML); when the Bayesian engine (#8) arrives, the model
specification picks the engine.
"""

from meta_project.stats._frequentist import fit_frequentist
from meta_project.stats._frequentist._contributions import comparison_evidence
from meta_project.stats._types import (
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    Comparison,
    ComparisonEvidence,
    Diagnostics,
    Direction,
    Effects,
    FrequentistDiagnostics,
    FrequentistModel,
    FrequentistStyle,
    GlobalInconsistencyTest,
    LogInterval,
    ModelSpec,
    NetworkFit,
    NoConnectedEvidenceError,
    NodeSplit,
    NotPooled,
    NotPooledReason,
    Ranking,
    RankScore,
    RelativeEffect,
    StudyEstimate,
    UnsupportedNetworkError,
    global_inconsistency_test,
)

__all__ = [
    "BinaryArm",
    "BinaryNetwork",
    "BinaryStudy",
    "Comparison",
    "ComparisonEvidence",
    "Diagnostics",
    "Direction",
    "Effects",
    "FrequentistDiagnostics",
    "FrequentistModel",
    "FrequentistStyle",
    "GlobalInconsistencyTest",
    "LogInterval",
    "ModelSpec",
    "NetworkFit",
    "NoConnectedEvidenceError",
    "NodeSplit",
    "NotPooled",
    "NotPooledReason",
    "RankScore",
    "Ranking",
    "RelativeEffect",
    "StudyEstimate",
    "UnsupportedNetworkError",
    "comparison_evidence",
    "fit",
    "global_inconsistency_test",
]


def fit(network: BinaryNetwork, model: ModelSpec) -> NetworkFit:
    """Fit `network` with `model`, or raise `UnsupportedNetworkError`.

    `NoConnectedEvidenceError` (a subclass) means no poolable study includes the
    reference yet; it lists every study and why it was not pooled.

    Studies that cannot be pooled (fewer than two arms, not connected to the reference,
    or engine-specific reasons) are left out and listed in `NetworkFit.not_pooled`.
    """
    return fit_frequentist(network, model)
