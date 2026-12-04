"""The frequentist engine (ADR-0002), in the style the model specification picks:

- `netmeta`: graph-theoretical NMA with DerSimonian-Laird τ², matching R `netmeta`.
- `stata-reml`: contrast-based multivariate NMA with REML τ², matching Stata
  `network`/`mvmeta` (the Cochrane topical atopic dermatitis Seed's model).

Both fill the same `NetworkFit`. With common effects they give the same estimates; they
differ in τ², in which studies they can pool, and in how they check consistency.
"""

from meta_project.stats._frequentist._contributions import comparison_evidence
from meta_project.stats._frequentist._netmeta import fit_netmeta
from meta_project.stats._frequentist._stata import fit_stata_reml
from meta_project.stats._types import BinaryNetwork, FrequentistModel, NetworkFit

__all__ = ["comparison_evidence", "fit_frequentist"]


def fit_frequentist(network: BinaryNetwork, model: FrequentistModel) -> NetworkFit:
    match model.style:
        case "netmeta":
            return fit_netmeta(network, model.effects)
        case "stata-reml":
            return fit_stata_reml(network, model.effects)
