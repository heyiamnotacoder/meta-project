"""Run a Search Strategy's queries and keep only records not screened before."""

from collections.abc import Collection, Mapping

from meta_project.search._types import Record, SearchSource, SearchWindow, SourceError


def find_new_records(
    queries: Mapping[str, str],
    sources: Mapping[str, SearchSource],
    window: SearchWindow,
    already_screened: Collection[str],
) -> tuple[Record, ...]:
    """Records found by `queries` (source name -> query) that are not in `already_screened`.

    Each record appears once, in the order the sources returned them.
    """
    found: dict[str, Record] = {}
    for source_name, query in queries.items():
        source = sources.get(source_name)
        if source is None:
            raise SourceError(f"no search adapter for source {source_name!r}")
        for record in source.search(query, window):
            if record.id not in already_screened and record.id not in found:
                found[record.id] = record
    return tuple(found.values())
