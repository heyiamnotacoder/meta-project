"""Frequentist NMA matching R `netmeta`: graph-theoretical, inverse variance (Rücker 2012).

Binary Outcomes on the log odds ratio scale. A study with a zero cell gets 0.5 added to
every cell; a study whose odds ratios cannot be estimated (no events) is not pooled.
τ² is the generalised DerSimonian-Laird estimate. Rankings are P-scores; consistency is checked by
node-splitting (back-calculation) and the design-by-treatment interaction test.
"""

from dataclasses import dataclass

from meta_project.stats._frequentist._consistency import design_by_treatment_test, node_splits
from meta_project.stats._frequentist._contrasts import Contrast, no_events_rule, study_contrasts
from meta_project.stats._frequentist._graph import (
    GraphFit,
    degrees_of_freedom,
    dersimonian_laird_tau2,
    fit_graph,
)
from meta_project.stats._frequentist._ranking import p_scores
from meta_project.stats._frequentist._summary import i2, league, relative_effects
from meta_project.stats._network import PooledNetwork, StudyRule, pooled_network
from meta_project.stats._types import (
    BinaryNetwork,
    Effects,
    FrequentistDiagnostics,
    NetworkFit,
)

__all__ = ["NetmetaGraph", "fit_netmeta", "netmeta_graph"]


@dataclass(frozen=True)
class NetmetaGraph:
    """The `netmeta` model of a network: the studies it pools, their contrasts, the common
    effects fit (for Q and τ²) and the fit with the chosen effects."""

    pooled: PooledNetwork
    contrasts: tuple[Contrast, ...]
    common: GraphFit
    fitted: GraphFit
    tau2: float
    df: int


def netmeta_graph(
    network: BinaryNetwork, effects: Effects, study_rule: StudyRule | None = no_events_rule
) -> NetmetaGraph:
    """Fit the `netmeta` model. `study_rule` leaves out the studies `netmeta` can't pool;
    without it, every study is kept with its continuity correction."""
    pooled = pooled_network(network, engine_rule=study_rule)
    treatments = pooled.treatments
    contrasts = tuple(c for study in pooled.studies for c in study_contrasts(study))
    common = fit_graph(contrasts, treatments, tau2=0.0)
    df = degrees_of_freedom(contrasts, len(treatments))
    tau2 = dersimonian_laird_tau2(common, df)
    fitted = common if effects == "common" else fit_graph(contrasts, treatments, tau2)
    return NetmetaGraph(pooled, contrasts, common, fitted, tau2, df)


def fit_netmeta(network: BinaryNetwork, effects: Effects) -> NetworkFit:
    graph = netmeta_graph(network, effects)
    pooled, contrasts, common, fitted = graph.pooled, graph.contrasts, graph.common, graph.fitted
    treatments, tau2, df = pooled.treatments, graph.tau2, graph.df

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
