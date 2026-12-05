# Escalations are evidence files, and the Maintainer resolves them by commenting on the issue

An Escalation is raised by the daily run, held in the evidence store, and shown to the Maintainer as a GitHub Issue labelled `ready-for-human`. Each Escalation is one YAML file, `evidence/<id>/escalations/<escalation-id>.yaml`, holding the trigger, the subject (a Screening Ledger record or an Included Study), what the automation saw, the issue number and, once decided, the Maintainer's resolution. The Maintainer decides by commenting `/include` or `/exclude` on the issue. The next daily run reads that comment, writes the resolution into the file, closes the issue, and applies the decision from then on.

The evidence store, not the issue tracker, is the record of what was held and why (ADR-0001). A study's status is worked out from these files every time the evidence is loaded: a subject with any unresolved Escalation is held out of every Outcome, and a subject the Maintainer excluded stays out. Nothing else is rewritten. The Screening Ledger keeps the model's original decision (ADR-0005), and Included Study files are never deleted; the resolution supersedes them. So the PRISMA flow, the pooled estimates and the inclusion step all read one rule (`EvidenceState.is_held`, `decision_for`, `pooled_studies`).

The rules (what raises an Escalation, the issue's wording, reading a decision) are pure functions in a new `escalations` module, in the same layer as `screening` and `reporting` (ADR-0003); the pipeline feeds them and saves what they return through `evidence`. The issue tracker is reached only through `issues` (ADR-0006).

The Escalation's id is made from its trigger and subject, so the same trigger on the same subject is raised once, ever: a later run that sees the same uncertain record or the same retraction notice again changes nothing. Every write is ordered so a run that fails partway loses nothing: an Escalation is saved before the ledger entry that caused it and before its issue is opened, and an issue is closed before its resolution is saved, so the next run repeats whichever step was missed.

Only comments from people with a role in the repository (owner, member, collaborator) count, and the latest such comment holding exactly one command wins.

## Outcome definition mismatch (part 2)

Extraction returns data the source may define differently from an Outcome (another timepoint, threshold or measure) apart from the study's own data. The inclusion step raises an `outcome_mismatch` Escalation on the record, and the record waits. The Escalation file keeps that data, after the design rules, so the decision applies to exactly the numbers the Maintainer saw, even though the record is extracted again on the next run. The Maintainer answers `/include` (pool it in the Outcome it was found for), `/map <Outcome id>` (pool it there instead; offered only when one Outcome's data was flagged, and only for Outcomes the study reports nothing for as defined, which the Escalation file lists, so a map never overwrites good data) or `/exclude` (leave that data out). Unlike the other triggers, this decision is about data, not the study: `/exclude` never excludes the study. A `/map` naming any other Outcome decides nothing. The record is raised once; data flagged on a later extraction, which no decision covers, is left out.

Mapping to a Treatment is not a decision here: no trigger asks it, and an arm on a drug new to the network becomes a new Treatment by its own rule (ADR-0012).

The Maintainer saying that a record sharing a registry ID with an Included Study is a separate trial lets it be included alongside that study.

## Every change to the pooled studies is a dated version

A study held, excluded or returned by an Escalation changes the pooled estimates as surely as a new study does, so the daily run publishes a version for it too (ADR-0011). The update step compares the evidence as the last published version saw it (its studies, with each Escalation as it stood on that version's date) with the evidence after the run, and publishes when a study is added or any study's pooling changed. So a hold or decision saved by a run that then failed is published by the next run. Dates are days: a decision recorded by a second, manual run on the day of a version waits for the next version. Its Update Note states, from the Escalation files, who decided what on which issue, for every study it adds that an Escalation was raised on and every study an Escalation holds, or that the Maintainer excluded or returned.

## Considered Options

- **The Maintainer edits the Escalation file and pushes**: no parsing of comments, but it asks for a git commit for every decision, away from the email notification that brought the Maintainer to the issue.
- **Labels on the issue (`decision:include`)**: easy to click, but a label carries no note and no author or time we can record.
- **The issue tracker as the only record**: no evidence files to keep in step, but the evidence store would no longer say on its own which studies a version left out, and an old version could not be rebuilt from git alone.

## Consequences

A journal article sharing a registry ID with an included Registry Result is not escalated: it replaces the Registry Result (ADR-0007). Record-trigger Escalations are keyed by the Screening Ledger record, and an Included Study made from that record links back to it (#12's `extraction.record`), so a decision made on the record carries over. Only Included Studies with a PMID can be checked for retractions.

The daily workflow needs `issues: write`, which ADR-0006 already gave it. Triggers raised outside screening and the retraction check (an Outcome definition mismatch from extraction, and new inconsistency from the re-fit, #18) use the same files and the same rule; each holds its own subjects. A Maintainer who changes their mind after the issue is closed edits the resolution in the Escalation file by hand; the git history keeps both.

New inconsistency is the one trigger that holds a whole update rather than one subject (ADR-0013). It is still one Escalation per subject: one on each Screening Ledger record the held update would have included. Those Escalations share one issue, and the Maintainer's decision on it applies to them all.
