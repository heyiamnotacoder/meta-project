"""Frequentist NMA matching R `netmeta`: graph-theoretical, inverse variance (Rücker 2012).

Binary Outcomes on the log odds ratio scale. A study with a zero cell gets 0.5 added to
every cell; a study whose odds ratios cannot be estimated (no events) is not pooled.
τ² is the generalised DerSimonian-Laird estimate. Rankings are P-scores; consistency is checked by
node-splitting (back-calculation) and the design-by-treatment interaction test.
"""

import math

from meta_project.stats._frequentist._consistency import design_by_treatment_test, node_splits
from meta_project.stats._frequentist._contrasts import no_events_rule, study_contrasts
from meta_project.stats._frequentist._graph import (
    GraphFit,
    degrees_of_freedom,
    dersimonian_laird_tau2,
    fit_graph,
)
from meta_project.stats._frequentist._ranking import p_scores
from meta_project.stats._frequentist._wald import wald_interval
from meta_project.stats._network import pooled_network
from meta_project.stats._types import (
    BinaryNetwork,
    Comparison,
    FrequentistDiagnostics,
    FrequentistModel,
    NetworkFit,
    RelativeEffect,
)

__all__ = ["fit_frequentist"]


def fit_frequentist(network: BinaryNetwork, model: FrequentistModel) -> NetworkFit:
    pooled = pooled_network(network, engine_rule=no_events_rule)
    treatments = pooled.treatments
    contrasts = tuple(c for study in pooled.studies for c in study_contrasts(study))

    common = fit_graph(contrasts, treatments, tau2=0.0)
    df = degrees_of_freedom(contrasts, len(treatments))
    tau2 = dersimonian_laird_tau2(common, df)
    fitted = common if model.effects == "common" else fit_graph(contrasts, treatments, tau2)

    return NetworkFit(
        reference=pooled.reference,
        effects=tuple(_relative_effect(fitted, t, pooled.reference) for t in treatments[1:]),
        league=tuple(_comparison(fitted, t, v) for t in treatments for v in treatments if t != v),
        ranking=p_scores(treatments, fitted.effect, network.better),
        node_splits=node_splits(fitted),
        tau2=tau2,
        diagnostics=FrequentistDiagnostics(
            q=common.q,
            df=df,
            i2=_i2(common.q, df),
            design_by_treatment=design_by_treatment_test(
                contrasts, treatments, random=model.effects == "random"
            ),
        ),
        not_pooled=pooled.not_pooled,
    )


def _i2(q: float, df: int) -> float | None:
    if df <= 0:
        return None
    return max(0.0, (q - df) / q) if q > 0 else 0.0


def _relative_effect(fitted: GraphFit, treatment: str, reference: str) -> RelativeEffect:
    estimate, variance = fitted.effect(treatment, reference)
    lower, upper = wald_interval(estimate, variance)
    return RelativeEffect(
        treatment=treatment,
        log_estimate=estimate,
        standard_error=math.sqrt(variance),
        lower=lower,
        upper=upper,
    )


def _comparison(fitted: GraphFit, treatment: str, versus: str) -> Comparison:
    estimate, variance = fitted.effect(treatment, versus)
    lower, upper = wald_interval(estimate, variance)
    return Comparison(
        treatment=treatment, versus=versus, log_estimate=estimate, lower=lower, upper=upper
    )
