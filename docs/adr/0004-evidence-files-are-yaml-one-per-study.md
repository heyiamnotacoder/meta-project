# Evidence files are YAML, one file per Included Study

Each Living Meta-analysis is a folder under `evidence/`: a `living-meta-analysis.yaml` definition (Treatments, Outcomes, statistical framework, reference Treatment) and a `studies/` folder with one YAML file per Included Study, holding its arm-level data for every Outcome it reports. One file per study means an automated inclusion adds one file, so each update's diff reads as "this study, these numbers", and later per-study facts (RoB 2, source text, pipeline version) have an obvious home.

## Considered Options

- **One CSV of arms per Outcome**: compact and spreadsheet-friendly, but one study's data is spread over several files, and nested facts (RoB domains, Registry Result links) don't fit a flat table.
- **JSON**: no comments, and noisier diffs for hand-checked Seed data.
