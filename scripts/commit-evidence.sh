#!/usr/bin/env bash
# Commit each Living Meta-analysis folder under evidence/ that changed, one commit each,
# then the month's LLM spend log (ADR-0006) if it changed.
# A daily update writes only inside its own folder (ADR-0009), so each update, with its
# new Screening Ledger lines, Included Studies, Update Note and frozen version, is exactly
# one commit. Prints "committed=true" when it made any commit.
#
# Usage: scripts/commit-evidence.sh <YYYY-MM-DD>   (run from the repository root)
set -euo pipefail

day="${1:?usage: commit-evidence.sh <YYYY-MM-DD>}"
committed=false
for folder in evidence/*/; do
  id=$(basename "$folder")
  if [ -n "$(git status --porcelain -- "$folder")" ]; then
    git add -- "$folder"
    git commit --quiet -m "Daily update of $id ($day)"
    committed=true
  fi
done
if [ -n "$(git status --porcelain -- llm-spend)" ]; then
  git add -- llm-spend
  git commit --quiet -m "Record LLM spend ($day)"
  committed=true
fi
echo "committed=$committed"
