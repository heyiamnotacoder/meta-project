# Prompt Sets are named, locked values, and screening and extraction take one per call

Tuning the prompts (#89) means running candidate prompts on the same records as the live ones and comparing the scores, without changing what the daily run uses. Until now each stage's prompts were module constants (`screening._prompts`, `extraction._prompts`), and `SCREENING_VERSION` and `EXTRACTION_VERSION` were fixed at import. Running a candidate meant editing the live prompts, and nothing stopped a released prompt set from being edited in place while ledger entries and studies still named it.

**A Prompt Set is a value.** Each stage has a `PromptSet`: its id, models, effort levels, system texts, output schemas and how a record (or a study's source text) is shown to the model. Screening's holds triage and eligibility; extraction's builds its system text and schema from the Living Meta-analysis's definition, as before. A set makes the `LlmRequest`s itself, and its version (`ScreeningVersion`, `ExtractionVersion`) comes from it, so the label a decision records is always the label of the set that made it. `screening.screen(...)` and `extraction.extract(...)` take `prompt_set=`, defaulting to the live set.

**One module per set.** Each stage's sets live in its `prompt_sets` package, one module each, named for its id (`screening_2.py` holds `screening-2`). The registry finds them by listing the package, so a candidate is a new file and a pull request shows it as a diff against the set it came from. A candidate may change a model or an effort level as well as text: that is still a new set, and a new Pipeline Version.

**The live set is chosen in one place per stage:** `LIVE` in `screening/prompt_sets/__init__.py` and in `extraction/prompt_sets/__init__.py`. `pipeline.PIPELINE_VERSION` is built from the two live sets, so it follows them.

**Released sets are locked.** Each `prompt_sets` package has a `lock.json` with the fingerprint of every released set: a SHA-256 of the set's id and every request it makes for fixed specimen inputs (records for screening; one study under a binary-only and a mixed binary, MD and SMD definition for extraction). The fingerprint covers what the model is actually sent, including the schema built from shared enums, so a change to anything a set sends changes it. A test fails if a locked set's fingerprint changes, if a locked set is removed, or if the live set is not locked. Changing a released set therefore means adding a new one, and every ledger entry and study keeps naming text that still exists. The tuning stage (#94, #97, #99) will use `PROMPT_SETS.is_locked(...)` to refuse scoring the held-out records with an unlocked set.

**`screening-2` and `extraction-9` moved over byte for byte.** Their lock entries were taken from the code before the move, so the lock test passing is the proof that every existing ledger entry and Included Study still names exactly what made it.

What is shared between the stages (loading a package of sets, the fingerprint, the lock rules) is `meta_project.prompt_registry`, below screening and extraction in the module layers. The Update Note's prompt is not scored (ADR-0008) and keeps its module constant.

## Consequences

- Changing the specimen inputs changes every fingerprint and fails the lock test: the specimens are part of the lock, and are changed only together with a deliberate re-lock in the same pull request, with the reason stated.
- A shared enum (such as the exclusion categories) can't change without failing the lock either, because locked schemas use it. That is intended: the schema is part of the set. A new enum value needs a new set.
- Old sets stay in the code for good. Their modules are small, and a ledger entry or study naming one can always be traced to its text.
- Locking a set is done by adding its fingerprint to `lock.json`; the lock test prints the current fingerprint of a changed set. Making a set live is changing `LIVE`. #97 and #100 do both in one pull request.

## Considered Options

- **Sets as data files (YAML or JSON):** easy to diff, but extraction's system text and schema are built from the definition by code, so a data file would hold only part of the set and the code that completes it could change under a locked set unnoticed.
- **Hash the source text of each set's module:** simple, but misses changes in shared code a set calls (the schema builders, shared enums), which still change what the model is sent.
- **A golden copy of each set's requests in the test fixtures:** shows the diff on failure, but adds a large file per set to keep alongside the lock; the fingerprint gives the same guarantee, and the set's own module is the readable copy.
