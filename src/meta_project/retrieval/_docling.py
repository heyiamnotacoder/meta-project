"""Docling, on the CPU and without OCR (ADR-0015). It is the `pdf` extra
(`uv sync --extra pdf`), so it is imported only when a converter is made."""

from io import BytesIO

from meta_project.retrieval._http import RetrievalError
from meta_project.retrieval._pdf import PdfConversionError

MAX_PAGES = 80
"""Pages converted from the start of a PDF. A trial report is far shorter; a longer file
is mostly a supplement, and its first pages are still worth reading."""


class DoclingConverter:
    """Layout analysis and table structure from Docling's models; text from the PDF's own
    text layer. A scanned PDF has none, so it converts to no text."""

    uses_ocr = False

    def __init__(self) -> None:
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
        except ImportError as error:
            raise RuntimeError(
                "Docling is not installed: run `uv sync --extra pdf` (ADR-0015)"
            ) from error
        options = PdfPipelineOptions(do_ocr=self.uses_ocr, do_table_structure=True)
        self._converter: DocumentConverter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        self._ready = False

    def to_markdown(self, pdf: bytes) -> str:
        from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat

        if not self._ready:  # loaded on the first PDF, so a run with none never loads them
            try:
                self._converter.initialize_pipeline(InputFormat.PDF)
            # Downloading or loading the models failed: no PDF can be read until it works.
            except Exception as error:
                raise RetrievalError(f"Docling could not load its models: {error}") from error
            self._ready = True
        try:
            result = self._converter.convert(
                DocumentStream(name="source.pdf", stream=BytesIO(pdf)),
                page_range=(1, MAX_PAGES),
                raises_on_error=True,
            )
        # Docling and the PDF libraries under it raise many kinds of error on a broken
        # file. Any of them means this PDF can't be read, not that the run should stop.
        except Exception as error:
            raise PdfConversionError(f"Docling could not convert the PDF: {error}") from error
        if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
            raise PdfConversionError(f"Docling could not convert the PDF: {result.status}")
        return str(result.document.export_to_markdown(image_placeholder=""))
