# Meta Project

A website of living network meta-analyses, kept current automatically. See issue #1 for the spec, `GLOSSARY.md` for the domain language and `docs/adr/` for the architecture.

## Layout

| Path | What it is |
| --- | --- |
| `evidence/` | The evidence store (ADR-0001, ADR-0004). Only `meta_project.evidence` reads or writes it. |
| `src/meta_project/` | Python pipeline modules (ADR-0003): `evidence`, `stats`, `reporting`, and the `pipeline` orchestrator. |
| `schema/snapshot.schema.json` | The JSON contract between the pipeline and the site. |
| `site/` | Vite + React + TypeScript static site. Its types are generated from the schema. |
| `tests/` | Python tests at Seam 2 (NMA engines vs R reference outputs) and Seam 3 (the snapshot contract). |

## Develop

```sh
# Python (needs uv)
uv sync
uv run pytest            # tests
uv run mypy              # type check
uv run lint-imports      # module boundaries
uv run ruff check . && uv run ruff format --check .

# Build the site's data from the evidence store, then run the site
uv run meta-project --evidence evidence --out site/public/data
cd site && npm ci && npm run dev
```

After changing `schema/snapshot.schema.json`, run `npm run generate:types` in `site/` and commit the result. The site build fails while the generated types are out of date.

The `netmeta` reference outputs in `tests/fixtures/netmeta/` are regenerated from the repository root with `Rscript tests/fixtures/netmeta/full-nma.R` (BMJ 2024 migraine network and small edge cases) and `Rscript tests/fixtures/netmeta/skeleton.R`. They need R with `netmeta` 3.7-0 and `jsonlite`; R is never a runtime or CI dependency.
