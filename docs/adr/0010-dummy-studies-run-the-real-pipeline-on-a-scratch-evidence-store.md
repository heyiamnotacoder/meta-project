# Dummy Studies run the real pipeline on a scratch evidence store, and the evidence store refuses them anywhere else

The Benchmark (#21) must show that each decision rule behaves as described, and that a Dummy Study can never be written into a real Living Meta-analysis.

Each Dummy Study runs alone through the real daily pipeline: a scratch copy of a made-up benchmark Living Meta-analysis (`benchmark/dummy-studies/`, `purpose: benchmark`) on disk, a search source that finds only that study's record, and the Pipeline Version's real models. Its `Expectation` then reads the known correct outcome off the evidence state the run left behind. The scratch copy is deleted afterwards.

We chose a real `EvidenceStore` on a scratch folder over an in-memory store (as the back-test uses, ADR-0008) because the rules still to come (#12 to #18) write Included Studies, Escalations and Update Notes. An in-memory store would have to re-implement each write, and the Dummy Studies would then test the copy instead of the real code.

Since #12 and #16, "the real daily pipeline" is the whole `pipeline.daily_run`: screening, Escalations, the retraction check, then retrieval, extraction with the design rules, and inclusion. A Dummy Study carries the source text retrieval would find for it, so extraction reads the same kind of text as for a real trial. The issues a run opens for its Escalations go to a scratch tracker, never GitHub. A Dummy Study about something that happens after inclusion, such as a retraction, runs a second daily run the next day, when PubMed links the notice to its article.

The guard against leaking lives in `evidence`, the only module that writes the store (ADR-0001): a Dummy Study's record always comes from the reserved `dummy` source, and every write path refuses a `dummy` record unless the Living Meta-analysis's `purpose` is `benchmark`. So the guarantee holds even if Benchmark code is pointed at the real store by mistake.

Every decision rule in the spec is listed in `src/meta_project/benchmark/_rules.py` with the ticket that builds its stage. A rule without a Dummy Study is reported as "awaiting #N", never left out, so the report always shows what is and is not yet tested.

Seam 2 is part of the same run: each NMA engine is fitted to its reference fixtures and every quantity is scored against the spec's tolerance. An engine not built yet is a pending suite naming its ticket.

## Consequences

- Each ticket that adds a rule's stage also adds its `Expectation` and Dummy Study (and any `evidence` write path it adds must call the Dummy Study guard).
- A run is tied to the Pipeline Version and the git commit, and is written to `benchmark/results/benchmark-run--<pipeline-version>.json`; the site's Benchmark page shows the latest run for each Pipeline Version.
