"""Seam 1 for full-text retrieval (#14): the real providers behind one fake fetcher.

Every HTTP request goes to `FakeWeb`, which serves ClinicalTrials.gov, Europe PMC's
search and full-text XML, and PDF hosts from tables, and records every URL asked for.
The PDF converter is a fake too; Docling itself is tested in `test_docling.py`.
"""

import http.client
import json
import time
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from meta_project.evidence import ScreenedRecord
from meta_project.retrieval import (
    ClinicalTrialsGovResults,
    EuropePmcArticles,
    OpenAccessPdf,
    PdfConversionError,
    PmcFullText,
    RefusedError,
    RetrievalError,
    Retriever,
    SourceText,
    render_jats,
)
from meta_project.retrieval._http import http_get

FIXTURES = Path(__file__).parent / "fixtures" / "full-text"
JATS = (FIXTURES / "ficta-1.xml").read_bytes()
PDF = b"%PDF-1.7 the bytes of an open-access PDF"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"


def _article(pmid: str, *links: tuple[str, str, str], pmcid: str | None = None) -> dict[str, Any]:
    """A Europe PMC `resultType=core` result; each link is (availabilityCode,
    documentStyle, url)."""
    return {
        "id": pmid,
        "source": "MED",
        "pmid": pmid,
        **({"pmcid": pmcid, "inEPMC": "Y", "isOpenAccess": "Y"} if pmcid else {}),
        "fullTextUrlList": {
            "fullTextUrl": [
                {"availabilityCode": code, "documentStyle": style, "url": url, "site": "x"}
                for code, style, url in links
            ]
        },
    }


@dataclass
class FakeWeb:
    ctgov: Mapping[str, bytes] = field(default_factory=dict)
    articles: Mapping[str, dict[str, Any]] = field(default_factory=dict)
    """Europe PMC results by PMID."""
    xml: Mapping[str, bytes | Exception] = field(default_factory=dict)
    """Full-text XML by PMCID."""
    search_down: Exception | None = None
    files: Mapping[str, bytes | Exception] = field(default_factory=dict)
    """Anything else, by URL."""
    requested: list[str] = field(default_factory=list)

    def fetch(self, url: str) -> bytes | None:
        self.requested.append(url)
        parsed = urlparse(url)
        if url.startswith("https://clinicaltrials.gov/api/v2/studies/"):
            return self.ctgov.get(parsed.path.rsplit("/", 1)[-1])
        if url.startswith(f"{EPMC}/search"):
            if self.search_down is not None:
                raise self.search_down
            query = parse_qs(parsed.query)["query"][0]
            pmid = query.removeprefix("EXT_ID:").split()[0]
            found = [self.articles[pmid]] if pmid in self.articles else []
            return json.dumps({"hitCount": len(found), "resultList": {"result": found}}).encode()
        if url.startswith(EPMC) and url.endswith("/fullTextXML"):
            answer = self.xml.get(parsed.path.split("/")[-2])
        else:
            answer = self.files.get(url)
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeConverter:
    def __init__(self, unreadable: bytes = b"") -> None:
        self.unreadable = unreadable

    def to_markdown(self, pdf: bytes) -> str:
        if self.unreadable and pdf == self.unreadable:
            raise PdfConversionError("Docling could not read this PDF")
        return f"# Converted\n\n{pdf.decode()}"


class FakeAbstracts:
    def find(self, record: ScreenedRecord) -> SourceText | None:
        return SourceText("abstract", f"pubmed:{record.pmid}", f"Abstract of {record.pmid}")


def _record(pmid: str, *registry_ids: str) -> ScreenedRecord:
    return ScreenedRecord(
        id=f"pubmed:{pmid}",
        source="pubmed",
        title=f"Trial {pmid}",
        entry_date=date(2026, 11, 1),
        pmid=pmid,
        doi=None,
        registry_ids=registry_ids,
    )


def _retriever(web: FakeWeb, converter: FakeConverter | None = None) -> Retriever:
    articles = EuropePmcArticles(web.fetch)
    return Retriever(
        [
            ClinicalTrialsGovResults(web.fetch),
            PmcFullText(articles),
            OpenAccessPdf(articles, converter or FakeConverter(), web.fetch),
            FakeAbstracts(),
        ]
    )


def test_each_record_gets_the_best_source_it_has_in_the_order_of_the_spec() -> None:
    pdf_url = "https://journal.example/1/oa.pdf"
    paywall = "https://doi.org/10.1000/paywalled"
    web = FakeWeb(
        ctgov={"NCT00000001": json.dumps({"hasResults": True}).encode()},
        articles={
            "1": _article("1", ("OA", "pdf", pdf_url), pmcid="PMC1"),
            "2": _article("2", ("OA", "pdf", pdf_url), pmcid="PMC2"),
            "3": _article("3", ("S", "doi", paywall), ("OA", "pdf", pdf_url)),
            "4": _article("4", ("S", "doi", paywall), ("F", "pdf", f"{paywall}.pdf")),
        },
        xml={"PMC1": JATS, "PMC2": JATS},
        files={pdf_url: PDF},
    )
    retriever = _retriever(web)

    found = {
        pmid: retriever.retrieve(record)
        for pmid, record in {
            "1": _record("1", "NCT00000001"),  # posted results beat everything else
            "2": _record("2"),  # in PMC's open-access subset: its XML
            "3": _record("3"),  # not in PMC, but an open-access PDF
            "4": _record("4"),  # only behind a paywall: the abstract
        }.items()
    }

    assert {pmid: (s.kind, s.ref) for pmid, s in found.items()} == {
        "1": ("registry_results", "NCT00000001"),
        "2": ("pmc_xml", "PMC2"),
        "3": ("open_access_pdf", pdf_url),
        "4": ("abstract", "pubmed:4"),
    }
    assert "| EASI-75 | 61 (50.8%) | 18 (15.0%) |" in found["2"].text
    assert found["3"].text == f"# Converted\n\n{PDF.decode()}"
    assert not any(url.startswith(paywall) for url in web.requested), "paywalls never fetched"


def test_a_pdf_that_cannot_be_used_falls_through_to_the_next_link_then_the_abstract() -> None:
    refused, landing, broken, good = (f"https://host.example/{n}.pdf" for n in "abcd")
    web = FakeWeb(
        articles={
            "5": _article("5", *(("OA", "pdf", url) for url in (refused, landing, broken, good))),
            "6": _article("6", ("OA", "pdf", refused), ("OA", "pdf", landing)),
        },
        files={
            refused: RefusedError(f"{refused} answered HTTP 403"),
            landing: b"<!doctype html><title>Sign in to read</title>",
            broken: b"%PDF-1.4 scanned pages",
            good: PDF,
        },
    )
    retriever = _retriever(web, FakeConverter(unreadable=b"%PDF-1.4 scanned pages"))

    assert (retriever.retrieve(_record("5")).ref, retriever.retrieve(_record("6")).kind) == (
        good,
        "abstract",
    )


def test_an_index_that_is_down_makes_the_record_wait_rather_than_settle_for_less() -> None:
    web = FakeWeb(search_down=RetrievalError("Europe PMC answered HTTP 503"))

    with pytest.raises(RetrievalError, match="503"):
        _retriever(web).retrieve(_record("7"))


def test_a_refused_xml_or_a_pdf_host_that_is_gone_moves_on_to_the_next_source() -> None:
    gone = "https://gone.example/oa.pdf"
    web = FakeWeb(
        articles={"9": _article("9", ("OA", "pdf", gone), pmcid="PMC9")},
        xml={"PMC9": RefusedError("Europe PMC answered HTTP 406")},
        files={gone: RetrievalError(f"{gone} unreachable: Name or service not known")},
    )

    assert _retriever(web).retrieve(_record("9")).kind == "abstract"


def test_a_download_cut_off_midway_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    answers: list[bytes | Exception] = [http.client.IncompleteRead(b"%PDF-1."), PDF]

    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def read(self, size: int = -1) -> bytes:
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

    monkeypatch.setattr(urllib.request, "urlopen", lambda *_, **__: Response())
    monkeypatch.setattr(time, "sleep", lambda _: None)

    assert http_get("https://host.example/oa.pdf", accept="application/pdf") == PDF


def test_europe_pmc_is_asked_about_each_record_once() -> None:
    web = FakeWeb(articles={"8": _article("8")})

    assert _retriever(web).retrieve(_record("8")).kind == "abstract"
    assert sum(url.startswith(f"{EPMC}/search") for url in web.requested) == 1


def test_jats_is_rendered_as_markdown_with_its_tables_and_without_its_references() -> None:
    text = render_jats(JATS)

    assert text.startswith("# Zelvorimab versus placebo in moderate atopic dermatitis: the ")
    for expected in (
        "## Abstract",
        "EASI-75 was reached by 61 of 120 and 18 of 120.",
        "## Methods",
        "### Outcomes",
        "The primary outcome was EASI-75 at week 16.",  # the citation is dropped
        "Table 2. Outcomes at week 16",
        "| Outcome | Zelvorimab 200 mg (n = 120) | Placebo (n = 120) |",
        "| --- | --- | --- |",
        "| Serious adverse events | 3 (2.5%) | 4 (3.3%) |",
        "Non-responder imputation for missing data.",
        "Figure 1. Participant flow. Two participants withdrew from each arm.",
        "EASI-90 was reached by 30 of 120 and 5 of 120.",
        "| Conjunctivitis | 9 | 2 |",
        # Merged cells are repeated, so each number sits under its own arm.
        "| Outcome | Week 16 | Week 16 |\n| Outcome | Drug | Placebo |\n| --- | --- | --- |\n"
        "| NRS 4-point improvement^a | 40/120 | 12/120 |",
        "a Mean (SD).\nb Median.",
        "- Adults with moderate disease\n  - Inner 12 of 40 had prior biologics",
    ):
        assert expected in text, expected
    assert "not trial data" not in text, "the reference list is left out"
    order = ["## Results", "Of 240 participants", "Table 2.", "Figure 1."]
    assert [text.index(part) for part in order] == sorted(text.index(part) for part in order)
