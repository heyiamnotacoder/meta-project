# New Treatments are added in their own file, never by rewriting the definition

When an Included Study has an arm on an eligible drug that is not in the network yet, the daily update creates a new Treatment (spec #1, story 49). The extraction model names it at the Seed's level of detail, in the style of the existing Treatment names (for example drug and dose), because the Treatment list it sees is the only statement of that granularity. A new name that matches an existing Treatment (ignoring case, spaces and punctuation, so "5mg" is "5 mg") maps to it, so a second trial of the drug never creates a duplicate. Within one run, later records are extracted against the network that already includes Treatments created earlier in the run.

The new Treatment is written in the same update as the study that needs it (ADR-0011), to:

    evidence/<id>/added-treatments.yaml   id, name, the version that added it, the study it was created for

`evidence` reads it after `living-meta-analysis.yaml` and appends its Treatments to the definition's, so every module sees one Treatment list. The Update Note announces each one ("New Treatment: …, created for …").

## Considered Options

- **Append to `living-meta-analysis.yaml`**: one list, but the definition is hand-written and commented, and a YAML round trip would drop the comments. It would also mix the Seed's Treatments with ones the automation made, which a reader of the file must be able to tell apart.
- **One file per new Treatment**: mirrors studies (ADR-0004), but new Treatments are rare and a single short list reads more easily.

## Consequences

A Maintainer who disagrees with a new Treatment (wrong granularity, or the same drug as an existing node) edits `added-treatments.yaml` and the study files that use it, as with any evidence correction. Class-level sensitivity analyses, where the Seed reports one, will need each new Treatment's class too; that is left to the ticket that adds them.
