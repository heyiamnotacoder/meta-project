# A Living Meta-analysis goes live when its launch steps are recorded in its definition

The spec's launch procedure (#1) puts the human steps before the first daily run: check the loaded Seed data by hand, pass Seed Reproduction, register on PROSPERO, then start the daily run. Ticket #23 switches the living loop on. We make the order a rule the daily run enforces, not a checklist someone has to remember.

`EvidenceState.go_live_blockers` lists, in launch order, what still stands before a Living Meta-analysis's first daily run: the Maintainer's sign-off of the Seed data (`seed.data_signed_off`), a Seed Reproduction that accounts for every estimate, a PROSPERO number (`prospero: CRD…` in the definition) and a Search Strategy. `run_daily_update` runs only Living Meta-analyses with no blockers and reports the others with their blockers, so the daily workflow's log says why a pilot is not searched yet. Each step is recorded in the definition by the person who did it, in a commit, so going live is one reviewed change and its date is in the history. Nothing else needs switching on: the scheduled workflow already runs every day.

The PROSPERO number is part of the definition because a peer reviewer must see that the protocol was fixed before the automation ran (spec story 73). Registering before the first run also keeps the review eligible: PROSPERO turns away reviews whose data extraction is finished. The number is shown on the Living Meta-analysis's page, linked to its record. Older numbers have 11 digits after `CRD` and newer ones 12, so the parser accepts both and nothing else.

A Search Strategy's first window must start at the Seed's last search date (spec #1), so a definition that has both refuses a different `search.seed_last_search`.

Skeleton Living Meta-analyses (`purpose: skeleton`) are never live. The site shows them only while no real Living Meta-analysis is ready to publish, so they leave the site with the first pilot's page, as the glossary says, without deleting their folders. The tests that check the snapshot contract against the Skeletons build from copies of those folders, so they do not depend on how far the pilots have got.

## Considered Options

- **A `live: true` switch in the definition**: one more field for the Maintainer to set, which could be set before the steps it stands for. The steps themselves are already recorded, so the switch would only repeat them.
- **Start the daily run as soon as there is a Search Strategy**: the pipeline would extract and publish onto Seed data nobody has checked, `seed-reproduce` refuses once there are daily updates, and PROSPERO could reject the registration.
- **Delete the Skeletons at go-live**: recoverable from git, but it removes the fixture the snapshot contract tests use and must be remembered on the day.

## Consequences

The Benchmark's back-test and Dummy Studies call `daily_search` and `daily_run` directly, not `run_daily_update`, so the gate does not apply to them.

A pilot is not searched until all four steps are done, even if its page is already on the site. Signing off the Seed data puts its page on the site; adding the PROSPERO number then starts the daily run, which catches up on everything since the Seed's last search, at most 500 records a day (ADR-0005).

Amended by ADR-0021: a recorded Proof of Concept can stand in for the PROSPERO number, so the daily runs can start before registration, off the site.
