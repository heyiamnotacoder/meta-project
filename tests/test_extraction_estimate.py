"""A crossover trial's paired estimate, or a cluster trial's cluster-adjusted one, as the
source reports it -> the Outcome's analysis scale (#33, ADR-0022).

The model copies the estimate and its 95% CI or standard error; the arithmetic is code's
(Cochrane Handbook 6.3.1: a ratio's CI is symmetric on the log scale)."""

import math

import pytest

from meta_project.evidence import EffectMeasure
from meta_project.extraction import (
    EstimateMeasure,
    ReportedContrast,
    ReportedEstimate,
    UnusableEstimate,
    on_analysis_scale,
)


def _estimate(
    measure: EstimateMeasure,
    value: float,
    ci: tuple[float, float] | None = None,
    se: float | None = None,
) -> ReportedEstimate:
    lower, upper = ci if ci is not None else (None, None)
    return ReportedEstimate("drug", "placebo", measure, value, lower, upper, se)


def test_an_odds_ratio_and_its_ci_become_a_log_odds_ratio_and_its_se() -> None:
    contrast = on_analysis_scale(_estimate("odds_ratio", 4.1, ci=(1.9, 8.8)), "OR")

    assert isinstance(contrast, ReportedContrast)
    assert (contrast.treatment, contrast.versus, contrast.measure) == ("drug", "placebo", "OR")
    assert contrast.estimate == pytest.approx(math.log(4.1))
    assert contrast.standard_error == pytest.approx((math.log(8.8) - math.log(1.9)) / 3.92)
    assert contrast.as_reported == "odds ratio 4.1 (95% CI 1.9 to 8.8)"


@pytest.mark.parametrize(
    ("estimate", "standard_error", "as_reported"),
    [
        (_estimate("mean_difference", -1.2, se=0.4), 0.4, "mean difference -1.2 (SE 0.4)"),
        (
            _estimate("mean_difference", -1.2, ci=(-2.0, -0.4)),
            1.6 / 3.92,
            "mean difference -1.2 (95% CI -2 to -0.4)",
        ),
    ],
)
def test_a_difference_keeps_its_scale_with_the_se_given_or_from_its_ci(
    estimate: ReportedEstimate, standard_error: float, as_reported: str
) -> None:
    contrast = on_analysis_scale(estimate, "MD")

    assert isinstance(contrast, ReportedContrast)
    assert contrast.estimate == -1.2
    assert contrast.standard_error == pytest.approx(standard_error)
    assert contrast.as_reported == as_reported


@pytest.mark.parametrize(
    ("estimate", "measure", "reason"),
    [
        (_estimate("other", 2.0, ci=(1.1, 3.6)), "OR", "not an odds ratio"),
        (_estimate("mean_difference", -1.2, se=0.4), "SMD", "standardised mean differences"),
        (_estimate("odds_ratio", 4.1, se=0.4), "OR", "no 95% confidence interval"),
        (_estimate("odds_ratio", 4.1, ci=(5.0, 8.8)), "OR", "does not hold"),
        (_estimate("odds_ratio", 0.0, ci=(0.0, 8.8)), "OR", "above 0"),
        (_estimate("mean_difference", -1.2), "MD", "neither a standard error nor"),
    ],
)
def test_an_estimate_the_outcome_cannot_take_is_unusable_with_the_reason(
    estimate: ReportedEstimate, measure: EffectMeasure, reason: str
) -> None:
    unusable = on_analysis_scale(estimate, measure)

    assert isinstance(unusable, UnusableEstimate)
    assert reason in unusable.reason
