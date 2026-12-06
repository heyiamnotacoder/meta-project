# Seed sources we may not redistribute are fetched from their publisher, not committed

The repository is public since 2026-12-05. ADR-0004 kept every Seed and fixture dataset in `seed-sources/` byte for byte, and said the copies we may not redistribute must leave the repository before it is made public. The audit (`docs/seed-dataset-audit.md`) names two:

- the eczematherapies.com files (the 2026-05-21 Excel and the code and search-strategy files from the same site), whose terms allow one personal, non-commercial copy;
- the Cochrane Lax 2024 OSF workbooks, which carry no licence.

They are removed from the tree and git-ignored at the same paths, so nothing that reads them has to change. Each folder keeps its `SOURCE.md` and `SHA256SUMS`, so the audited bytes stay defined.

The eczematherapies.com files are read by neither the pipeline nor its tests: the systemic Seed is the JAMA 2024 supplement (CC BY), which stays committed. The Maintainer keeps a private copy outside the repository for the back-test comparison it was kept for.

One script, run by hand, reads one of them: `tests/fixtures/drucker/seed-data.R`, which checks Seed loading against the systemic Seed's own `gemtc` code (`AD-NMA-Nov-2023-statistical-code.docx`). The Maintainer runs it with the path of their private copy, and it writes `seed-data.json`: the data the Seed's code prepares from the CC BY supplement, which is ours to commit. It finds the Seed's sections in the docx by their headings and runs them as they are, so the repository holds none of the Seed's code. Tests and CI read only the JSON, so the environment-variable option rejected below for tests does not arise. Versions of the script before 2026-12-06 copied parts of the Seed's code; they remain in the git history with the files above.

The OSF workbooks are read by Seed loading, Seed Reproduction and their tests. OSF serves them publicly, and `osf-file-manifest.jsonl` (committed) lists each file's download URL. `meta-project seed-fetch topical-ad` downloads the missing ones into `seed-sources/cochrane-lax-2024/osf/` and accepts a file only if its SHA-256 matches `SHA256SUMS`, so a fetched copy is the file we audited or nothing. Downloading a public file for our own analysis is not redistribution. `seed` reads them only through `SeedDataset.checked_folder`, which names the command to run when they are missing. Tests that read them carry the `seed_workbooks` marker and are skipped when they are absent. CI fetches them first and caches what it got, so later runs only fetch what is missing.

## Considered Options

- **Keep the files and keep the repository private** (ADR-0004 as it was): no change to the code, but GitHub Pages and Actions minutes then need a paid plan, which is why the repository was made public.
- **A private companion repository for the restricted files**: keeps a copy we control, but every run then needs a token for a second repository, for files OSF already serves under a stable URL.
- **Tests read the files from a path outside the repository** (an environment variable): each machine needs its own copy and its own setting, and CI would still need to get the files from somewhere.

## Consequences

OSF answers HTTP 429 to GitHub's shared runners when many files are asked for at once, so a fetch that fails does not fail CI: the step leaves a warning, the Seed tests skip in that run, and the files it did get are cached for the next run, which fetches only the rest. The cost is that a run can pass without the Seed tests; the warning on the run says so. If OSF replaces or removes a workbook, `seed-fetch` refuses the changed file and the same warning shows on every run without a cached copy. The Maintainer's private copy (outside the repository) restores the exact bytes: copy it into the same path and the hashes check.

The files remain in the git history from before this change, so they are still publicly reachable there. Removing them from the history means rewriting it (`git filter-repo`) and force-pushing every branch, which is the Maintainer's decision, not this change's.

This ADR covers the source files only. The topical Seed's study files in `evidence/topical-ad/studies/` hold arm-level numbers loaded from these workbooks. The Maintainer decided on 2026-12-06 to keep them in this public repository as they are, and to leave the git history as it is. The site still shows only derived estimates and citations for the Seed's studies (`republish: derived-estimates-only`).
