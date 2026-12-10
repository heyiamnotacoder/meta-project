# The Maintainer settles the check list in a verdict file, and sign-off writes the Reference Set

The check list (ADR-0026) asks the Maintainer about every disagreement, every grouping the reviewers made differently, every agreed include and a sample of agreed excludes. The Maintainer answers in chat, in plain words, and is not expected to edit files (#93). An agent records the answers.

**Answers are verdicts in `maintainer.jsonl`**, beside the check list: one decision line per record the Maintainer settled, in the reviewers' format, plus the check-list item it answers (`D1`, `G2`, `I14`...) and a `note` with the Maintainer's words or how the verdict was reached. Every record of a D or G item needs a verdict. An I or E item the Maintainer approves needs none; a verdict on one overturns both reviewers. Every other record keeps what both reviewers decided, in the first reviewer's words.

**`meta-project-benchmark sign-off <folder> --by <name> --on <date>`** draws the check list again from the reviewers' files and the seed on file, refuses if it no longer matches `check-list.json` (the verdicts must answer the items the Maintainer read), refuses unsettled D or G items and verdicts on records their item does not hold, checks the result like a reviewer's file, and writes `reference-set.jsonl` and `reference-set.json` with `signedOff`, once. `--check` writes nothing. `split` then cuts the Batches from it.

## Considered Options

- **Edit `reference-set.jsonl` by hand after copying the agreed lines**: no new code, but nothing would show which lines the Maintainer changed and why, or that every disagreement was settled.
- **Record verdicts per check-list item only (`D1 exclude`)**: shorter, but an item can hold several records (a G item, an I study) that need different calls, and the Reference Set needs a reason and study for each.

## Consequences

The Maintainer's changes stay visible apart from the reviewers' files, so the paper can count how often the Maintainer overturned the agents and why. Where the reviewers agree on a decision but word the reason or label the study differently, the first reviewer's line stands; their study groupings are the same (else the item is a G item).
