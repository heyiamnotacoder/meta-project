#!/usr/bin/env bash
# The daily update on a Claude subscription (ADR-0020): what the Claude Project's scheduled
# session runs, from the repository root, on a branch made from the latest main.
# Searches, screens and includes with the Claude Code backend, then commits each Living
# Meta-analysis that changed, one commit each, and the spend log (scripts/commit-evidence.sh).
# Exits non-zero if the update did not finish; whatever it finished is committed anyway,
# as in the Actions workflow. Prints "committed=true" when it made any commit.
#
# Usage: scripts/daily-update-claude-code.sh   (needs `uv`, `claude` signed in, and a
# GitHub token in GITHUB_TOKEN or GH_TOKEN for the issues a run opens)
set -euo pipefail

day="$(date -u +%F)"
# owner/name of the repository, for the issues a run opens (ADR-0006).
repository="${GITHUB_REPOSITORY:-$(git remote get-url origin | sed -E 's#\.git$##; s#^.*[/:]([^/]+/[^/]+)$#\1#')}"

# Without a token the run would only print its issues, and an Escalation printed that way
# records issue 0, which must never be committed (pipeline/_cli.py).
export GITHUB_TOKEN="${GITHUB_TOKEN:-${GH_TOKEN:-}}"
if [ -z "$GITHUB_TOKEN" ]; then
  echo "No GITHUB_TOKEN or GH_TOKEN: the run could not open its issues, so it did not start." >&2
  exit 1
fi

uv sync --locked --extra pdf
status=0
LLM_BACKEND=claude-code GITHUB_REPOSITORY="$repository" \
  uv run --no-sync meta-project --evidence evidence --spend-log llm-spend daily-update \
  || status=$?
scripts/commit-evidence.sh "$day"
exit "$status"
