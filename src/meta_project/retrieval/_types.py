"""Source text and the providers that find it."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from meta_project.evidence import ScreenedRecord, SourceKind


class NoSourceTextError(LookupError):
    """No provider has any text for this record."""


@dataclass(frozen=True)
class SourceText:
    """The text an extraction reads, and where it came from."""

    kind: SourceKind
    ref: str
    """Where the text is, such as `NCT06130566` or `pubmed:39018058`."""
    text: str


class SourceTextProvider(Protocol):
    def find(self, record: ScreenedRecord) -> SourceText | None:
        """This provider's text for `record`, or None when it has none."""
        ...


class Retriever:
    """Tries each provider in order; the first with text for a record wins."""

    def __init__(self, providers: Sequence[SourceTextProvider]) -> None:
        self._providers = tuple(providers)

    def retrieve(self, record: ScreenedRecord) -> SourceText:
        for provider in self._providers:
            if (found := provider.find(record)) is not None:
                return found
        raise NoSourceTextError(f"no source text for {record.id}")
