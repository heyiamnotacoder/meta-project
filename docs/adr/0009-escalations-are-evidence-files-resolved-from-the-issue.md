# Escalations are evidence files, and the Maintainer resolves them by commenting on the issue

An Escalation is raised by the daily run, held in the evidence store, and shown to the Maintainer as a GitHub Issue labelled `ready-for-human`. Each Escalation is one YAML file, `evidence/<id>/escalations/<escalation-id>.yaml`, holding the trigger, the subject (a Screening Ledger record or an Included Study), what the automation saw, the issue number and, once decided, the Maintainer's resolution. The Maintainer decides by commenting `/include` or `/exclude` on the issue. The next daily run reads that comment, writes the resolution into the file, closes the issue, and applies the decision from then on.

The evidence store, not the issue tracker, is the record of what was held and why (ADR-0001). A study's status is worked out from these files every time the evidence is loaded: a subject with any unresolved Escalation is held out of every Outcome, and a subject the Maintainer excluded stays out. Nothing else is rewritten. The Screening Ledger keeps the model's original decision (ADR-0005), and Included Study files are never deleted; the resolution supersedes them. So the PRISMA flow, the pooled estimates and the inclusion step all read one rule (`EvidenceState.is_held`, `decision_for`, `pooled_studies`).

The rules (what raises an Escalation, the issue's wording, reading a decision) are pure functions in a new `escalations` module, in the same layer as `screening` and `reporting` (ADR-0003); the pipeline feeds them and saves what they return through `evidence`. The issue tracker is reached only through `issues` (ADR-0006).

The Escalation's id is made from its trigger and subject, so the same trigger on the same subject is raised once, ever: a later run that sees the same uncertain record or the same retraction notice again changes nothing. Every write is ordered so a run that fails partway loses nothing: an Escalation is saved before the ledger entry that caused it and before its issue is opened, and an issue is closed before its resolution is saved, so the next run repeats whichever step was missed.

Only comments from people with a role in the repository (owner, member, collaborator) count, and the latest such comment holding exactly one command wins.

## Considered Options

- **The Maintainer edits the Escalation file and pushes**: no parsing of comments, but it asks for a git commit for every decision, away from the email notification that brought the Maintainer to the issue.
- **Labels on the issue (`decision:include`)**: easy to click, but a label carries no note and no author or time we can record.
- **The issue tracker as the only record**: no evidence files to keep in step, but the evidence store would no longer say on its own which studies a version left out, and an old version could not be rebuilt from git alone.

## Consequences

A journal article sharing a registry ID with an included Registry Result is not escalated: it replaces the Registry Result (ADR-0007). Record-trigger Escalations are keyed by the Screening Ledger record, and an Included Study made from that record links back to it (#12's `extraction.record`), so a decision made on the record carries over. Mapping a held study to a given Outcome or Treatment, the third kind of decision the spec allows, arrives with the Outcome definition mismatch trigger in extraction (#12, #15). Only Included Studies with a PMID can be checked for retractions.

The daily workflow needs `issues: write`, which ADR-0006 already gave it. Triggers raised outside screening and the retraction check (an Outcome definition mismatch from extraction, new inconsistency from the re-fit) use the same files and the same rule; each holds its own subjects. A Maintainer who changes their mind after the issue is closed edits the resolution in the Escalation file by hand; the git history keeps both.
