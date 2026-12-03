# Seed datasets are stored verbatim in `seed-sources/`, outside the evidence store

Every third-party dataset a Living Meta-analysis or a statistics fixture is built from is committed under `seed-sources/<dataset>/`, byte-for-byte as downloaded. Each folder has a `SHA256SUMS` and a `SOURCE.md` giving the URL, download date and the files we left out. Seed extraction (AI-assisted, then checked by hand) reads these files and writes the evidence store. The files themselves are never edited, and the pipeline never writes to `seed-sources/`.

We keep them in the repository, not only as links, for two reasons. Source sites change or disappear: eczematherapies.com replaces its Excel at each update. And a reviewer must be able to trace any Seed number back to the exact file we read. We keep only the data, code and published-result files, not plots or per-study duplicates, so the folder stays small (about 25 MB). The full upstream listing is recorded so that anything left out can be fetched again and checked.

## Considered Options

- **Links plus hashes only**: a smaller repository, but the evidence becomes unverifiable when the source file is replaced upstream.
- **Inside the evidence store**: one place for everything, but the `evidence` module would then own files it must never write, and their layout is the third party's, not ours.
- **Git LFS**: keeps clones light, but adds a dependency to every Actions run for about 25 MB of data.

## Consequences

Having a copy here does not mean we may republish it. What each dataset may be used for is recorded in `docs/seed-dataset-audit.md`, and the site must follow it. `seed-sources/**` is marked `-text` in `.gitattributes`, so git never rewrites line endings in the copies.
