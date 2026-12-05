"""Open-access full text found through Europe PMC (ADR-0014).

One lookup per record says whether the article is in PubMed Central's open-access
collection (its JATS XML is then served by Europe PMC's API) and lists the PDFs that
Europe PMC and Unpaywall mark as open access. Only those are ever fetched: a link marked
"subscription required" or merely "free to read" is never followed, so no paywalled page
is scraped.
"""

import json
from dataclasses import dataclass
from functools import partial
from typing import Any
from urllib.parse import urlencode

from meta_project.evidence import ScreenedRecord
from meta_project.retrieval._http import Fetch, RefusedError, RetrievalError, http_get
from meta_project.retrieval._jats import JatsError, render_jats
from meta_project.retrieval._types import SourceText

REST = "https://www.ebi.ac.uk/europepmc/webservices/rest"


@dataclass(frozen=True)
class ArticleLinks:
    pmcid: str | None
    """Set when Europe PMC holds the article's full text, so its XML can be asked for."""
    pdf_urls: tuple[str, ...]
    """Open-access PDFs, Europe PMC's own first."""


class EuropePmcArticles:
    """What Europe PMC knows about each record's full text, asked once per record."""

    def __init__(self, fetch: Fetch | None = None) -> None:
        # Searches answer JSON and full text XML; an Accept of only one gets HTTP 406.
        self._fetch = fetch or partial(http_get, accept="application/json, application/xml")
        self._links: dict[str, ArticleLinks | None] = {}

    def links(self, record: ScreenedRecord) -> ArticleLinks | None:
        if record.id not in self._links:
            self._links[record.id] = self._look_up(record)
        return self._links[record.id]

    def full_text_xml(self, pmcid: str) -> bytes | None:
        return self._fetch(f"{REST}/{pmcid}/fullTextXML")

    def _look_up(self, record: ScreenedRecord) -> ArticleLinks | None:
        if record.pmid is not None:
            query = f"EXT_ID:{record.pmid} AND SRC:MED"
        elif record.doi is not None:
            query = f'DOI:"{record.doi}"'
        else:
            return None
        params = {"query": query, "resultType": "core", "format": "json", "pageSize": "5"}
        try:
            body = self._fetch(f"{REST}/search?{urlencode(params)}")
        except RefusedError:
            return None  # the same tomorrow (say, a DOI Europe PMC can't parse)
        if body is None:
            return None
        try:
            results = json.loads(body)["resultList"]["result"]
        except (ValueError, KeyError, TypeError) as error:
            raise RetrievalError(f"Europe PMC sent an unreadable answer for {record.id}") from error
        match = next((r for r in results if _is_record(r, record)), None)
        return None if match is None else _links(match)


def _is_record(result: dict[str, Any], record: ScreenedRecord) -> bool:
    if record.pmid is not None:
        return str(result.get("pmid")) == record.pmid
    return str(result.get("doi", "")).casefold() == (record.doi or "").casefold()


def _links(result: dict[str, Any]) -> ArticleLinks:
    urls = (result.get("fullTextUrlList") or {}).get("fullTextUrl") or []
    pdfs = [
        u for u in urls if u.get("availabilityCode") == "OA" and u.get("documentStyle") == "pdf"
    ]
    pdfs.sort(key=lambda u: u.get("site") != "Europe_PMC")  # stable: otherwise as listed
    pmcid = result.get("pmcid")
    return ArticleLinks(
        pmcid=str(pmcid) if pmcid and result.get("inEPMC") == "Y" else None,
        pdf_urls=tuple(str(u["url"]) for u in pdfs if u.get("url")),
    )


class PmcFullText:
    """The article's JATS XML from PubMed Central's open-access collection, as Markdown."""

    def __init__(self, articles: EuropePmcArticles) -> None:
        self._articles = articles

    def find(self, record: ScreenedRecord) -> SourceText | None:
        links = self._articles.links(record)
        if links is None or links.pmcid is None:
            return None
        try:
            xml = self._articles.full_text_xml(links.pmcid)
            text = None if xml is None else render_jats(xml)
        except (RefusedError, JatsError):
            return None  # the same tomorrow, so the next source is tried
        if text is None:
            return None
        return SourceText("pmc_xml", links.pmcid, text) if text.strip() else None
