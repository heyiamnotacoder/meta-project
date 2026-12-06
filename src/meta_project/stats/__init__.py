"""`stats`: fit one Outcome's network with one model specification (ADR-0002).

Every engine sits behind `fit` and returns the same `NetworkFit`: estimates vs the
reference, the league table, rankings, heterogeneity, consistency diagnostics and the
studies that could not be pooled. The network is binary (odds ratios) or continuous (mean
or standardised mean differences); each study gives arm-level data or contrast-level data
(estimates vs a baseline arm with standard errors, ADR-0017). The model specification's
type picks the engine: `FrequentistModel` (`netmeta`-style or Stata-REML-style) or
`BayesianModel` (`gemtc`, arm-level networks only so far).
"""

from meta_project.stats._bayesian import fit_bayesian
from meta_project.stats._frequentist import comparison_evidence, fit_frequentist
from meta_project.stats._types import (
    ArmContrast,
    BayesianDiagnostics,
    BayesianModel,
    BayesianPriors,
    BinaryArm,
    BinaryNetwork,
    BinaryStudy,
    Comparison,
    ComparisonEvidence,
    ContinuousArm,
    ContinuousMeasure,
    ContinuousNetwork,
    ContinuousStudy,
    ContrastStudy,
    Diagnostics,
    Direction,
    Effects,
    FrequentistDiagnostics,
    FrequentistModel,
    FrequentistStyle,
    GlobalInconsistencyTest,
    HeterogeneityPrior,
    Interval,
    IntervalErrors,
    LogNormalVariance,
    ModelSpec,
    MonteCarloStandardErrors,
    Network,
    NetworkFit,
    NoConnectedEvidenceError,
    NodeSplit,
    NodeSplitMonteCarloErrors,
    NotConvergedError,
    NotPooled,
    NotPooledReason,
    ParameterConvergence,
    Ranking,
    RankScore,
    RelativeEffect,
    SamplerSettings,
    StudyEstimate,
    UniformSD,
    UnsupportedNetworkError,
    global_inconsistency_test,
)

__all__ = [
    "ArmContrast",
    "BayesianDiagnostics",
    "BayesianModel",
    "BayesianPriors",
    "BinaryArm",
    "BinaryNetwork",
    "BinaryStudy",
    "Comparison",
    "ComparisonEvidence",
    "ContinuousArm",
    "ContinuousMeasure",
    "ContinuousNetwork",
    "ContinuousStudy",
    "ContrastStudy",
    "Diagnostics",
    "Direction",
    "Effects",
    "FrequentistDiagnostics",
    "FrequentistModel",
    "FrequentistStyle",
    "GlobalInconsistencyTest",
    "HeterogeneityPrior",
    "Interval",
    "IntervalErrors",
    "LogNormalVariance",
    "ModelSpec",
    "MonteCarloStandardErrors",
    "Network",
    "NetworkFit",
    "NoConnectedEvidenceError",
    "NodeSplit",
    "NodeSplitMonteCarloErrors",
    "NotConvergedError",
    "NotPooled",
    "NotPooledReason",
    "ParameterConvergence",
    "RankScore",
    "Ranking",
    "RelativeEffect",
    "SamplerSettings",
    "StudyEstimate",
    "UniformSD",
    "UnsupportedNetworkError",
    "comparison_evidence",
    "fit",
    "global_inconsistency_test",
]


def fit(network: Network, model: ModelSpec) -> NetworkFit:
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
