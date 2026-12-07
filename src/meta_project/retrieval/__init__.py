"""`retrieval`: the best available text to extract a study's data from (ADR-0003, ADR-0015).

Providers are tried in order and the first that has text for a record wins:
ClinicalTrials.gov posted results, PubMed Central's open-access XML, an open-access PDF
converted to Markdown by Docling (CPU, no OCR), then the PubMed abstract. Only sources
marked open access are fetched; a paywalled page never is.
"""

from meta_project.retrieval._abstract import PubMedAbstracts
from meta_project.retrieval._ctgov import ClinicalTrialsGovResults, render_results
from meta_project.retrieval._docling import DoclingConverter
from meta_project.retrieval._europepmc import EuropePmcArticles, PmcFullText
from meta_project.retrieval._http import RefusedError, RetrievalError
from meta_project.retrieval._jats import render_jats
from meta_project.retrieval._open_access import best_open_source
from meta_project.retrieval._pdf import OpenAccessPdf, PdfConversionError, PdfConverter
from meta_project.retrieval._types import (
    NoSourceTextError,
    Retriever,
    SourceText,
    SourceTextProvider,
)

__all__ = [
    "ClinicalTrialsGovResults",
    "DoclingConverter",
    "EuropePmcArticles",
    "NoSourceTextError",
    "OpenAccessPdf",
    "PdfConversionError",
    "PdfConverter",
    "PmcFullText",
    "PubMedAbstracts",
    "RefusedError",
    "RetrievalError",
    "Retriever",
    "SourceText",
    "SourceTextProvider",
    "best_open_source",
    "render_jats",
    "render_results",
]
