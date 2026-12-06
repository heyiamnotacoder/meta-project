"""Change-from-baseline and follow-up scores of a continuous Outcome (ADR-0016).

A trial may report the other score type than the Outcome's definition. The Maintainer
chose to pool it for an MD, as the Cochrane Handbook allows (section 10.5.2), saying so
in the study's provenance; an SMD never mixes the two, so the Maintainer decides it as an
Outcome definition mismatch.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, get_args

Score = Literal["change_from_baseline", "follow_up"]
SCORES: tuple[Score, ...] = get_args(Score)
_NAMES: dict[Score, str] = {
    "change_from_baseline": "change-from-baseline scores",
    "follow_up": "follow-up scores",
}
_OTHER: dict[Score, Score] = {
    "change_from_baseline": "follow_up",
    "follow_up": "change_from_baseline",
}


@dataclass(frozen=True)
class OtherScore:
    """A continuous Outcome reported as `score`, the other type than its definition's."""

    score: Score

    def pooled(self) -> str:
        """The clause for the provenance of an MD Outcome that pools it."""
        return (
            f"{self.reported_as} pooled with {_NAMES[_OTHER[self.score]]}, as an MD may "
            "(Cochrane Handbook 10.5.2)"
        )

    @property
    def reported_as(self) -> str:
        return _NAMES[self.score]

    @property
    def why(self) -> str:
        """Why an SMD Outcome's data of this score type goes to the Maintainer."""
        return (
            f"The Outcome is defined as {_NAMES[_OTHER[self.score]]}, and an SMD can't pool "
            "the two (Cochrane Handbook 10.5.2)."
        )


def other_score(raw: object) -> OtherScore | None:
    """The other score type a continuous Outcome's answer reports, if it does."""
    if not isinstance(raw, Mapping) or raw.get("score_differs") is not True:
        return None
    score = raw.get("score")
    return OtherScore(score) if score in SCORES else None
