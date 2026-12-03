# Escalations are evidence files, and the Maintainer resolves them by commenting on the issue

An Escalation is raised by the daily run, held in the evidence store, and shown to the Maintainer as a GitHub Issue labelled `ready-for-human`. Each Escalation is one YAML file, `evidence/<id>/escalations/<escalation-id>.yaml`, holding the trigger, the subject (a Screening Ledger record or an Included Study), what the automation saw, the issue number and, once decided, the Maintainer's resolution. The Maintainer decides by commenting `/include` or `/exclude` on the issue. The next daily run reads that comment, writes the resolution into the file, closes the issue, and applies the decision from then on.

The evidence store, not the issue tracker, is the record of what was held and why (ADR-0001). A study's status is worked out from these files every time the evidence is loaded: a subject with any unresolved Escalation is held out of every Outcome, and a subject the Maintainer excluded stays out. Nothing else is rewritten. The Screening Ledger keeps the model's original decision (ADR-0005), and Included Study files are never deleted; the resolution supersedes them. So the PRISMA flow, the pooled estimates and the inclusion step all read one rule (`EvidenceState.is_held`, `decision_for`, `pooled_studies`).

The Escalation's id is made from its trigger and subject, so the same trigger on the same subject is raised once, ever: a later run that sees the same uncertain record or the same retraction notice again changes nothing. The file is saved before its issue is opened, so a run that fails in between opens the issue next time instead of losing the Escalation.

Only comments from people with a role in the repository (owner, member, collaborator) count, and the latest such comment holding exactly one command wins.

## Considered Options

- **The Maintainer edits the Escalation file and pushes**: no parsing of comments, but it asks for a git commit for every decision, away from the email notification that brought the Maintainer to the issue.
- **Labels on the issue (`decision:include`)**: easy to click, but a label carries no note and no author or time we can record.
- **The issue tracker as the only record**: no evidence files to keep in step, but the evidence store would no longer say on its own which studies a version left out, and an old version could not be rebuilt from git alone.

## Consequences

The daily workflow needs `issues: write`, which ADR-0006 already gave it. Triggers raised outside screening and the retraction check (an Outcome definition mismatch from extraction, new inconsistency from the re-fit) use the same files and the same rule; each holds its own subjects. A Maintainer who changes their mind after the issue is closed edits the resolution in the Escalation file by hand; the git history keeps both.
