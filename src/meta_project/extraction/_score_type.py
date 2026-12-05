"""Change-from-baseline and follow-up scores of a continuous Outcome (ADR-0016).

A trial may report the other score type than the Outcome's definition. The Maintainer
chose to pool it for an MD, as the Cochrane Handbook allows (section 10.5.2), saying so
in the study's provenance; an SMD never mixes the two, so the Maintainer decides it as an
Outcome definition mismatch.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_args

Score = Literal["change_from_baseline", "follow_up"]
SCORES: tuple[Score, ...] = get_args(Score)
_NAMES: dict[Score, str] = {
    "change_from_baseline": "change-from-baseline scores",
    "follow_up": "follow-up scores",
}


@dataclass(frozen=True)
class OtherScore:
    """A continuous Outcome reported as `score`, the other type than its definition's."""

    score: Score

    @property
    def defined(self) -> str:
        return next(name for score, name in _NAMES.items() if score != self.score)

    def pooled(self) -> str:
        """The clause for the provenance of an MD Outcome that pools it."""
        return (
            f"{_NAMES[self.score]} pooled with {self.defined}, as an MD may "
            "(Cochrane Handbook 10.5.2)"
        )

    def mismatch(self, outcome: str, arms: object) -> dict[str, Any]:
        """An SMD Outcome's data as an Outcome definition mismatch, in the shape the model
        answers one in."""
        return {
            "outcome": outcome,
            "reported_as": _NAMES[self.score],
            "why": (
                f"The Outcome is defined as {self.defined}, and an SMD can't pool the two "
                "(Cochrane Handbook 10.5.2)."
            ),
            "arms": arms,
        }


def other_score(raw: object) -> OtherScore | None:
    """The other score type a continuous Outcome's answer reports, if it does."""
    if not isinstance(raw, Mapping) or raw.get("score_differs") is not True:
        return None
    score = raw.get("score")
    return OtherScore(score) if score in SCORES else None
