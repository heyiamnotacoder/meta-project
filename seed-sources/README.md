# Seed sources

Verbatim copies of the third-party datasets that the Living Meta-analyses are seeded from (the Seed Meta-analyses' data) and that the statistics fixtures are built on (ADR-0004). The migraine dataset is a fixture only, not a Seed. Nothing in here is evidence: the evidence store is built *from* these files, and they are never edited.

Two sets of files may not be redistributed, so they are not committed (ADR-0018): the Cochrane OSF workbooks, which `uv run meta-project seed-fetch topical-ad` downloads into `cochrane-lax-2024/osf/` and checks against `SHA256SUMS`, and the eczematherapies.com files, which no code reads. Both paths are git-ignored.

| Folder | Dataset | Used for |
| --- | --- | --- |
| [`drucker-living-nma/`](drucker-living-nma/SOURCE.md) | Drucker living NMA: JAMA Dermatol 2024 supplement (the website files are not committed) | Systemic AD Seed |
| [`cochrane-lax-2024/`](cochrane-lax-2024/SOURCE.md) | Cochrane topical AD NMA, OSF project 6UJGA | Topical AD Seed |
| [`migraine-bmj-2024/`](migraine-bmj-2024/SOURCE.md) | BMJ 2024 acute migraine NMA, GitHub `EGOstinelli/NMA-on-migraine` | `netmeta` reference fixture |

Each folder has a `SOURCE.md` (where the files came from, when, and what was left out) and a `SHA256SUMS` covering every copied source file. Check that nothing has changed with:

```sh
cd seed-sources/<folder> && sha256sum -c --quiet SHA256SUMS
```

What we may do with each dataset (republish arm-level data, or show derived estimates only) is decided in [`docs/seed-dataset-audit.md`](../docs/seed-dataset-audit.md). Read it before anything from here reaches the site.

To add or refresh a source, download the new files into the folder (a new dated file next to the old one, never over it), add them to `SHA256SUMS`, and record the URL and date in `SOURCE.md`.
