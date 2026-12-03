"""Search hits and the source interface."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol


class SourceError(RuntimeError):
    """A search source failed or answered with something we cannot read."""


@dataclass(frozen=True)
class SearchWindow:
    """Inclusive range of entry dates (PubMed EDAT) to search."""

    start: date
    end: date


@dataclass(frozen=True)
class Record:
    """One search hit, with what screening needs to judge it."""

    source: str
    native_id: str
    """The source's own id, such as a PMID."""
    title: str
    abstract: str
    entry_date: date
    pmid: str | None = None
    doi: str | None = None
    registry_ids: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        """Stable id across runs, the key of the Screening Ledger: `<source>:<native id>`."""
        return f"{self.source}:{self.native_id}"


class SearchSource(Protocol):
    def search(self, query: str, window: SearchWindow) -> list[Record]:
        """Every record matching `query` whose entry date falls in `window`."""
        ...
