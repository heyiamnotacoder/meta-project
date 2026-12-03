"""PubMed adapter over NCBI E-utilities: `esearch` by entry date, then `efetch` the records."""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Mapping, Sequence
from datetime import date

from meta_project.search._types import (
    NoticeKind,
    PublicationNotice,
    Record,
    SearchWindow,
    SourceError,
)

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
MAX_RESULTS = 10_000
"""E-utilities returns at most this many ids per search; a bigger window must be split."""
FETCH_BATCH = 200
REGISTRY_ID = re.compile(r"\bNCT\d{8}\b")
NOTICE_KINDS: Mapping[str, NoticeKind] = {
    "RetractionIn": "retraction",
    "PartialRetractionIn": "retraction",
    "ExpressionOfConcernIn": "expression_of_concern",
}
"""PubMed's `CommentsCorrections` link types that point from an article to a notice on it."""

Fetch = Callable[[str, Mapping[str, str]], bytes]
"""POST form `params` to `url` and return the response body."""


class PubMedSource:
    """Searches PubMed by Entrez date (EDAT), the date a record entered PubMed."""

    def __init__(
        self,
        fetch: Fetch | None = None,
        api_key: str | None = None,
        min_interval: float | None = None,
    ) -> None:
        self._fetch = fetch or _http_post
        self._api_key = api_key
        # NCBI allows 3 requests a second without an API key and 10 with one.
        self._min_interval = (
            min_interval if min_interval is not None else (0.11 if api_key else 0.34)
        )
        self._last_request = 0.0

    def search(self, query: str, window: SearchWindow) -> list[Record]:
        pmids = self._search_ids(query, window)
        records: list[Record] = []
        for start in range(0, len(pmids), FETCH_BATCH):
            records.extend(self._fetch_records(pmids[start : start + FETCH_BATCH]))
        return records

    def publication_notices(self, pmids: Sequence[str]) -> list[PublicationNotice]:
        notices: list[PublicationNotice] = []
        for start in range(0, len(pmids), FETCH_BATCH):
            for article in self._fetch_articles(pmids[start : start + FETCH_BATCH]):
                notices.extend(parse_notices(article))
        return notices

    def _search_ids(self, query: str, window: SearchWindow) -> list[str]:
        body = self._call(
            "esearch.fcgi",
            {
                "db": "pubmed",
                "term": query,
                "datetype": "edat",
                "mindate": window.start.strftime("%Y/%m/%d"),
                "maxdate": window.end.strftime("%Y/%m/%d"),
                "retmax": str(MAX_RESULTS),
                "retmode": "json",
            },
        )
        try:
            result = json.loads(body)["esearchresult"]
            count, ids = int(result["count"]), [str(i) for i in result["idlist"]]
        except (KeyError, TypeError, ValueError) as error:
            raise SourceError(f"PubMed esearch returned an unreadable answer: {error!r}") from error
        if count > len(ids):
            raise SourceError(
                f"PubMed found {count} records in {window.start}..{window.end}, more than one "
                f"search returns ({MAX_RESULTS}); search a shorter window"
            )
        return ids

    def _fetch_records(self, pmids: Sequence[str]) -> list[Record]:
        return [parse_article(article) for article in self._fetch_articles(pmids)]

    def _fetch_articles(self, pmids: Sequence[str]) -> list[ElementTree.Element]:
        body = self._call("efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
        try:
            root = ElementTree.fromstring(body)
        except ElementTree.ParseError as error:
            raise SourceError(f"PubMed efetch returned invalid XML: {error}") from error
        return list(root.iter("PubmedArticle"))

    def _call(self, endpoint: str, params: Mapping[str, str]) -> bytes:
        wait = self._last_request + self._min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()
        full = {**params, "tool": "meta-project"}
        if self._api_key:
            full["api_key"] = self._api_key
        return self._fetch(f"{EUTILS}/{endpoint}", full)


def parse_article(article: ElementTree.Element) -> Record:
    """One `<PubmedArticle>` as a `Record`."""
    pmid = _text(article.find("MedlineCitation/PMID"))
    if not pmid:
        raise SourceError("PubMed record without a PMID")
    abstract = "\n".join(
        f"{part.get('Label')}: {_text(part)}" if part.get("Label") else _text(part)
        for part in article.iterfind("MedlineCitation/Article/Abstract/AbstractText")
    )
    banks = [
        _text(number)
        for bank in article.iterfind("MedlineCitation/Article/DataBankList/DataBank")
        if _text(bank.find("DataBankName")) == "ClinicalTrials.gov"
        for number in bank.iterfind("AccessionNumberList/AccessionNumber")
    ]
    return Record(
        source="pubmed",
        native_id=pmid,
        title=_text(article.find("MedlineCitation/Article/ArticleTitle")),
        abstract=abstract,
        entry_date=_entry_date(article, pmid),
        pmid=pmid,
        # Only the article's own ids: the reference list carries the DOIs of cited papers.
        doi=next(
            (
                _text(i)
                for i in article.iterfind("PubmedData/ArticleIdList/ArticleId")
                if i.get("IdType") == "doi"
            ),
            None,
        ),
        registry_ids=tuple(sorted({*banks, *REGISTRY_ID.findall(abstract)})),
    )


def parse_notices(article: ElementTree.Element) -> list[PublicationNotice]:
    """The retractions and expressions of concern that PubMed links to this article."""
    pmid = _text(article.find("MedlineCitation/PMID"))
    notices = []
    for link in article.iterfind("MedlineCitation/CommentsCorrectionsList/CommentsCorrections"):
        kind = NOTICE_KINDS.get(link.get("RefType", ""))
        if kind is None:
            continue
        citation = _text(link.find("RefSource"))
        notice_pmid = _text(link.find("PMID"))
        notices.append(
            PublicationNotice(
                pmid=pmid,
                kind=kind,
                notice=f"{citation} (PMID {notice_pmid})" if notice_pmid else citation,
            )
        )
    return notices


def _entry_date(article: ElementTree.Element, pmid: str) -> date:
    for status in article.iterfind("PubmedData/History/PubMedPubDate"):
        if status.get("PubStatus") == "entrez":
            return date(
                int(_text(status.find("Year"))),
                int(_text(status.find("Month"))),
                int(_text(status.find("Day"))),
            )
    raise SourceError(f"PubMed record {pmid} has no entry (Entrez) date")


def _text(element: ElementTree.Element | None) -> str:
    """All text inside `element`, including inline markup such as <i>, whitespace collapsed."""
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


def _http_post(url: str, params: Mapping[str, str], attempts: int = 4) -> bytes:
    data = urllib.parse.urlencode(params).encode()
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=60) as r:
                body: bytes = r.read()
                return body
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise SourceError(f"{url} answered HTTP {error.code}") from error
        except urllib.error.URLError as error:
            if attempt == attempts - 1:
                raise SourceError(f"{url} unreachable: {error.reason}") from error
        time.sleep(2**attempt)
    raise AssertionError("unreachable")
