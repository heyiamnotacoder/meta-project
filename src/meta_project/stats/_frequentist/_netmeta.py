"""Frequentist NMA matching R `netmeta`: graph-theoretical, inverse variance (Rücker 2012).

Each pair of arms in a study is one contrast (`pairwise`): a log odds ratio, a mean
difference or Cohen's d. For odds ratios, a study with a zero cell gets 0.5 added to every
cell, and a study whose odds ratios cannot be estimated (no events) is not pooled.
τ² is the generalised DerSimonian-Laird estimate. Rankings are P-scores; consistency is
checked by node-splitting (back-calculation) and the design-by-treatment interaction test.
"""

from meta_project.stats._frequentist._consistency import design_by_treatment_test, node_splits
from meta_project.stats._frequentist._contrasts import pairwise
from meta_project.stats._frequentist._graph import (
    degrees_of_freedom,
    dersimonian_laird_tau2,
    fit_graph,
)
from meta_project.stats._frequentist._ranking import p_scores
from meta_project.stats._frequentist._summary import i2, league, relative_effects
from meta_project.stats._types import (
    Effects,
    FrequentistDiagnostics,
    Network,
    NetworkFit,
)

__all__ = ["fit_netmeta"]


def fit_netmeta(network: Network, effects: Effects) -> NetworkFit:
    pooled = pairwise(network)
    treatments, contrasts = pooled.treatments, pooled.contrasts

    common = fit_graph(contrasts, treatments, tau2=0.0)
    df = degrees_of_freedom(contrasts, len(treatments))
    tau2 = dersimonian_laird_tau2(common, df)
    fitted = common if effects == "common" else fit_graph(contrasts, treatments, tau2)

    return NetworkFit(
        reference=pooled.reference,
        effects=relative_effects(fitted.effect, treatments),
        league=league(fitted.effect, treatments),
        ranking=p_scores(treatments, fitted.effect, network.better),
        node_splits=node_splits(fitted),
        tau2=tau2,
        diagnostics=FrequentistDiagnostics(
            q=common.q,
            df=df,
            i2=i2(common.q, df),
            design_by_treatment=design_by_treatment_test(
                contrasts, treatments, random=effects == "random"
            ),
        ),
        not_pooled=pooled.not_pooled,
    )
