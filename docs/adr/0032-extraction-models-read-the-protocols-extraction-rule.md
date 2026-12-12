# Extraction models read the protocol's extraction rule

Extraction tuning (#100) compares what an extraction Prompt Set extracts with the Reference Extraction (ADR-0030). The reference extractors took each Outcome's data by rules the protocol and the reference procedure (`docs/reference-review.md`) set: a time window (systemic: 8 to 16 weeks of treatment, the primary endpoint if inside it, else the latest visit inside it; topical: the visit closest to 12 weeks within 1 to 16), the analysis set, which instrument counts for an Outcome and in what order, and how arms map to Treatments. The models saw none of it: each Outcome's one-line name, and "use the primary timepoint of the Outcome as the trial defines it". On the baseline (extraction-10) most disagreements were exactly this: a week-24 primary endpoint where the window takes week 16, the children's DLQI held as another scale, an induction period where the protocol takes the randomised one. As with screening (ADR-0029), a Prompt Set tuned against that gap would learn the gap, not the rules.

**Each pilot's definition has an `extraction_rule`: the protocol's rules for the data each Outcome takes.** It names its protocol file and is that file's data extraction field word for word (`docs/prospero/<pilot>.md`, "Data extraction from published articles and reports"; a test keeps them the same). Where each part comes from:

- **The reference procedure** (`docs/reference-review.md`, "What to extract" and "Mapping arms to Treatments"): the time window, the analysis set and missing-data handling, each Outcome's definition and its instruments in order, events from a percentage rounded half up, drug-dose-frequency (systemic) or drug-concentration and potency class (topical) nodes with a background treatment ignored.
- **The Maintainer's answers on the Reference Extraction** (#98, `benchmark/reference/extraction-sign-off-2026-12-11.md`), written for any trial: an IGA given only as a mean score has no numbers (call 1); counts from the randomised arm sizes when only percentages and the allocation are given (2); the children's DLQI counts as DLQI (5); serious adverse events over a longer period when that is all the trial gives (7); a visit after treatment ended counts if it is in the window (8); a 3-point itch response when no 4-point one is given (9); a registry's unlabelled spread (10); separately randomised cohorts combined (11); a dose without its loading dose, or with no dose given, is its own Treatment (12, 13); rescue treatment in every arm ignored (14). The sign-off filed 1, 2, 5 and 7 under trial-specific calls; the Maintainer is asked to confirm them as rules, since they now bind every trial.
- **The reference extractors' readings, settled without a question to the Maintainer** (#98): weeks of treatment count from randomisation, and model-estimated responder rates are used as given. They are each one trial's reading in the tuning set, so they go to the Maintainer with the others.

His answers about one trial alone (which arm of one trial is the placebo arm, which body-area score one trial's Outcome uses) stay out. Prompt Sets from extraction-11 on send it to the model beside the Outcomes and take the time point and analysis from it; the general extraction rules of the Prompt Set (copy the spread given, a mismatch goes to a person) are unchanged, and the protocol's rules win where they say more. A definition without a rule gets the trial's primary time point, as before.

## Considered Options

- **Put the rules in the Prompt Set.** The prompts are shared by both pilots and every later Living Meta-analysis; time windows and instrument orders are each review's own, and a list per pilot in a shared prompt is the protocol in the wrong place.
- **Richer Outcome names.** Each Outcome's `name` is also what the site shows; the rules cut across Outcomes (one time window, one analysis set), so a field per Outcome would repeat them.
- **Leave the rules to the Maintainer's Escalations.** The daily run has no human check on extraction (PROSPERO), so a rule the model can't see is a wrong number pooled.

## Consequences

- One specimen definition now has an extraction rule, so a Prompt Set's lock covers how it sends the rule. Sets before extraction-11 read no rule: their requests, and so their fingerprints, did not change.
- Each extraction tuning report records the rule the run was made with (`extractionRule`), as screening reports record theirs (ADR-0029); the rule's history is git's.
- The PROSPERO drafts gain a data extraction field per pilot, which the registration pastes after the common text.
- Earlier tuning reports and the extraction-10 baseline were run without the rule; their logs say so.
