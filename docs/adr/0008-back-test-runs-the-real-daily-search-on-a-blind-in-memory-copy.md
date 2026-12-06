# A back-test runs the real daily search on a blind, in-memory copy, scored against the Seed

A back-test (ticket #22) asks: had the pipeline been running before the Seed was finished, would it have found the studies the Seed included, and turned away the rest? It produces the paper's main validation figures.

**How it runs.** The Benchmark loads the Living Meta-analysis's real definition (its eligibility rule and Search Strategy) and runs the real `pipeline.daily_search` on a *blind copy* of it: an in-memory store whose Search Strategy starts at the back-test's as-of date (for example the Seed's last search minus two years), with an empty Screening Ledger and no Included Studies, and whose "today" is the Seed's last search date. The pipeline therefore searches exactly the window the Seed's later studies came from, with the same code, models and prompts as the daily run. The blind copy lives in memory, so a back-test can never write into a real Living Meta-analysis. What it screens is also saved after each search window to a checkpoint outside the evidence store (`benchmark/checkpoints/<set>/`, not committed), so a run stopped by the plan's usage limit or the Spending Cap carries on from it, as the daily run carries on from its ledger. The checkpoint records which back-test it belongs to (Living Meta-analysis, window, queries, eligibility rule, screening version) and a run that differs is refused; a folder that isn't a checkpoint is never written to. It runs only the Search Strategy's PubMed query: other sources' records can change their dates after the fact, so their window isn't blind.

**What it is scored against.** A *back-test set*, a JSON file under `benchmark/back-tests/`, lists the Seed's verdict on the studies whose reports entered PubMed in that window: each study's identifiers (PMIDs, DOIs, registry IDs), whether the Seed included or excluded it, and the Seed's reason for an exclusion. A search hit matches a study when any identifier matches.

- **Sensitivity is counted per Seed-included study**, because a study often has several reports (a main paper, a secondary analysis, a registry record). A study counts as kept when at least one of its records is kept. It is reported for each stage: triage (of studies the search found), eligibility (of studies that passed triage), and overall (of every included study in the set, so search misses count against it).
- **Specificity is counted per record** that does not belong to a Seed-included study. Records of studies the Seed excluded carry the Seed's reason. Every other hit is a record the Seed's own, broader search (it also searched CENTRAL and Embase) would have found and not included, so it counts as a true negative.
- **"Uncertain" counts as kept.** An uncertain eligibility decision goes to a human (an Escalation), so the study is not lost. It is conservative for specificity: an uncertain verdict on a study the Seed excluded is an error. The report gives the number of records held for a human, so readers can see how much of the sensitivity rests on them.
- **Every disagreement is listed** with the automation's reason: each included study the pipeline lost (with the stage and the reason on each of its records), and each other record it kept (with the Seed's reason where the Seed gave one; a record the Seed never named has no Seed decision). Only disagreements with the Seed's final verdict are listed. A record that passed triage and was then rightly excluded at eligibility lowers triage specificity, but it is not a disagreement, and listing every such record would bury the real ones.

Specificity is only as good as the back-test set's identifiers. A secondary report of an included study whose PMID or DOI is missing from the set counts as a record the Seed did not include, so each included study should list every report the Seed cites for it.

**Extraction and RoB agreement.** Each Seed-included study the pipeline kept, and whose Seed data is loaded in the evidence store (the back-test set names it as `evidenceStudy`), is then extracted blind: the real `retrieval` and `extraction.extract` read the first of its records that eligibility included, against the blind definition, as the daily run's inclusion step would. A record held for a human is not extracted, because the daily run waits for the Maintainer too. The result is compared with the Seed's own data for the study:

- **An Outcome agrees** when every arm has the same Treatment, events and total. Agreement is counted on the Seed's binary Outcomes with data, and on the Seed's arms in them; continuous Outcomes wait until extraction gives means (#48). Data the pipeline extracted for an Outcome the Seed has none for is listed, not counted.
- **RoB 2 agreement** is counted on every Outcome both judged, overall and per domain, with Cohen's kappa (`score_rob_agreement`, ADR-0012).
- **Every difference is listed** with the pipeline's own note (why it held the data for the Maintainer or couldn't extract it, or how a design rule changed the numbers, or its RoB 2 support), and a study the pipeline found no source text or answer for is listed as not extracted.

Differences are expected where the Seed and the pipeline apply different rules (the topical Seed's split-body ICC and percentage rounding, ADR-0012; the pipeline's design rules, ADR-0006), or where only an abstract is available; the list is there so each can be traced. This step calls `extraction` and `retrieval` directly rather than `include_eligible`, which would also re-fit the network and write an Update Note: neither is scored, and the Update Note costs a model call. Two consequences differ from the daily run, on purpose:

- **A held study is still scored.** The daily run holds the whole record when any Outcome's data may not match its definition, until the Maintainer decides (#17). The back-test has no Maintainer, so it scores the study's other Outcomes as extracted and lists each held Outcome as not extracted, with why. The Maintainer's decision only ever concerns the held data, so this is what enters once they decide.
- **Every study is extracted against the real definition.** The daily run maps later records to a Treatment added earlier in the same run (ADR-0012). The blind copy already has all of the Seed's Treatments, so only a drug outside the Seed could be new, and its data can't agree with the Seed either way.

A difference in the numbers carries a note only where the pipeline gave one; otherwise the two sets of numbers side by side are the record of it.

**The Pipeline Version** a back-test reports covers every decision the Benchmark scores, screening and extraction (with RoB 2) together (`pipeline.PIPELINE_VERSION`), so a change to either prompt set gives a new report. The Update Note's prompt set is recorded on each Update Note and is not scored, so it is not part of it.

**Before a Search Strategy exists.** A Living Meta-analysis gets its Search Strategy at go-live (#23), and its back-test should come first. So the back-test set may give its own `queries`, used only when the definition has none; when it has one, the set may not, so a back-test never runs a search the daily run wouldn't. The report records the queries it ran.

**Where results go.** Each run writes one report per Living Meta-analysis and Pipeline Version under `benchmark/results/`, checked against `schema/benchmark.schema.json`. The site's Benchmark section reads `benchmark.json`, which collects those reports; the site types come from the same schema.

## Considered Options

- **Calling search and screening directly from the Benchmark.** Simpler, but it would score a copy of the orchestration rather than the daily run itself.
- **A blind copy on disk (a scratch evidence folder).** Faithful, but it needs a writer for definition files and risks being pointed at the real store. The pipeline only needs `load` and `append_to_screening_ledger`, so it now takes any store with those two methods.
- **Benchmark results inside the site snapshot.** The snapshot describes one version of the evidence (#12 makes one per version); Benchmark results describe a Pipeline Version, so they get their own file and schema.

## Consequences

- The blind copy holds no Included Studies, because studies don't yet carry a publication date. Once they do, it should keep the Seed's studies published before the as-of date, so duplicate checks behave as they would have.
- Limitations to state in the paper: the models may have seen the Seed in training; records are searched as PubMed holds them today, not as they looked on their entry date; extraction reads ClinicalTrials.gov results as posted today, which may include results posted after the Seed's last search; the back-test set covers only PubMed-indexed reports.
