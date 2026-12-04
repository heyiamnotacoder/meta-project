# Three search sources, one record per trial report, and Registry Results that give way to their publication

The daily search queries PubMed, Europe PMC and ClinicalTrials.gov (spec #1, story 39). Each source has its own adapter in `search` and its own date to filter on: PubMed's entry date (EDAT), Europe PMC's first index date (`FIRST_IDATE`), and ClinicalTrials.gov's last update post date. ClinicalTrials.gov is asked only for studies with posted results, because a registry entry without results has no data to pool. Posting results updates that date, so a trial enters the search on the day its results appear.

Every search hit has a **kind**: `journal_article`, `preprint` or `registry_result`. The adapters set it: Europe PMC's `PPR` source or a `Preprint` publication type, PubMed's `Preprint` publication type, and every ClinicalTrials.gov hit is a `registry_result`.

## Duplicates

A hit is dropped as a duplicate when any of these holds, checked against the Screening Ledger and against the hits already kept in the same window:

- its ledger key (`<source>:<id>`) is there;
- its PMID is there, or its DOI (compared case-insensitively, without a `doi.org` prefix);
- it is a `registry_result` and its registry ID is carried by a journal article or Registry Result that was kept and not excluded. An excluded record (a commentary or protocol paper that cites the trial, say) never hides the trial's Registry Result. If one is hidden within a window by an article that is then excluded, the next day's overlapping window finds the Registry Result again and screens it.

Within a window, journal articles are considered first, then preprints, then Registry Results, so a trial found in all three sources is screened once, as its journal article.

A shared registry ID does **not** drop a journal article. A journal article whose trial was screened earlier as a Registry Result is that trial's publication, and it must be screened so it can replace the Registry Result. A journal article sharing a registry ID with another journal article is a secondary analysis or a longer follow-up: that is an Escalation (#17), not a silent duplicate. Preprints never drop anything by registry ID, since they are never evidence.

## Preprints

A preprint is rejected by a fixed rule before any model sees it, and the ledger says so: the entry has `rule_exclusion: {rule: preprint, reason}` and no triage or eligibility judgement. It costs nothing and its reason can't vary with a model.

## Registry Results in the evidence

An Included Study says what reports it: `report: journal_publication` (the default) or `report: registry_result`, plus its `registry_ids`. Including studies goes through one pure function, `EvidenceState.with_studies`, which enforces "patients are never counted twice":

- a journal publication sharing a registry ID with an included Registry Result **replaces** it;
- a Registry Result whose trial is already included is refused, and so is any other overlap of registry IDs (the screening Escalation, #17, catches those first).

The same rule holds when the evidence is read: a Registry Result whose journal publication is also on file is left out, even if its file has not been removed yet. Two journal publications sharing a registry ID are still read as they are, because a Seed's own data may split one trial that way.

The site labels each Included Study that is a Registry Result.

## Considered Options

- **Merge duplicates into one record with every source's ids**: more complete identifiers, but PubMed and Europe PMC carry the same ids for the same article, and the merge rules add more code than they save.
- **Deduplicate journal articles by registry ID too**: one rule for everything, but it would silently hide a trial's publication behind its Registry Result, and hide secondary analyses that need a human.
- **Ask the triage model to reject preprints**: one path for every record, but a deterministic fact doesn't need a model, and a model can get it wrong.

## Consequences

Ledger lines gain `kind` and `rule_exclusion`; `triage` is null for a rule exclusion. Lines written before this change have neither key and are read as journal articles screened by the models, which is what they were. The Screening prompts mention registry entries, so the prompt set moves to `screening-2`. A trial screened as a Registry Result and later as its journal article has two ledger lines, one per report, which is how PRISMA 2020 counts reports.
