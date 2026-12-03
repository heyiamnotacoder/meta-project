"""Run a Search Strategy's queries and keep only records not screened before."""

from collections.abc import Mapping

from meta_project.search._duplicates import SeenRecords
from meta_project.search._types import Record, RecordKind, SearchSource, SearchWindow, SourceError

PRECEDENCE: tuple[RecordKind, ...] = ("journal_article", "preprint", "registry_result")
"""Which report of a trial is kept when one window finds several: its article first."""


def find_new_records(
    queries: Mapping[str, str],
    sources: Mapping[str, SearchSource],
    window: SearchWindow,
    already_screened: SeenRecords,
) -> tuple[Record, ...]:
    """Records found by `queries` (source name -> query) that repeat nothing in
    `already_screened`, nor each other (ADR-0007).

    Journal articles come first, then preprints, then Registry Results, each in the order
    the sources returned them; so a trial found in every source is kept as its article.
    """
    hits: list[Record] = []
    for source_name, query in queries.items():
        source = sources.get(source_name)
        if source is None:
            raise SourceError(f"no search adapter for source {source_name!r}")
        hits.extend(source.search(query, window))
    seen = already_screened.copy()
    found: list[Record] = []
    for record in sorted(hits, key=lambda r: PRECEDENCE.index(r.kind)):
        if not seen.has_seen(record):
            found.append(record)
            seen.add(record.identity)
    return tuple(found)
