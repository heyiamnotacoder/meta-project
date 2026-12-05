"""Docling on a real PDF, on the CPU and with no OCR engine installed (#14).

It needs the `pdf` extra (`uv sync --extra pdf`), which CI installs. Without it the test
is skipped locally, but fails in CI, so a broken install can't pass unnoticed.
"""

import importlib.util
import os
from pathlib import Path

import pytest

from meta_project.retrieval import DoclingConverter

PDF = Path(__file__).parent / "fixtures" / "full-text" / "ficta-1.pdf"
"""A made-up trial report, printed to PDF from `ficta-1.html` by Chromium."""

if importlib.util.find_spec("docling") is None:
    if os.environ.get("CI"):
        pytest.fail("Docling is not installed: CI must run `uv sync --extra pdf`")
    pytest.skip("Docling is not installed (uv sync --extra pdf)", allow_module_level=True)


def test_docling_turns_a_text_pdf_into_markdown_with_its_table_and_no_ocr() -> None:
    converter = DoclingConverter()

    text = converter.to_markdown(PDF.read_bytes())

    assert converter.uses_ocr is False
    assert "FICTA-1 randomised trial" in text
    rows = [" ".join(line.split()) for line in text.splitlines() if line.startswith("|")]
    assert "| EASI-75 | 61 (50.8%) | 18 (15.0%) |" in rows
    assert "| Serious adverse events | 3 (2.5%) | 4 (3.3%) |" in rows
