# BMJ 2024 acute migraine NMA: source copy

Reference fixture for the `netmeta`-style frequentist engine. Files are byte-for-byte as in the source repository; `SHA256SUMS` lists every copied file. Rights and structure are in [`docs/seed-dataset-audit.md`](../../docs/seed-dataset-audit.md).

- Article: Karlsson WK, Ostinelli EG et al. *Comparative effects of drug interventions for the acute management of migraine episodes in adults: systematic review and network meta-analysis.* BMJ 2024;386:e080107. doi:[10.1136/bmj-2024-080107](https://doi.org/10.1136/bmj-2024-080107), PMID 39293828. Article licence: CC BY 4.0.
- Data: GitHub repository <https://github.com/EGOstinelli/NMA-on-migraine>, at commit `a7c0b7ea728ab3fc43082c109c59617abd06537b` (2024-06-11, "readme update"), the latest commit on the default branch. The repository has no licence file.
- Cloned 2026-12-03.

## What is here

`repo/` mirrors the repository paths for the files we keep: `README.md` and every `.rds`, `.csv`, `.xlsx` and `.txt` file under `results/`.

- 30 `df.main - df.rds` files: the arm-level input data, one per outcome.
- 4 `* - NMA.rds` files: saved `netmeta` objects for the sensitivity analyses.
- `* - league.csv` and the `*.txt` printouts of `netmeta`, `netsplit` and `netrank`: the reference outputs.
- `* - dataset_CINeMA.xlsx`: CINeMA inputs.

We left out 966 PNG, 117 PDF and 54 SVG plots (about 750 MB), the `.DS_Store` files and an `.Rhistory`. They can be read at the pinned commit, which is also the full upstream listing.
