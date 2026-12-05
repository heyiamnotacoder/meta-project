# Full text from open-access sources found through Europe PMC, PDFs by Docling without OCR, and the text kept beside each study

Extraction reads the best source text it can get (#14), tried in this order, the first with text winning: ClinicalTrials.gov posted results, PubMed Central's open-access XML (JATS), an open-access PDF converted to Markdown by Docling, then the PubMed abstract. Each is one provider in `retrieval`, and `Retriever` tries them in order.

## Finding full text: one Europe PMC lookup per record

A record's PMID (or DOI) is looked up once in Europe PMC's REST search, which says whether Europe PMC holds the article's full text (its PMCID) and lists its full-text links, each marked with an availability code. Europe PMC merges PubMed Central with Unpaywall's best open-access location, so one call answers both "is there PMC XML?" and "is there an open-access PDF?".

- **PMC XML** comes from Europe PMC's `/{pmcid}/fullTextXML`, which serves only what may be re-used. The JATS is rendered to Markdown in `retrieval/_jats.py`: headings, paragraphs, tables as pipe tables (a merged cell is repeated into every row and column it spans, so each number sits under its own arm; a superscript is `^a`, so a footnote mark never runs into a number; each table footnote on its own line), nested lists, figure captions, appendices; citations and the reference list are left out.
- **Open-access PDFs** are only the links marked `OA` with document style `pdf`. A link marked "subscription required" (`S`) or merely "free to read" (`F`) is never fetched, so no paywalled page is ever scraped. A host that answers 403, a landing page instead of a PDF, a PDF that converts to no text (a scanned one), or a host that can't be reached is skipped for the next link. These are third-party hosts and open-access links do go dead, so waiting for one could hold its study out of every Outcome for good. Many large publishers put a bot check in front of their PDFs; we take that as a refusal and never work around it.

Our own sources being **down** is different: when ClinicalTrials.gov or Europe PMC answers HTTP 5xx or 429 after retries, can't be reached, or cuts a download off, or when Docling can't load its models, `RetrievalError` is raised and the record waits for the next run rather than being extracted from a poorer source. An Included Study is extracted once, so settling for the abstract during an outage would be permanent. A refusal (`RefusedError`: HTTP 4xx, a malformed link) is the same tomorrow, so the next source is tried.

## Docling: an optional extra, CPU only, no OCR

Docling and torch are large, so they are the `pdf` extra (`uv sync --extra pdf`), and torch comes from PyTorch's CPU-only index on Linux, which keeps the CUDA libraries out of the Actions runners. No OCR engine is installed and `do_ocr` is off: a scanned PDF converts to no text and the abstract is used instead. Docling's layout and table models are loaded on the first PDF of a run (a run with none never loads them), downloaded from Hugging Face the first time and cached between workflow runs. At most the first 80 pages of a PDF are converted.

Both the daily workflow and CI install the extra. CI runs Docling on a made-up trial report (`tests/fixtures/full-text/ficta-1.pdf`) and fails if Docling is missing, so a broken install can't pass. Without the extra, locally, that one test is skipped and everything else runs. Only `retrieval` may import Docling (an import-linter contract).

## The text is kept beside its study

Every study the pipeline extracts is written with the exact text the extraction model read, in `evidence/<id>/source-texts/<study>.md`, in the same update and so the same commit as the study (ADR-0011). `evidence` refuses an update that adds an extracted study without its text, and removes a study's text when the study is removed (a Registry Result replaced by its publication, ADR-0007). This is the record of what each extraction saw: a disputed number can be checked against it, and a Benchmark can re-run extraction on it without fetching anything. The repository is private, so storing licensed text there is not redistribution; the texts are never published on the site.

## Considered Options

- **Unpaywall's own API for more PDF locations**: it lists every open-access copy (repository copies are often fetchable where the publisher's is not), but its terms require a contact email on every request, which needs a project address first. A later provider can add it behind the same `ArticleLinks`.
- **NCBI's PMC E-utilities for the XML**: equivalent content, but a second lookup per record; Europe PMC's one search already says whether the XML exists.
- **Docling with OCR (RapidOCR or Tesseract)**: reads scanned PDFs, but adds an OCR engine and its models to every run for a rare case; the abstract covers it.
- **Text inside the study YAML**: one file per study, but full texts run to tens of thousands of characters and every daily run loads every study file.
