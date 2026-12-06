# The daily run, from a Claude Project

The daily update runs on the Maintainer's Claude subscription (ADR-0020). Every day a Claude Project scheduled task starts a fresh session with this repository and the prompt "Run today's daily update by following docs/daily-run.md". The session does what follows. These steps are the Maintainer's standing instructions for that session, including the merge.

0. **Check yesterday's run landed.** If a pull request titled `Daily update …` is still open, don't run: today's run would start without its ledger lines and spend log, screen the same records again, and conflict with it. Report the open pull request and stop.
1. **Start from the latest main.** `git fetch origin main`, then `git checkout -B <your working branch> origin/main`.
2. **Run the update.** Run `scripts/daily-update-claude-code.sh` as a background command with the longest timeout (two hours), and wait for it to exit. It searches, screens and includes with the Claude Code backend, then commits each Living Meta-analysis that changed and the spend log. It ends with `committed=true` or `committed=false`. The Spending Cap is `LLM_MONTHLY_CAP_USD` from the session's environment (set it in this Claude environment's variables; the repository variable doesn't reach a session), $50 if unset. A non-zero exit means part of the run did not finish. The run has then opened an issue itself ("Daily run failed", "Claude usage limit reached" or "LLM spending cap reached"), and what it finished is still committed.
3. **Nothing committed:** stop here and report.
4. **Otherwise publish it.** Push the branch and open a pull request titled `Daily update <YYYY-MM-DD>`, not a draft, with the run's printed summary as its body. Then wait for CI, which takes about 10 minutes.
5. **Merge only if both hold:** every check passed, and every changed file is under `evidence/` or `llm-spend/`. Merge with `merge_method=rebase`, so that each update stays one commit on main (ADR-0011). Merging to main rebuilds and deploys the site. If either does not hold, leave the pull request open and say why.
6. **Report** in one short message what each Living Meta-analysis screened and published, the issues the run opened, and the pull request.

Don't change code, prompts or evidence by hand in this session. A failure is for a human to look at, in a separate thread.

To run on an API key instead, add the `ANTHROPIC_API_KEY` secret, restore the `schedule` trigger in `.github/workflows/daily-update.yml`, and delete the scheduled task.
