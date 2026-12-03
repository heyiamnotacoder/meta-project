# Benchmark

Hand-run validation for the paper, never a CI gate (spec #1; ADR-0003, ADR-0006). Code lives in `src/meta_project/benchmark/`.

## Back-tests (#22)

A back-test runs the real daily search and screening blind over a past window, from an as-of date to the Seed's last search, and scores it against the Seed's own included and excluded studies.

- `back-tests/<living-meta-analysis>.json`: the back-test set. It names the Living Meta-analysis (its eligibility rule and Search Strategy are read from the evidence store), the Seed, `asOf` and `through` dates, and every Seed study whose reports entered PubMed in that window, with its PMIDs, DOIs and registry IDs, the Seed's decision, and the Seed's reason for each exclusion.
- `results/back-test--<living-meta-analysis>--<pipeline-version>.json`: the scored report, one per Living Meta-analysis and Pipeline Version, checked against `schema/benchmark.schema.json`.

Run one with the real models (needs `ANTHROPIC_API_KEY`; `NCBI_API_KEY` is optional):

```sh
uv run meta-project-benchmark back-test benchmark/back-tests/<living-meta-analysis>.json
```

The site's Benchmark section is built from every report in `results/` by `meta-project-benchmark build-site --out site/public/data`, which CI runs before each deploy.

A back-test set file looks like this:

```json
{
  "livingMetaAnalysis": "topical-ad",
  "seed": "Lax 2024, Cochrane Database Syst Rev, CD015064.pub2",
  "asOf": "2021-06-29",
  "through": "2023-06-29",
  "studies": [
    {"label": "Example 2022", "seedDecision": "include", "pmids": ["12345678"], "registryIds": ["NCT01234567"]},
    {"label": "Other 2022", "seedDecision": "exclude", "seedReason": "Wrong population", "dois": ["10.1000/xyz"]}
  ]
}
```
