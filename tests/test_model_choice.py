"""Each Living Meta-analysis definition picks its frequentist model (ticket #7)."""

import shutil
from pathlib import Path

import pytest

from meta_project import stats
from meta_project.evidence import EvidenceError, EvidenceStore
from meta_project.pipeline import analyse

DEMO = Path(__file__).resolve().parent.parent / "evidence" / "skeleton-demo"


def _store_with_model(tmp_path: Path, model_lines: str) -> EvidenceStore:
    root = tmp_path / "evidence"
    shutil.copytree(DEMO, root / "skeleton-demo")
    definition = root / "skeleton-demo" / "living-meta-analysis.yaml"
    text = definition.read_text().replace("model:\n  effects: random\n", model_lines)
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
