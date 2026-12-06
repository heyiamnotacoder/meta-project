"""Europe PMC adapter over its REST search, filtered on first index date (`FIRST_IDATE`)."""

import html
import json
import re
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from meta_project.search._http import Fetch, Throttle, http_get
from meta_project.search._types import (
    REGISTRY_ID,
    Record,
    RecordKind,
    SearchWindow,
    SourceError,
)

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PAGE_SIZE = 1000
"""The most Europe PMC returns per page."""
MAX_RESULTS = 10_000
"""A window with more hits than this is a query problem, not a day's literature."""
FETCH_BATCH = 100
"""Ids looked up in one query; each is a clause, and the query goes in the URL."""
_HEADING = re.compile(r"<h4>(.*?)</h4>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


class EuropePmcSource:
    """Searches Europe PMC by the date a record was first indexed there.

    Europe PMC holds PubMed's records too (source `MED`); those share a PMID with the
    PubMed hit and are dropped as duplicates (ADR-0007). Its preprints (source `PPR`) are
    returned marked as such, so screening can reject them with a reason.
    """

    def __init__(self, fetch: Fetch | None = None, min_interval: float = 0.1) -> None:
        self._fetch = fetch or http_get
        self._throttle = Throttle(min_interval)

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        dated = (
            f"({query}) AND FIRST_IDATE:[{window.start.isoformat()} TO {window.end.isoformat()}]"
        )
        return self._all_results(dated, f"in {window.start}..{window.end}")

    def fetch(self, native_ids: Sequence[str]) -> list[Record]:
        """The records with these ids (`<source>/<id>`, such as `MED/38000000`),
        `FETCH_BATCH` at a time."""
        wanted = set(native_ids)
        records: list[Record] = []
        for start in range(0, len(native_ids), FETCH_BATCH):
            batch = native_ids[start : start + FETCH_BATCH]
            query = " OR ".join(_by_id(native_id) for native_id in batch)
            records.extend(self._all_results(query, "for a batch of ids"))
        return [r for r in records if r.native_id in wanted]

    def _all_results(self, query: str, where: str) -> list[Record]:
        records: list[Record] = []
        cursor = "*"
        while True:
            page = self._page(query, cursor)
            try:
                hits = int(page["hitCount"])
                results = page["resultList"]["result"]
                records.extend(parse_result(result) for result in results)
                next_cursor = page.get("nextCursorMark")
            except (KeyError, TypeError, ValueError) as error:
                raise SourceError(f"Europe PMC returned an unreadable page: {error!r}") from error
            if hits > MAX_RESULTS:
                raise SourceError(
                    f"Europe PMC found {hits} records {where}, more than {MAX_RESULTS}; "
                    "check the query"
                )
            if not results or len(records) >= hits or not next_cursor or next_cursor == cursor:
                return records
            cursor = next_cursor

    def _page(self, query: str, cursor: str) -> dict[str, Any]:
        self._throttle.wait()
        params: Mapping[str, str] = {
            "query": query,
            "resultType": "core",
            "format": "json",
            "pageSize": str(PAGE_SIZE),
            "cursorMark": cursor,
        }
        try:
            page = json.loads(self._fetch(SEARCH_URL, params))
        except ValueError as error:
            raise SourceError(f"Europe PMC returned invalid JSON: {error}") from error
        if not isinstance(page, dict):
            raise SourceError("Europe PMC returned an unreadable page")
        return page


def parse_result(result: Mapping[str, Any]) -> Record:
    """One Europe PMC search result (`resultType=core`) as a `Record`."""
    source, native = str(result["source"]), str(result["id"])
    title = _plain(result.get("title", ""))
    abstract = _plain(_HEADING.sub(r"\n\1: ", result.get("abstractText", ""))).strip("\n")
    pmid = result.get("pmid")
    doi = result.get("doi")
    return Record(
        source="europepmc",
        native_id=f"{source}/{native}",
        title=title,
        abstract=abstract,
        entry_date=date.fromisoformat(result["firstIndexDate"]),
        pmid=str(pmid) if pmid else None,
        doi=str(doi) if doi else None,
        registry_ids=tuple(sorted(set(REGISTRY_ID.findall(f"{title}\n{abstract}")))),
        kind=_kind(source, result),
    )


def _kind(source: str, result: Mapping[str, Any]) -> RecordKind:
    types = result.get("pubTypeList", {}).get("pubType", [])
    if source == "PPR" or any(str(t).lower() == "preprint" for t in types):
        return "preprint"
    return "journal_article"


def _plain(marked_up: str) -> str:
    """Text without HTML markup, each line's whitespace collapsed."""
    text = html.unescape(_TAG.sub("", marked_up))
    return "\n".join(" ".join(line.split()) for line in text.split("\n") if line.strip())


def _by_id(native_id: str) -> str:
    """The query clause for one record, from its `Record.native_id`."""
    source, _, native = native_id.partition("/")
    if not source or not native:
        raise SourceError(f"not a Europe PMC record id: {native_id!r}")
    return f"(EXT_ID:{native} AND SRC:{source})"
