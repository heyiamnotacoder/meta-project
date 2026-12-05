# An update is one commit that adds a frozen, dated version

When the daily run includes a new study in a Living Meta-analysis, everything that update changes is worked out in memory first: the extracted Included Studies, the fit of every Outcome before and after, the difference between the two, the Update Note, and the site snapshot of the new version. Only then does `evidence` write it, in one call, and all of it lands inside that Living Meta-analysis's folder:

    evidence/<id>/studies/<study>.yaml          the new Included Studies, with extraction provenance
    evidence/<id>/source-texts/<study>.md       the text each was extracted from (ADR-0014)
    evidence/<id>/update-notes/<version>.yaml   the Update Note: facts from code, prose, Pipeline Version
    evidence/<id>/versions/<version>.json       the frozen site snapshot of this version

The daily workflow commits each changed Living Meta-analysis folder as one commit, so an update (its new Screening Ledger lines included) is one commit, and a failed run never leaves half an update to commit: if anything fails before the write, the eligible record is still waiting in the ledger and the next run tries again.

A version's id is its date (`2026-12-03`). A second update of the same Living Meta-analysis on the same day, which only a manual re-run can cause, gets `2026-12-03-2`. Each version has its own page on the site at `#/<id>/<version>`, built from its frozen file.

Version files are frozen: written once by the update that made them and never rebuilt. A researcher who cites "the version of 2027-03-04" must see the same numbers years later, even after the statistics engines or the reporting code change. Re-fitting old evidence with today's code would quietly change a cited version. The site's current page, by contrast, is rebuilt from the evidence store at every deploy, so it always shows what the code and evidence give today.

## Considered Options

- **Rebuild every version from git history at deploy**: no stored snapshots, but a cited version changes whenever the code does, and the Bayesian engine would re-fit every past version on every deploy.
- **Version files outside `evidence/` (for example `site/versions/`)**: they are site data rather than evidence, but they would then be written by a second module, and an update would span two folders, so "one Living Meta-analysis folder, one commit" would no longer hold.
- **The Update Note only inside the frozen version file**: one copy, but the Update Note is evidence (spec #1), and reading it back would mean parsing site JSON in `evidence`.

## Consequences

The snapshot schema must stay readable for every version already published: a new field is optional, or comes with a one-off migration that changes the shape of old version files but never their numbers. Building the site checks every committed version file against the current schema, and the snapshot contract test builds the site from the real `evidence/` folder, so a breaking change fails CI. A version file holds one Living Meta-analysis in the same `SiteSnapshot` shape as the current snapshot, so the site renders both with the same components.
