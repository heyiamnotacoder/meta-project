# The update checks compare each Outcome's fit before and after, and a held update reuses the Escalation files

Two checks look at an update as a whole (spec #1, ticket #18). A **Conclusion Flip** (a Treatment-vs-placebo interval moves across no effect, an effect changes direction, or the top-ranked Treatment changes) still publishes, but its Update Note is marked `pending_human_check`, the site shows the mark, and an issue asks for the check. **New significant inconsistency** (a node-split, or the global design-by-treatment test, with p < 0.05 where it was not before) holds the whole update.

Both are decided by one pure function, `reporting.review_update`, from each Outcome's `NetworkFit` before and after. It reads only the engine-neutral parts of the fit, plus the global test through one function that the type checker makes every new engine's diagnostics pass through, so the same rules hold for the frequentist and Bayesian engines. Placebo is the network's reference Treatment, and the vs-placebo intervals are read from the league table. The review is a field of `VersionDifference`, so the Update Note's facts about a flip come from the same place as its other facts.

A held update writes nothing but Escalations (ADR-0009): one `new_inconsistency` Escalation on each Screening Ledger record the update would have included. Each record is then held (`decision_for` is `uncertain`), so it is not extracted again, and its id stops the Escalation from being raised twice. The Escalations of one held update share one issue and one decision, because the update was held as a whole. `/include` lets the records in; `/exclude` leaves them out.

The update is compared with the last published version (`EvidenceState.as_last_published`), as every Update Note is. Only the new studies can hold it. A change in pooling alone never holds it: a study held or excluded by another Escalation, or a Maintainer's decision, is a human's doing already. So the review's baseline for inconsistency is the update without its new studies, and inconsistency already significant there is not new.

When the Maintainer includes a held record, the next run must not hold it again for the inconsistency they accepted. So the accepted new studies are part of that baseline: a test already significant there is not new, by the same rule as for inconsistency that was there before the update. A test that another new study makes significant still holds the update. If a held update also contains a record the Maintainer already let in, that record waits for the next run rather than being published alone.

## Considered Options

- **Remember the accepted p-values instead of re-fitting with the accepted studies**: no extra fit, but the decision would be tied to numbers that change whenever the engine or the rest of the evidence does.
- **One issue per held record**: no change to `open_issues`, but the Maintainer would make the same decision several times for one inconsistency, and could make different ones.
- **Record a Conclusion Flip as an Escalation file with `/include` and `/exclude`**: it would reuse the files and the issue machinery, but neither command means anything for a published update. A Conclusion Flip stays a soft Escalation in the glossary's sense: an issue for a human, with no hold.

## Consequences

Inconsistency already in the network before an update never holds a later update, even one that makes it worse: only a test that becomes significant counts. For an Outcome fitted for the first time, any significant inconsistency is new.

Clearing a Conclusion Flip's mark is not built yet. The mark stays on the version that flipped, which keeps it as a record of what was published. The site's banner shows only while the latest update is a flip. Recording a human's check from the issue, as ADR-0009 does for decisions, is the natural next step.

The flip's issue is opened just after the update is written. If the run fails in between, the update stays published and marked, and the run-failure issue (ADR-0006) reaches the Maintainer instead of the flip's own issue. A held update's issue has a title without a count, so a run that fails after opening it adds the remaining studies to the same open issue rather than opening a second one.
