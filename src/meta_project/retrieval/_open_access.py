"""The daily run's providers, in its order: the one place that order is set."""

from meta_project.retrieval._abstract import PubMedAbstracts
from meta_project.retrieval._ctgov import ClinicalTrialsGovResults
from meta_project.retrieval._docling import DoclingConverter
from meta_project.retrieval._europepmc import EuropePmcArticles, PmcFullText
from meta_project.retrieval._pdf import OpenAccessPdf
from meta_project.retrieval._types import Retriever
from meta_project.search import PubMedSource


def best_open_source(pubmed: PubMedSource) -> Retriever:
    """ClinicalTrials.gov posted results, PubMed Central's open-access XML, an open-access
    PDF through Docling, then the PubMed abstract (ADR-0015)."""
    articles = EuropePmcArticles()
    return Retriever(
        [
            ClinicalTrialsGovResults(),
            PmcFullText(articles),
            OpenAccessPdf(articles, DoclingConverter()),
            PubMedAbstracts(pubmed),
        ]
    )
