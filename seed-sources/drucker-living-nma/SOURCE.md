# Drucker living NMA: source copy

Systemic atopic dermatitis Seed (Bayesian, R `gemtc`). Files are byte-for-byte as downloaded; `SHA256SUMS` lists every downloaded file. Rights and structure are in [`docs/seed-dataset-audit.md`](../../docs/seed-dataset-audit.md).

Downloaded 2026-12-03.

## `eczematherapies-website/`

From <https://eczematherapies.com/research/>. Use is governed by the site's [Terms and Conditions](https://eczematherapies.com/terms-and-conditions/), which allow one personal, non-commercial copy. **These files are not in the repository** (ADR-0018): the Maintainer keeps the downloaded copy privately, and no code reads them. A copy placed in this folder is git-ignored and checks against `SHA256SUMS`.

| File | URL | Server `Last-Modified` |
| --- | --- | --- |
| `NMA-2026-05-21-July-and-Nov-2025-searches-added.xlsx` | https://eczematherapies.com/wp-content/uploads/2026/05/NMA-2026-05-21-July-and-Nov-2025-searches-added.xlsx | 2026-05-28 |
| `AD-NMA-Nov-2023-statistical-code.docx` | https://eczematherapies.com/wp-content/uploads/2024/02/AD-NMA-Nov-2023-statistical-code.docx | 2026-04-27 |
| `R-code.docx` | https://eczematherapies.com/wp-content/uploads/2023/01/R-code.docx | 2026-04-27 |
| `Atopic-dermatitis-updated-search-strategy-April-2021-edited-Mar-7-2022.pdf` | https://eczematherapies.com/wp-content/uploads/2022/03/Atopic-dermatitis-updated-search-strategy-April-2021-edited-Mar-7-2022.pdf | 2026-04-27 |

The Excel covers searches to November 2025 (128 studies). We left out the older datasets the research page still links (the 2020 baseline Excel and appendix, and the June 2021 master file), since the 2026 file and the JAMA 2024 supplement supersede them; their URLs are on the research page. `AD-NMA-Nov-2023-statistical-code.docx` is the `gemtc` code the research page links as current; `R-code.docx` is the older version linked from the "Data Analysis" section.

## `jama-dermatol-2024-supplement/`

Supplements to Drucker AM et al. *Systemic Immunomodulatory Treatments for Atopic Dermatitis: Living Systematic Review and Network Meta-Analysis Update.* JAMA Dermatol 2024;160(9):936–44. doi:[10.1001/jamadermatol.2024.2192](https://doi.org/10.1001/jamadermatol.2024.2192), PMID 39018058, PMCID PMC11255974. Article licence: CC BY 4.0.

Downloaded from the PubMed Central Open Access bucket, `s3://pmc-oa-opendata/PMC11255974.1/`. The MD5 of each file matches the one PMC lists in the article XML.

| File | Content |
| --- | --- |
| `jamadermatol-e242192-s001.xlsx` | Supplement 1: dataset (searches to 2023-11-03, 97 studies) |
| `jamadermatol-e242192-s002.pdf` | Supplement 2: eMethods, network plots, league tables, GRADE ratings |
| `jamadermatol-e242192-s003.pdf` | Supplement 3: data sharing statement |
