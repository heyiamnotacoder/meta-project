"""Each Living Meta-analysis definition picks its frequentist model (ticket #7)."""

import math
import shutil
from pathlib import Path

import pytest

from meta_project import stats
from meta_project.evidence import BayesianAnalysis, EvidenceError, EvidenceStore
from meta_project.pipeline import analyse
from meta_project.pipeline._site import model_for

DEMO = Path(__file__).resolve().parent.parent / "evidence" / "skeleton-demo"


def _store_with_model(
    tmp_path: Path, model_lines: str, framework: str = "frequentist"
) -> EvidenceStore:
    root = tmp_path / "evidence"
    shutil.copytree(DEMO, root / "skeleton-demo")
    definition = root / "skeleton-demo" / "living-meta-analysis.yaml"
    text = (
        definition.read_text()
        .replace("model:\n  effects: random\n", model_lines)
        .replace("framework: frequentist", f"framework: {framework}")
    )
    definition.write_text(text)
    return EvidenceStore(root)


@pytest.mark.parametrize(
    ("model_lines", "expected"),
    [
        ("model:\n  effects: random\n", stats.FrequentistModel("random")),
        (
            "model:\n  effects: random\n  style: stata-reml\n",
            stats.FrequentistModel("random", style="stata-reml"),
        ),
    ],
    ids=["netmeta by default", "stata-reml"],
)
def test_the_definition_picks_the_model_every_outcome_is_fitted_with(
    tmp_path: Path, model_lines: str, expected: stats.FrequentistModel
) -> None:
    store = _store_with_model(tmp_path, model_lines)

    analysed = analyse(store.load("skeleton-demo"))

    for outcome in analysed.outcomes:
        assert outcome.fit == stats.fit(outcome.network, expected)


def test_an_unknown_model_style_is_refused(tmp_path: Path) -> None:
    store = _store_with_model(tmp_path, "model:\n  effects: random\n  style: sas\n")

    with pytest.raises(EvidenceError, match=r"model\.style"):
        store.load("skeleton-demo")


REPO = DEMO.parent.parent
SEED_PRIORS = """\
model:
  effects: random
  random_seed: 1
  priors:
    binary:
      om_scale: 0.2
      heterogeneity: {variance: lognormal, meanlog: -2.99, sdlog: 1.74}
"""


def test_a_bayesian_definition_can_set_the_seeds_own_priors_by_outcome_kind(
    tmp_path: Path,
) -> None:
    store = _store_with_model(tmp_path, SEED_PRIORS, framework="bayesian")
    definition = store.load("skeleton-demo").definition
    binary = next(o for o in definition.outcomes if o.kind == "binary")

    model = model_for(definition.analysis, binary)

    assert model == stats.BayesianModel(
        "random",
        1,
        priors=stats.BayesianPriors(0.2, stats.LogNormalVariance(meanlog=-2.99, sdlog=1.74)),
    )


def test_the_systemic_seeds_priors_are_its_published_code_s() -> None:
    # mtc.model(..., hy.prior = mtc.hy.prior("var", "dlnorm", -2.99, 1/1.74^2),
    #           om.scale = (log(30)/1.96)^2/15) for every binary Outcome; gemtc's defaults
    # for continuous ones.
    definition = EvidenceStore(REPO / "evidence").load("systemic-ad").definition

    assert isinstance(definition.analysis, BayesianAnalysis)
    assert set(definition.analysis.priors) == {"binary"}
    for outcome in (o for o in definition.outcomes if o.kind == "binary"):
        model = model_for(definition.analysis, outcome)
        assert isinstance(model, stats.BayesianModel)
        assert model.priors == stats.BayesianPriors(
            pytest.approx((math.log(30) / 1.96) ** 2 / 15, abs=1e-12),  # type: ignore[arg-type]
            stats.LogNormalVariance(-2.99, 1.74),
        )


@pytest.mark.parametrize(
    ("framework", "priors"),
    [
        ("frequentist", "  priors: {binary: {om_scale: 0.2}}\n"),
        ("bayesian", "  random_seed: 1\n  priors: {dichotomous: {om_scale: 0.2}}\n"),
        ("bayesian", "  random_seed: 1\n  priors: {binary: {heterogeneity: {variance: gamma}}}\n"),
        ("bayesian", "  random_seed: 1\n  priors: {binary: 0.2}\n"),
        (
            "bayesian",
            "  random_seed: 1\n  priors: {binary: {heterogeneity:"
            " {variance: lognormal, meanlog: -2.99, sdlog: 0}}}\n",
        ),
    ],
    ids=["frequentist", "unknown-kind", "unknown-prior", "not-a-mapping", "zero-sdlog"],
)
def test_malformed_priors_are_refused(tmp_path: Path, framework: str, priors: str) -> None:
    store = _store_with_model(tmp_path, "model:\n  effects: random\n" + priors, framework)

    with pytest.raises(EvidenceError, match=r"model\."):
        store.load("skeleton-demo")
