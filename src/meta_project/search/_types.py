"""Search hits and the source interface."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol, get_args

RecordKind = Literal["journal_article", "preprint", "registry_result"]
"""What a hit reports (ADR-0007). A `registry_result` is a ClinicalTrials.gov entry with
posted results. Preprints are never evidence."""
RECORD_KINDS: tuple[RecordKind, ...] = get_args(RecordKind)

REGISTRY_ID = re.compile(r"\bNCT\d{8}\b")
"""A ClinicalTrials.gov registry ID, as it appears in titles and abstracts."""


class SourceError(RuntimeError):
    """A search source failed or answered with something we cannot read."""


@dataclass(frozen=True)
class SearchWindow:
    """Inclusive range of the dates a source searches on: PubMed's entry date (EDAT),
    Europe PMC's first index date, or ClinicalTrials.gov's last update post date."""

    start: date
    end: date


@dataclass(frozen=True)
class RecordIdentity:
    """The identifiers that tell whether two hits report the same thing (ADR-0007)."""

    key: str
    """`<source>:<native id>`, the key of the Screening Ledger."""
    kind: RecordKind
    pmid: str | None
    doi: str | None
    registry_ids: tuple[str, ...]
    excluded: bool = False
    """Screened and excluded. Its registry IDs may only be trials it cites, so it never
    stands for a trial's Registry Result."""


@dataclass(frozen=True)
class Record:
    """One search hit, with what screening needs to judge it."""

    source: str
    native_id: str
    """The source's own id, such as a PMID."""
    title: str
    abstract: str
    entry_date: date
    """The date the source searched on (see `SearchWindow`)."""
    pmid: str | None = None
    doi: str | None = None
    registry_ids: tuple[str, ...] = ()
    kind: RecordKind = "journal_article"

    @property
    def id(self) -> str:
        """Stable id across runs, the key of the Screening Ledger: `<source>:<native id>`."""
        return f"{self.source}:{self.native_id}"

    @property
    def identity(self) -> RecordIdentity:
        return RecordIdentity(self.id, self.kind, self.pmid, self.doi, self.registry_ids)


class SearchSource(Protocol):
    def search(self, query: str, window: SearchWindow) -> list[Record]:
        """Every record matching `query` whose search date falls in `window`."""
        ...


class RecordFetcher(Protocol):
    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        """The records with these ids (`Record.native_id`), as the source gives them now.
        An id the source no longer has is left out."""
        ...


NoticeKind = Literal["retraction", "expression_of_concern"]


@dataclass(frozen=True)
class PublicationNotice:
    """A retraction or expression of concern published about an article."""

    pmid: str
    """The article the notice is about."""
    kind: NoticeKind
    notice: str
    """The notice's citation, as the source gives it."""


class NoticeSource(Protocol):
    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        """Every retraction or expression of concern on the articles `pmids`."""
        ...
