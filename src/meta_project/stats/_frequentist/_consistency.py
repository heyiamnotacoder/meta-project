"""Consistency diagnostics: node-splitting (`netmeta::netsplit`, back-calculation) and the
design-by-treatment interaction test (`netmeta::decomp.design`)."""

import math
from collections.abc import Sequence
from itertools import combinations, groupby

from scipy.stats import chi2

from meta_project.stats._frequentist._contrasts import Contrast
from meta_project.stats._frequentist._graph import (
    GraphFit,
    degrees_of_freedom,
    dersimonian_laird_scale,
    fit_graph,
)
from meta_project.stats._types import GlobalInconsistencyTest, LogInterval, NodeSplit

Z_975 = 1.959963984540054
# netsplit's `tol.direct`: a proportion of direct evidence this close to 1 means there is
# no indirect evidence to split off.
_TOLERANCE_DIRECT = 5e-4


def node_splits(model: GraphFit) -> tuple[NodeSplit, ...]:
    """Direct vs indirect evidence for each comparison that has both (`netsplit`).

    Direct: inverse-variance pool of the comparison's own contrasts, with their original
    variances plus the model's τ². The network estimate combines direct and indirect
    evidence in proportion P = var(network) / var(direct), so the indirect estimate is
    back-calculated from the two (König et al. 2013).
    """
    splits = []
    for versus, treatment in combinations(model.treatments, 2):
        direct = _direct(model, treatment, versus)
        if direct is None:
            continue
        direct_estimate, direct_variance = direct
        network_estimate, network_variance = model.effect(treatment, versus)
        proportion = network_variance / direct_variance
        if proportion > 1 - _TOLERANCE_DIRECT:
            continue  # (almost) all of the evidence is direct
        indirect_estimate = (network_estimate - proportion * direct_estimate) / (1 - proportion)
        indirect_variance = network_variance / (1 - proportion)
        z = (direct_estimate - indirect_estimate) / math.sqrt(direct_variance + indirect_variance)
        splits.append(
            NodeSplit(
                treatment=treatment,
                versus=versus,
                direct=_interval(direct_estimate, direct_variance),
                indirect=_interval(indirect_estimate, indirect_variance),
                p_value=math.erfc(abs(z) / math.sqrt(2)),
            )
        )
    return tuple(splits)


def design_by_treatment_test(
    contrasts: Sequence[Contrast], treatments: Sequence[str], random: bool
) -> GlobalInconsistencyTest | None:
    """Q between designs = Q of the whole network - Σ Q within each design.

    A design is the set of Treatments a study compares. The random effects version adds
    τ² from the full design-by-treatment interaction model (each design fitted on its
    own) to every contrast, as `decomp.design`'s `Q.inc.random` does.
    """
    designs = _designs(contrasts)
    within_df = sum(degrees_of_freedom(d, len(_treatments_of(d))) for d in designs)
    between_df = degrees_of_freedom(contrasts, len(treatments)) - within_df
    if between_df <= 0:
        return None
    tau2 = _within_design_tau2(designs, within_df) if random else 0.0
    within_q = sum(fit_graph(d, _treatments_of(d), tau2).q for d in designs)
    between_q = fit_graph(contrasts, treatments, tau2).q - within_q
    return GlobalInconsistencyTest(
        q=between_q, df=between_df, p_value=float(chi2.sf(between_q, between_df))
    )


def _direct(model: GraphFit, treatment: str, versus: str) -> tuple[float, float] | None:
    total_weight, weighted_sum = 0.0, 0.0
    for contrast in model.contrasts:
        if (contrast.treatment, contrast.versus) == (treatment, versus):
            sign = 1.0
        elif (contrast.treatment, contrast.versus) == (versus, treatment):
            sign = -1.0
        else:
            continue
        weight = 1 / (contrast.variance + model.tau2)
        total_weight += weight
        weighted_sum += weight * sign * contrast.log_or
    if total_weight == 0.0:
        return None
    return weighted_sum / total_weight, 1 / total_weight


def _interval(estimate: float, variance: float) -> LogInterval:
    se = math.sqrt(variance)
    return LogInterval(estimate, estimate - Z_975 * se, estimate + Z_975 * se)


def _designs(contrasts: Sequence[Contrast]) -> list[list[Contrast]]:
    by_design: dict[frozenset[str], list[Contrast]] = {}
    for _, group in groupby(contrasts, lambda c: c.study_id):
        study = list(group)
        by_design.setdefault(_treatments_of_set(study), []).extend(study)
    return list(by_design.values())


def _treatments_of_set(contrasts: Sequence[Contrast]) -> frozenset[str]:
    return frozenset(t for c in contrasts for t in (c.treatment, c.versus))


def _treatments_of(contrasts: Sequence[Contrast]) -> list[str]:
    return sorted(_treatments_of_set(contrasts))


def _within_design_tau2(designs: Sequence[Sequence[Contrast]], within_df: int) -> float:
    """DerSimonian-Laird τ² of the full design-by-treatment interaction model."""
    if within_df <= 0:
        return 0.0
    fits = [fit_graph(d, _treatments_of(d), 0.0) for d in designs]
    q = sum(f.q for f in fits)
    scale = sum(dersimonian_laird_scale(f) for f in fits)
    return max(0.0, (q - within_df) / scale)
