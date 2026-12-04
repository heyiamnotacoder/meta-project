"""`retrieval`: the best available text to extract a study's data from (ADR-0003).

Providers are tried in order and the first that has text for a record wins. So far:
ClinicalTrials.gov posted results, then the PubMed abstract. Open-access full text
(PMC XML, PDF via Docling, #14) slots in between as more providers.
"""

from meta_project.retrieval._abstract import PubMedAbstracts
from meta_project.retrieval._ctgov import ClinicalTrialsGovResults, RetrievalError, render_results
from meta_project.retrieval._types import (
    NoSourceTextError,
    Retriever,
    SourceText,
    SourceTextProvider,
)

__all__ = [
    "ClinicalTrialsGovResults",
    "NoSourceTextError",
    "PubMedAbstracts",
    "RetrievalError",
    "Retriever",
    "SourceText",
    "SourceTextProvider",
    "render_results",
]
