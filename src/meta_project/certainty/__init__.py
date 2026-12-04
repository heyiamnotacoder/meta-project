"""`certainty`: how far to trust each comparison of an Outcome's network (ADR-0012).

Fixed rules after CINeMA, read from a `stats` fit, the evidence each estimate rests on and
the RoB 2 judgement of each study. No model is involved, so the same evidence always gets
the same rating.
"""

from meta_project.certainty._rate import (
    RANGE_OF_EQUIVALENCE,
    CertaintyLevel,
    ComparisonCertainty,
    Concern,
    DomainRating,
    rate_certainty,
)

__all__ = [
    "RANGE_OF_EQUIVALENCE",
    "CertaintyLevel",
    "ComparisonCertainty",
    "Concern",
    "DomainRating",
    "rate_certainty",
]
