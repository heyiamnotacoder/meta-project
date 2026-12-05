"""P-scores (Rücker & Schwarzer 2015), as R `netmeta::netrank`."""

import math
from collections.abc import Callable, Sequence

from meta_project.stats._types import Direction, Ranking, RankScore

EffectFn = Callable[[str, str], tuple[float, float]]
"""(treatment, versus) -> (estimate on the analysis scale, variance)."""


def p_scores(treatments: Sequence[str], effect: EffectFn, better: Direction) -> Ranking:
    """Mean certainty that each Treatment is better than each other one. Best first."""
    sign = 1.0 if better == "higher" else -1.0
    scores = []
    for treatment in treatments:
        certainties = []
        for other in treatments:
            if other == treatment:
                continue
            estimate, variance = effect(treatment, other)
            certainties.append(_normal_cdf(sign * estimate / math.sqrt(variance)))
        score = sum(certainties) / len(certainties) if certainties else 1.0
        scores.append(RankScore(treatment=treatment, score=score))
    return Ranking(method="P-score", scores=tuple(sorted(scores, key=lambda s: -s.score)))


def _normal_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2))
