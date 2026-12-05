# Seed and fixture source datasets are stored verbatim in `seed-sources/`, outside the evidence store

Every third-party dataset a Living Meta-analysis is seeded from, or a statistics fixture is built on, is committed under `seed-sources/<dataset>/`, byte-for-byte as downloaded. Each folder has a `SHA256SUMS` and a `SOURCE.md` giving the URL, download date, and how to fetch any upstream file we left out. Seed extraction (AI-assisted, then checked by hand) reads these files and writes its result to the evidence store through the `evidence` module, as ADR-0003 requires. The files themselves are never edited, and the pipeline never writes to `seed-sources/`.

We keep them in the repository, not only as links, for two reasons. Source sites change or disappear: eczematherapies.com replaces its Excel at each update. And a reviewer must be able to trace any Seed number back to the exact file we read. We keep only the data, code and published-result files, not plots or per-study duplicates, so the folder stays at about 25 MB.

These are binary files (xlsx, pdf, rds), which ADR-0001 rejected for the evidence store because their diffs are unreadable. That reason doesn't apply here: these files are never changed, so they have no diffs to read. A new upstream version is added as a new file next to the old one.

## Considered Options

- **Links plus hashes only**: a smaller repository, but the evidence becomes unverifiable when the source file is replaced upstream.
- **Inside the evidence store**: one place for everything, but the `evidence` module would then own files it must never write, and their layout is the third party's, not ours.
- **Git LFS**: keeps clones light, but adds a dependency to every Actions run for this little data.

## Consequences

Having a copy here does not mean we may republish it. What each dataset may be used for is recorded in `docs/seed-dataset-audit.md`, and the site must follow it. This includes the repository itself: some copies (the eczematherapies.com Excel and the Cochrane OSF files) may not be redistributed, so the repository must stay private, or those files must be removed from it and from its history, before it is made public. The repository was made public on 2026-12-05: ADR-0017 takes those files out of the tree and fetches the OSF ones from their publisher instead. The copies are marked `-text` in `.gitattributes`, so git never rewrites their line endings.
