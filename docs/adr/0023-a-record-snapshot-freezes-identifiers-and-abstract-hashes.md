# A Record Snapshot freezes a Living Meta-analysis's search once, with identifiers and abstract hashes

Prompt tuning (#89) scores candidate screening prompts against a reference standard that two reviewers build, over and over. Every scoring run has to screen exactly the same records, and the reviewers have to judge those same records. The daily search can't give that: it catches up at most 500 records a run, and what it finds depends on what is already in the ledger. So each Living Meta-analysis's Search Strategy is run once over its whole Proof of Concept window, from the Seed's last search to a snapshot date, and the records found are frozen: the **Record Snapshot** (#91).

**How it is taken.** `meta-project-benchmark snapshot <living-meta-analysis> --through <date>` reads the Search Strategy from the evidence store (read only), runs the daily search's own adapters (PubMed, Europe PMC, ClinicalTrials.gov) over the daily search's 30-day windows, in one sitting, and keeps each record once by the daily search's rules (ADR-0007): the same ledger key, PMID or DOI is the same record, and an article is kept over its preprint. It writes nothing to the evidence store and screens nothing. A snapshot already in place is never replaced.

One rule differs from the daily search. There, a Registry Result is dropped when a journal article not excluded names its registry ID. In a snapshot nothing is screened yet, and an article's registry IDs only say which trials it names: a review that cites a trial carries its NCT number too. The daily run screens such a Registry Result once the review is excluded (its search reaches 30 days back). So the snapshot keeps every Registry Result whose own key, PMID or DOI is new, and holds every record the daily run could come to screen. The price is that it also keeps Registry Results of trials an article in the snapshot does report, which the daily run would drop for good once it includes that article: in the systemic snapshot, 49 of the 100 Registry Results share an NCT number with an article. The reference standard groups a trial's records into one study (#92), so those records cost the reviewers a little time and leave study-level sensitivity unchanged.

**What is committed.** `benchmark/reference/<living-meta-analysis>/`:

- `snapshot.json`: the Living Meta-analysis, the window (`searched_from`, `through`), when it was taken and by which commit, the exact queries, and the record count by source.
- `records.jsonl`: one line per record, oldest entry date first: its ledger key, source and own id, kind, title, entry date, PMID, DOI, registry IDs, and the SHA-256 of its abstract as the adapter produced it.

The abstracts are not committed: the repository is public (ADR-0018), and abstracts belong to their publishers. `RecordSnapshot.load(fetchers)` fetches each record again by its own id (PubMed `efetch`, a Europe PMC `EXT_ID` query, ClinicalTrials.gov `filter.ids`) and returns every record with today's abstract and the frozen identity, title and date. It lists the records whose abstract no longer matches its hash, and those the source no longer has (their abstract is empty, so they are judged on the title). Those lists say which records a scoring run did not see exactly as the reference reviewers did.

**Why the other sources are in.** A back-test runs only PubMed, because the other sources' dates can move after the fact and a past window wouldn't stay blind (ADR-0008). A snapshot isn't blind: it is the record set the Proof of Concept will meet, so it searches every source the daily run searches, and freezing it is what stops the dates from moving under it.

## Considered Options

- **Commit the abstracts**: loading would need no network and nothing could drift, but the repository is public and the abstracts aren't ours to republish.
- **Keep the snapshot outside the repository** (like back-test checkpoints): nothing to redistribute, but then the reference standard, the scoring runs and the paper would rest on a file nobody else can check.
- **Let the daily run catch up and freeze its ledger**: it would take about nine days per Living Meta-analysis, every record would be screened by prompts we are about to replace, and the ledger would only hold what the daily search's rules let through.

## Consequences

A Registry Result whose trial also has an article in the snapshot is screened as its own record. Record-level scores count it, so a scoring run (#94) should report Registry Results apart, or leave out those whose study an article in the snapshot already reports, to compare with what the daily run would screen. ClinicalTrials.gov builds a Registry Result's "abstract" from the entry's summary, conditions, interventions and design, so a sponsor's later edit shows up as a changed abstract; the record is still screened, on the current text. Loading needs the network and takes a few minutes per Living Meta-analysis. A snapshot's `through` must be before the day it is taken, so it freezes only finished days.
