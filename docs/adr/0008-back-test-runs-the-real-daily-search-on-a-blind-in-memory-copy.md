# A back-test runs the real daily search on a blind, in-memory copy, scored against the Seed

A back-test (ticket #22) asks: had the pipeline been running before the Seed was finished, would it have found the studies the Seed included, and turned away the rest? It produces the paper's main validation figures.

**How it runs.** The Benchmark loads the Living Meta-analysis's real definition (its eligibility rule and Search Strategy) and runs the real `pipeline.daily_search` on a *blind copy* of it: an in-memory store whose Search Strategy starts at the back-test's as-of date (for example the Seed's last search minus two years), with an empty Screening Ledger and no Included Studies, and whose "today" is the Seed's last search date. The pipeline therefore searches exactly the window the Seed's later studies came from, with the same code, models and prompts as the daily run. The blind copy lives in memory, so a back-test can never write into a real Living Meta-analysis.

**What it is scored against.** A *back-test set*, a JSON file under `benchmark/back-tests/`, lists the Seed's verdict on the studies whose reports entered PubMed in that window: each study's identifiers (PMIDs, DOIs, registry IDs), whether the Seed included or excluded it, and the Seed's reason for an exclusion. A search hit matches a study when any identifier matches.

- **Sensitivity is counted per Seed-included study**, because a study often has several reports (a main paper, a secondary analysis, a registry record). A study counts as kept when at least one of its records is kept. It is reported for each stage: triage (of studies the search found), eligibility (of studies that passed triage), and overall (of every included study in the set, so search misses count against it).
- **Specificity is counted per record** that does not belong to a Seed-included study. Records of studies the Seed excluded carry the Seed's reason. Every other hit is a record the Seed's own, broader search (it also searched CENTRAL and Embase) would have found and not included, so it counts as a true negative.
- **"Uncertain" counts as kept.** An uncertain eligibility decision goes to a human (an Escalation), so the study is not lost. It is conservative for specificity: an uncertain verdict on a study the Seed excluded is an error. The report gives the number of records held for a human, so readers can see how much of the sensitivity rests on them.
- **Every disagreement is listed** with the automation's reason: each included study the pipeline lost (with the stage and the reason on each of its records), and each other record it kept (with the Seed's reason where the Seed gave one; a record the Seed never named has no Seed decision). Only disagreements with the Seed's final verdict are listed. A record that passed triage and was then rightly excluded at eligibility lowers triage specificity, but it is not a disagreement, and listing every such record would bury the real ones.

Specificity is only as good as the back-test set's identifiers. A secondary report of an included study whose PMID or DOI is missing from the set counts as a record the Seed did not include, so each included study should list every report the Seed cites for it.

**Where results go.** Each run writes one report per Living Meta-analysis and Pipeline Version under `benchmark/results/`, checked against `schema/benchmark.schema.json`. The site's Benchmark section reads `benchmark.json`, which collects those reports; the site types come from the same schema.

## Considered Options

- **Calling search and screening directly from the Benchmark.** Simpler, but it would score a copy of the orchestration rather than the daily run itself.
- **A blind copy on disk (a scratch evidence folder).** Faithful, but it needs a writer for definition files and risks being pointed at the real store. The pipeline only needs `load` and `append_to_screening_ledger`, so it now takes any store with those two methods.
- **Benchmark results inside the site snapshot.** The snapshot describes one version of the evidence (#12 makes one per version); Benchmark results describe a Pipeline Version, so they get their own file and schema.

## Consequences

- Extraction and RoB agreement (the rest of #22) join this report once extraction (#12), RoB 2 (#19) and the topical Seed's loaded data (#9) exist. They will run on the same blind copy.
- The blind copy holds no Included Studies, because studies don't yet carry a publication date. Once they do, it should keep the Seed's studies published before the as-of date, so duplicate checks behave as they would have.
- Limitations to state in the paper: the models may have seen the Seed in training; records are searched as PubMed holds them today, not as they looked on their entry date; the back-test set covers only PubMed-indexed reports.
