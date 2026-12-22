#!/usr/bin/env bash
# Ship a change the way a team would: issue → branch → pull request → CI → merge.
#   bash scripts/pr.sh "Title" branch-name "Why this change" file1 [file2 ...]
set -euo pipefail
title="$1"; branch="$2"; body="$3"; shift 3
url=$(gh issue create --title "$title" --body "$body")
num="${url##*/}"
echo "→ Issue #$num: $title"
git checkout -b "$branch"
git add "$@"
git commit -m "$title" -m "Closes #$num"
git push -u origin "$branch"
gh pr create --base main --head "$branch" --title "$title" --body "$body

Closes #$num"
echo "  waiting for CI…"
sleep 10
gh pr checks "$branch" --watch --fail-fast
gh pr merge "$branch" --squash --delete-branch
git checkout main
git pull --ff-only
echo "✓ Merged: $title"
