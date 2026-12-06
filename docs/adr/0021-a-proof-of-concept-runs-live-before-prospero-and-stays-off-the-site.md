# A Proof of Concept runs Live before PROSPERO registration and stays off the site

ADR-0016 made PROSPERO registration a launch step before the first daily run, as the spec's launch procedure orders. The Maintainer decided (2026-12-06) to register only after seeing the automation work: each pilot first runs on the trials published between its Seed's last search and today, the Maintainer checks the results, and only then registers. Those results are not shown on the site before registration.

So a definition can record `proof_of_concept: {by, date}`, written by the Maintainer like the Seed sign-off. `LivingMetaAnalysisDefinition.registration` is `registered` once there is a `prospero` number, `proof-of-concept` if only the start is recorded, and `unregistered` otherwise. Either of the first two satisfies the registration step of `go_live_blockers`, so a Proof of Concept is Live and the daily run treats it like any other: same search, screening, extraction, Escalations and dated versions. There is no second code path to keep in step with the real one.

What differs is what is shown:

- **The site.** `EvidenceState.ready_to_publish` is false during a Proof of Concept, so neither its current page nor its versions are published. Once the `prospero` number is added, everything is published, and each version written meanwhile carries `proofOfConcept: {since}` in its frozen snapshot, which the page shows as a note. Frozen versions are never rebuilt (ADR-0011), so that mark stays.
- **The Skeletons** leave the site once a real Living Meta-analysis is on it or Live, so they do not come back while the pilots are kept off it.
- **What the Maintainer sees instead.** Each daily run that adds trials found by the search reports them on the issue "Proof of Concept: <id> included new trials", with the version's Update Note and the path of each study file, so the extracted numbers can be checked against their source. When the search, having been more than a week behind, reaches today (the end of the catch-up from the Seed's last search), the issue "Proof of Concept: <id> has searched up to today" gives the counts: the time to recheck everything. Each kind of report keeps one title, so the GitHub adapter adds later ones as comments on the open issue (ADR-0006).

## Considered Options

- **Show the results on the site, marked unregistered**: the Maintainer chose not to: nothing before registration is shown.
- **Drop the PROSPERO step from the gate and show "not registered" on the page**: simplest, but starting unregistered would not be a recorded decision, and the results would be public.
- **A separate trial run that writes only a report**: the results would not come from the real update path, so they would not show that the real one works.

## Consequences

The evidence files, the frozen versions included, are committed to the public repository as usual, so the results are not secret, only unpublished on the site.

PROSPERO accepts a review only before its data extraction is finished. The registration should say that a proof-of-concept run of the automation came first; the marked versions are its record.

Spec story 73 (the protocol fixed before the automation ran) holds only from the registration date. The marked versions show readers which updates came before it.
