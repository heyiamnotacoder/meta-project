"""Run a Search Strategy's queries and keep each record once."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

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
    hits = _run(queries, sources, window)
    seen = already_screened.copy()
    found: list[Record] = []
    for record in sorted(hits, key=lambda r: PRECEDENCE.index(r.kind)):
        if not seen.has_seen(record):
            found.append(record)
            seen.add(record.identity)
    return tuple(found)


def find_all_records(
    queries: Mapping[str, str],
    sources: Mapping[str, SearchSource],
    windows: Sequence[SearchWindow],
) -> tuple[Record, ...]:
    """Every distinct record `queries` find in `windows`, as one sitting with nothing
    screened yet: a Record Snapshot (#91).

    A record found by several sources, or in several windows, is kept once, by the daily
    search's rules (ADR-0007): the same key, PMID or DOI is the same record, and the
    journal article is kept over its preprint. Unlike the daily search, a Registry Result
    is kept even when an article names its registry ID: only screening can tell whether
    the article reports that trial or merely cites it, and the daily run screens such a
    Registry Result once the article is excluded. So the snapshot holds every record the
    daily run could come to screen.
    """
    hits = [record for window in windows for record in _run(queries, sources, window)]
    seen = SeenRecords()
    found: list[Record] = []
    for record in sorted(hits, key=lambda r: PRECEDENCE.index(r.kind)):
        if not seen.has_seen(record):
            found.append(record)
            # An article's registry IDs say which trials it names, not which it reports.
            seen.add(replace(record.identity, registry_ids=()))
    return tuple(found)


def _run(
    queries: Mapping[str, str], sources: Mapping[str, SearchSource], window: SearchWindow
) -> list[Record]:
    hits: list[Record] = []
    for source_name, query in queries.items():
        source = sources.get(source_name)
        if source is None:
            raise SourceError(f"no search adapter for source {source_name!r}")
        hits.extend(source.search(query, window))
    return hits
