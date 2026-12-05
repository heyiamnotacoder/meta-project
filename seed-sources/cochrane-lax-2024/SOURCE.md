# Cochrane topical AD (Lax 2024): source copy

Topical atopic dermatitis Seed (frequentist, Stata `network`/`mvmeta`, REML). Files are byte-for-byte as downloaded; `SHA256SUMS` lists every downloaded file. Rights and structure are in [`docs/seed-dataset-audit.md`](../../docs/seed-dataset-audit.md).

- Review: Lax SJ et al. *Topical anti-inflammatory treatments for eczema: network meta-analysis.* Cochrane Database Syst Rev 2024. doi:[10.1002/14651858.CD015064.pub2](https://doi.org/10.1002/14651858.CD015064.pub2), PMID 39105474. Article licence: CC BY-NC 4.0.
- Data: OSF project *Topical anti-inflammatory treatments for eczema: network meta-analysis*, doi:[10.17605/OSF.IO/6UJGA](https://doi.org/10.17605/OSF.IO/6UJGA), <https://osf.io/6ujga/>. Public, no licence set. Last modified on OSF 2024-05-28.
- Downloaded 2026-12-03 through the OSF API (`https://api.osf.io/v2/nodes/6ujga/files/osfstorage/`). Each file's SHA-256 matched the hash OSF reports for it.

## What is here

OSF sets no licence, so **the `osf/` files are not committed** (ADR-0017). `uv run meta-project seed-fetch topical-ad` downloads them from the URLs in `osf-file-manifest.jsonl` into `osf/` (git-ignored) and keeps a file only if its SHA-256 matches `SHA256SUMS`.

`osf/` mirrors the OSF folder paths for the files we keep:

- `Data extraction files/Included studies data summarised by outcome/`: the 12 per-outcome extraction workbooks and the study characteristics workbook (all dated 2023-07-24).
- `Data extraction files/`: `Ongoing_Studies.xlsx`, `Studies_Awaiting_Classification.xlsx`, and the PDF of narrative outcome data not used in the meta-analysis.
- `Meta-analysis results/Interventions included in NMA.xlsx`: the Seed's Treatment (node) list.
- `Meta-analysis results/`: every non-image file of the published results (`SoF_*`, `NMA_direct_indirect_*`, `ranking_*`, `pairs_*`, `CINeMA_*`) for the primary, sensitivity and subgroup analyses, plus the docx that explains the file names. These are the Seed's published results for Seed Reproduction.

`osf-file-manifest.jsonl` lists all 1,181 files in the OSF project (path, size, modified date, SHA-256, download URL), including the ones we did not keep:

- 299 per-study extraction workbooks (36 MB), which duplicate the per-outcome workbooks.
- 265 RoB 2 assessment documents (88 MB).
- 191 result images.

Any of these can be fetched from the manifest URL and checked against its hash.
