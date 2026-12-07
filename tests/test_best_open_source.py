"""The daily run and the back-test read the same sources, in the same order (ADR-0008:
the back-test scores the daily run itself)."""

from meta_project import retrieval
from meta_project.benchmark import _cli as benchmark_cli
from meta_project.pipeline import _cli as pipeline_cli
from meta_project.search import PubMedSource


def test_full_text_comes_before_the_abstract() -> None:
    providers = retrieval.best_open_source(PubMedSource()).providers

    assert [type(p).__name__ for p in providers] == [
        "ClinicalTrialsGovResults",
        "PmcFullText",
        "OpenAccessPdf",
        "PubMedAbstracts",
    ]


def test_both_command_lines_build_their_retriever_the_same_way() -> None:
    for cli in (benchmark_cli, pipeline_cli):
        assert cli.best_open_source is retrieval.best_open_source
