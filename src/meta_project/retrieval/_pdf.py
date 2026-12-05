"""An open-access PDF, converted to Markdown (by Docling in production, ADR-0015)."""

from functools import partial
from typing import Protocol

from meta_project.evidence import ScreenedRecord
from meta_project.retrieval._europepmc import EuropePmcArticles
from meta_project.retrieval._http import Fetch, RetrievalError, http_get
from meta_project.retrieval._types import SourceText

MAX_PDF_BYTES = 40_000_000


class PdfConversionError(RuntimeError):
    """The converter could not read this PDF."""


class PdfConverter(Protocol):
    def to_markdown(self, pdf: bytes) -> str:
        """The PDF's text as Markdown. Raises `PdfConversionError` when this PDF can't be
        read, and `RetrievalError` when the converter itself can't run (say, its models
        could not be downloaded), so the record waits."""
        ...


class OpenAccessPdf:
    """The first open-access PDF that downloads and converts to text.

    A link that refuses us, isn't a PDF (often a publisher's landing page), converts to no
    text (a scanned PDF: there is no OCR) or whose host can't be reached is skipped for the
    next one. These are third-party hosts, and open-access links do go dead: waiting for
    one would hold its study out of every Outcome for good. Only Europe PMC being down, or
    the converter failing to load its models, makes the record wait (`RetrievalError`).
    """

    def __init__(
        self,
        articles: EuropePmcArticles,
        converter: PdfConverter,
        fetch: Fetch | None = None,
    ) -> None:
        self._articles = articles
        self._converter = converter
        self._fetch = fetch or partial(http_get, accept="application/pdf", max_bytes=MAX_PDF_BYTES)

    def find(self, record: ScreenedRecord) -> SourceText | None:
        links = self._articles.links(record)
        for url in () if links is None else links.pdf_urls:
            if (text := self._text(url)) is not None:
                return SourceText("open_access_pdf", url, text)
        return None

    def _text(self, url: str) -> str | None:
        try:
            pdf = self._fetch(url)
        except RetrievalError:  # refused, or the host is gone: see the class docstring
            return None
        if pdf is None or not pdf.lstrip().startswith(b"%PDF"):
            return None
        try:
            text = self._converter.to_markdown(pdf)
        except PdfConversionError:
            return None
        return text if text.strip() else None
