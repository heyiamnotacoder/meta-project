"""Which studies each network estimate rests on, for the certainty rules (ADR-0012).

Every comparison's network estimate is a linear combination of the within-study contrasts
of the graph-theoretical model: estimate(i vs j) = (row i - row j of L⁺B'W) · y. A study's
share of the estimate is the sum of the absolute coefficients on its contrasts, over the
sum for all contrasts (as Stata's `netweight` does). The model is the `netmeta` one, with
the same effects as the fit, whichever engine fitted the network, as CINeMA does.
"""

import math
from itertools import combinations

import numpy as np

from meta_project.stats._frequentist._contrasts import Contrast, no_events_rule, study_contrasts
from meta_project.stats._frequentist._graph import (
    degrees_of_freedom,
    dersimonian_laird_tau2,
    fit_graph,
)
from meta_project.stats._network import pooled_network
from meta_project.stats._types import (
    BinaryNetwork,
    ComparisonEvidence,
    Effects,
    StudyEstimate,
)

__all__ = ["comparison_evidence"]

_NO_SHARE = 1e-10
"""Shares below this are rounding error, not a contribution."""


def comparison_evidence(network: BinaryNetwork, effects: Effects) -> tuple[ComparisonEvidence, ...]:
    """Each pair of pooled Treatments once, the later one (in reference-first order) vs the
    earlier: every study's share of its network estimate, and the studies that compare the
    two directly. Raises like `fit` when nothing can be pooled."""
    pooled = pooled_network(network, engine_rule=no_events_rule)
    treatments = pooled.treatments
    contrasts = tuple(c for study in pooled.studies for c in study_contrasts(study))
    common = fit_graph(contrasts, treatments, tau2=0.0)
    if effects == "common":
        fitted = common
    else:
        tau2 = dersimonian_laird_tau2(common, degrees_of_freedom(contrasts, len(treatments)))
        fitted = fit_graph(contrasts, treatments, tau2)
    # potentials = L⁺B'W · y, so each row holds one Treatment's coefficient on each contrast.
    coefficients = fitted.laplacian_pinv @ fitted.design.T * fitted.weights
    study_ids = [c.study_id for c in contrasts]

    found = []
    for i, j in combinations(range(len(treatments)), 2):
        versus, treatment = treatments[i], treatments[j]
        weight = np.abs(coefficients[j] - coefficients[i])
        shares: dict[str, float] = {}
        for study_id, w in zip(study_ids, weight, strict=True):
            shares[study_id] = shares.get(study_id, 0.0) + float(w)
        total = sum(shares.values())
        found.append(
            ComparisonEvidence(
                treatment=treatment,
                versus=versus,
                contributions={s: w / total for s, w in shares.items() if w / total > _NO_SHARE},
                direct=tuple(
                    d for c in contrasts if (d := _oriented(c, treatment, versus)) is not None
                ),
            )
        )
    return tuple(found)


def _oriented(contrast: Contrast, treatment: str, versus: str) -> StudyEstimate | None:
    """The study's own log OR of `treatment` vs `versus`, if it compares the two."""
    if (contrast.treatment, contrast.versus) == (treatment, versus):
        sign = 1.0
    elif (contrast.treatment, contrast.versus) == (versus, treatment):
        sign = -1.0
    else:
        return None
    return StudyEstimate(contrast.study_id, sign * contrast.log_or, math.sqrt(contrast.variance))
