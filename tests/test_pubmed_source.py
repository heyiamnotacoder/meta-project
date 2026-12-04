"""The PubMed adapter, against made-up E-utilities answers (no network)."""

import json
import xml.etree.ElementTree as ElementTree
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from meta_project.search import PublicationNotice, PubMedSource, Record, SearchWindow
from meta_project.search._pubmed import parse_article

EFETCH = (Path(__file__).parent / "fixtures" / "pubmed" / "efetch.xml").read_bytes()


def test_searches_by_entry_date_and_reads_each_record() -> None:
    requests: list[tuple[str, Mapping[str, str]]] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        requests.append((url, params))
        if url.endswith("esearch.fcgi"):
            answer = {"esearchresult": {"count": "2", "idlist": ["90000001", "90000003"]}}
            return json.dumps(answer).encode()
        return EFETCH

    source = PubMedSource(fetch=fetch, min_interval=0)
    window = SearchWindow(start=date(2026, 11, 1), end=date(2026, 12, 3))

    records = source.search("test condition AND randomized[tiab]", window)

    search_params = requests[0][1]
    assert (search_params["datetype"], search_params["mindate"], search_params["maxdate"]) == (
        "edat",
        "2026/11/01",
        "2026/12/03",
    )
    assert requests[1][1]["id"] == "90000001,90000003"
    assert records == [
        Record(
            source="pubmed",
            native_id="90000001",
            title=(
                "Alfadrug versus placebo in moderate-to-severe test condition: a randomised trial."
            ),
            abstract=(
                "BACKGROUND: Alfadrug blocks a made-up pathway.\n"
                "METHODS: A double-blind, placebo-controlled trial (NCT90000002)."
            ),
            entry_date=date(2026, 11, 29),
            pmid="90000001",
            doi="10.9999/alfa.1",
            registry_ids=("NCT90000001", "NCT90000002"),
        ),
        Record(
            source="pubmed",
            native_id="90000003",
            title="A narrative review of the test condition.",
            abstract="",
            entry_date=date(2026, 12, 1),
            pmid="90000003",
        ),
    ]


def test_reads_retraction_and_expression_of_concern_notices_and_ignores_comments() -> None:
    notices_xml = (Path(__file__).parent / "fixtures" / "pubmed" / "notices.xml").read_bytes()
    asked: list[str] = []

    def fetch(url: str, params: Mapping[str, str]) -> bytes:
        asked.append(params["id"])
        return notices_xml

    source = PubMedSource(fetch=fetch, min_interval=0)

    notices = source.publication_notices(["80000001", "80000002"])

    assert asked == ["80000001,80000002"]
    assert notices == [
        PublicationNotice(
            pmid="80000001",
            kind="retraction",
            notice="Test J. 2026 Nov;3(4):5. doi: 10.9999/retraction. (PMID 80000011)",
        ),
        PublicationNotice(
            pmid="80000001",
            kind="expression_of_concern",
            notice="Test J. 2026 Oct;3(3):9. (PMID 80000012)",
        ),
    ]


def test_a_record_typed_as_a_preprint_is_marked_as_one() -> None:
    article = ElementTree.fromstring(
        "<PubmedArticle><MedlineCitation><PMID>90000009</PMID><Article>"
        "<ArticleTitle>A trial, before peer review.</ArticleTitle><PublicationTypeList>"
        "<PublicationType>Preprint</PublicationType></PublicationTypeList></Article>"
        "</MedlineCitation><PubmedData><History><PubMedPubDate PubStatus='entrez'>"
        "<Year>2026</Year><Month>12</Month><Day>2</Day></PubMedPubDate></History>"
        "</PubmedData></PubmedArticle>"
    )

    assert parse_article(article).kind == "preprint"
