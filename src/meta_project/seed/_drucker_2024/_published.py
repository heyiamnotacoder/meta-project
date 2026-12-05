"""The systemic Seed's published pooled estimates: the league tables of its Supplement 2."""

from collections.abc import Mapping
from pathlib import Path

from meta_project.evidence import EvidenceError, LivingMetaAnalysisDefinition
from meta_project.seed._types import Published


def published_drucker_2024(
    folder: Path, definition: LivingMetaAnalysisDefinition
) -> Mapping[str, Published]:
    """Not read yet: Seed Reproduction for this Seed needs the Seed's own priors in the
    Bayesian engine first (#10, part 2)."""
    raise EvidenceError(
        f"{definition.id}: the Seed's published estimates are not read yet (#10, part 2)"
    )
