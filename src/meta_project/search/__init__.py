"""`search`: date-windowed queries that return records not yet screened (ADR-0003).

One adapter per source: PubMed, Europe PMC and ClinicalTrials.gov. Hits that repeat a
screened record, or each other, are dropped by DOI, PMID and registry ID (ADR-0007).
PubMed also answers the daily check for retractions and expressions of concern on
Included Studies (#17).
"""

from meta_project.search._clinicaltrials import ClinicalTrialsGovSource
from meta_project.search._duplicates import SeenRecords
from meta_project.search._europepmc import EuropePmcSource
from meta_project.search._find import find_all_records, find_new_records
from meta_project.search._pubmed import PubMedSource
from meta_project.search._types import (
    RECORD_KINDS,
    NoticeKind,
    NoticeSource,
    PublicationNotice,
    Record,
    RecordFetcher,
    RecordIdentity,
    RecordKind,
    SearchSource,
    SearchWindow,
    SourceError,
)
from meta_project.search._window import WINDOW_DAYS, search_windows

__all__ = [
    "RECORD_KINDS",
    "WINDOW_DAYS",
    "ClinicalTrialsGovSource",
    "EuropePmcSource",
    "NoticeKind",
    "NoticeSource",
    "PubMedSource",
    "PublicationNotice",
    "Record",
    "RecordFetcher",
    "RecordIdentity",
    "RecordKind",
    "SearchSource",
    "SearchWindow",
    "SeenRecords",
    "SourceError",
    "find_all_records",
    "find_new_records",
    "search_windows",
]
