## Global Rules
- Never accidentally delete any infrastructure, before deleting always think can this deletion recoverable? If NO ask user for advide.
- Always build code cleanly, modularly, and with proper architecture and separation of concerns. Never simply bolt on a feature because I asked for it. If you can’t find an easy way to build it naturally, and you'd recommend a refactor to make the whole thing cleanly, stop your work ahead of time and say so. 
-------------
## Suggestion
- write/design tests first then write code. Dont spam tests -- use them for important things. use typesafety (typechecks, lints).
- write with test driven devlopment intent (in red-green-refactor manner).
- For a feature that adds a service, module or data model, discuss the best suited architecture first.
- Ship features and non-trivial code fixes by PR (create a PR -> use code review on that PR -> fix -> merge only when the user says so). Docs that are only read, not run, can be changed without a code review. The scheduled daily update follows the merge rule in `docs/daily-run.md` instead.
- writing test: end to end test are good but they slow down the whole process, so try to write few of them and write contained partial test which help in testing the code that is relavant.

## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues for heyiamnotacoder/meta-project (via the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root, created lazily when needed. See `docs/agents/domain.md`.
