# Seed data is loaded by the Seed's own rules, and signed off before the page goes live

A Living Meta-analysis built from a Seed starts with the Seed's Included Studies, loaded from the Seed's published data tables by `meta_project.seed` (the only module that reads `seed-sources/`, ADR-0004). The loaded studies are ordinary study files, written through `evidence`, so the daily update and every engine treat them like any other study.

The Seed's own analysis datasets are rarely published. The topical Seed (Cochrane Lax 2024) published per-outcome extraction workbooks, one row per comparison, and only a few of its analysis files. The loader therefore applies the rules that the Seed's methods, its results and those few analysis files show it used, rather than our own reading of each trial: the Seed's nodes, its zero-cell and split-body handling, its choice of row where a trial reports a comparison more than once. A rule that departs from what our extraction would do for a new trial stays in the Seed's loader and is written down there, with the evidence for it. Two examples: the Seed analysed crossover trials as reported, where ADR-0006 asks for first-period data, and it kept studies with no events in any arm.

What the design rules of ADR-0006 do for a Seed trial (arms outside the network, arms on one Treatment, split-body trials as clusters of two) runs through the same `extraction.apply_design_rules` as a daily-update extraction, so a Seed study and a new study cannot drift apart.

Every loaded number records its source workbook and rows, and how it was derived, in the study file (`sources`). Data the loader could not use is set aside with a reason, for the Maintainer's check.

**The page goes live only after the Maintainer signs off the loaded data** (`seed.data_signed_off` in the definition). Until then the site builder leaves the Living Meta-analysis out. The Maintainer signs off after reading the set-aside report and the Seed Reproduction, in which every pooled estimate either matches the Seed's published one or has its mismatch traced.

## Considered Options

- **Extract the Seed's trials afresh with our own pipeline**: the daily update's rules from day one, but the result would not reproduce the Seed, and the reproduction is what shows our engine and data are right.
- **Publish as soon as the data loads**: rejected. A loader rule that is subtly wrong would put wrong estimates on a public page, and only a person can judge whether the remaining mismatches are acceptable.
