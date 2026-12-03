# The git repository is the evidence database

All evidence (Included Studies, extracted per-arm data, Outcome definitions, Search Strategies, screening decisions) lives as plain text files in this repository, and every automated update is a commit. We chose this over SQLite or a hosted database because a publishable living meta-analysis must be able to show exactly what any past version looked like and which decision changed it; git gives that history, diffing and attribution for free, and needs no secrets or running service inside GitHub Actions.

## Considered Options

- **SQLite file committed to the repo**: queryable, but binary diffs make the audit trail unreadable.
- **Hosted Postgres/Supabase**: real queries and concurrency, but adds secrets, cost, and no built-in version history.

## Consequences

The website must be generated from the repository (static build), and concurrent automated runs must be serialised so two updates never commit conflicting changes to the same Living Meta-analysis.
