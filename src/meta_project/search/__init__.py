"""`search`: date-windowed queries that return records not yet screened (ADR-0003).

One adapter per source. So far only PubMed (#11); Europe PMC and ClinicalTrials.gov
arrive with #13, along with deduplication across sources. PubMed also answers the daily
check for retractions and expressions of concern on Included Studies (#17).
"""

from meta_project.search._find import find_new_records
from meta_project.search._pubmed import PubMedSource
from meta_project.search._types import (
    NoticeKind,
    NoticeSource,
    PublicationNotice,
    Record,
    SearchSource,
    SearchWindow,
    SourceError,
)
from meta_project.search._window import WINDOW_DAYS, search_windows

__all__ = [
    "WINDOW_DAYS",
    "NoticeKind",
    "NoticeSource",
    "PubMedSource",
    "PublicationNotice",
    "Record",
    "SearchSource",
    "SearchWindow",
    "SourceError",
    "find_new_records",
    "search_windows",
]
