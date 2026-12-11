# Extraction models read the protocol's extraction rule

Extraction tuning (#100) compares what an extraction Prompt Set extracts with the Reference Extraction (ADR-0030). The reference extractors took each Outcome's data by rules the protocol and the reference procedure (`docs/reference-review.md`) set: a time window (systemic: 8 to 16 weeks of treatment, the primary endpoint if inside it, else the latest visit inside it; topical: the visit closest to 12 weeks within 1 to 16), the analysis set, which instrument counts for an Outcome and in what order, and how arms map to Treatments. The models saw none of it: each Outcome's one-line name, and "use the primary timepoint of the Outcome as the trial defines it". On the baseline (extraction-10) most disagreements were exactly this: a week-24 primary endpoint where the window takes week 16, the children's DLQI held as another scale, an induction period where the protocol takes the randomised one. As with screening (ADR-0029), a Prompt Set tuned against that gap would learn the gap, not the rules.

**Each pilot's definition has an `extraction_rule`: the protocol's rules for the data each Outcome takes.** It names its protocol file and is that file's data extraction field word for word (`docs/prospero/<pilot>.md`, "Data extraction from published articles and reports"; a test keeps them the same). It holds the reference procedure's rules for that pilot and the Maintainer's general answers from the Reference Extraction (#98: children's DLQI counts as DLQI, a dose without its loading dose or with no dose given is its own Treatment, separately randomised cohorts are combined, a registry's unlabelled spread, percentages without an arm size), written for any trial. His answers about one trial stay out. Prompt Sets from extraction-11 on send it to the model beside the Outcomes and take the time point and analysis from it; the general extraction rules of the Prompt Set (copy the spread given, a mismatch goes to a person) are unchanged, and the protocol's rules win where they say more. A definition without a rule gets the trial's primary time point, as before.

## Considered Options

- **Put the rules in the Prompt Set.** The prompts are shared by both pilots and every later Living Meta-analysis; time windows and instrument orders are each review's own, and a list per pilot in a shared prompt is the protocol in the wrong place.
- **Richer Outcome names.** Each Outcome's `name` is also what the site shows; the rules cut across Outcomes (one time window, one analysis set), so a field per Outcome would repeat them.
- **Leave the rules to the Maintainer's Escalations.** The daily run has no human check on extraction (PROSPERO), so a rule the model can't see is a wrong number pooled.

## Consequences

- Prompt Sets that read the rule (extraction-11 on) are fingerprinted on specimens without one (`_specimens.py` is unchanged, so locked sets keep their fingerprints); the rule's own history is git's, as the eligibility rule's is.
- The PROSPERO drafts gain a data extraction field per pilot, which the registration pastes after the common text.
- Earlier tuning reports and the extraction-10 baseline were run without the rule; their logs say so.
