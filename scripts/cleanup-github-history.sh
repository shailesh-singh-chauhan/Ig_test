#!/usr/bin/env bash
# Destructive repository cleanup: keep only main and delete all Actions run records.
# Dry-run by default. Execute only with: bash scripts/cleanup-github-history.sh --execute
set -euo pipefail

REPO="shailesh-singh-chauhan/Ig_test"
MODE="${1:---dry-run}"

if [[ "$MODE" != "--dry-run" && "$MODE" != "--execute" ]]; then
  echo "Usage: $0 [--dry-run|--execute]" >&2
  exit 2
fi

command -v gh >/dev/null 2>&1 || { echo "GitHub CLI (gh) is required. Install: https://cli.github.com/" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "Sign in first with: gh auth login" >&2; exit 1; }

DEFAULT_BRANCH="$(gh api "repos/$REPO" --jq '.default_branch')"
if [[ "$DEFAULT_BRANCH" != "main" ]]; then
  echo "Safety stop: GitHub default branch is '$DEFAULT_BRANCH', not 'main'." >&2
  exit 1
fi

mapfile -t BRANCHES < <(gh api --paginate "repos/$REPO/branches?per_page=100" --jq '.[].name' | sort -u)
mapfile -t RUN_IDS < <(gh api --paginate "repos/$REPO/actions/runs?per_page=100" --jq '.workflow_runs[].id' | sort -u)

DELETE_BRANCHES=()
for branch in "${BRANCHES[@]}"; do
  [[ "$branch" == "main" ]] || DELETE_BRANCHES+=("$branch")
done

echo "Repository: $REPO"
echo "Default branch: $DEFAULT_BRANCH (will be kept)"
echo "Other branches to delete: ${#DELETE_BRANCHES[@]}"
printf '  %s\n' "${DELETE_BRANCHES[@]}"
echo "Workflow run records to delete: ${#RUN_IDS[@]}"

if [[ "$MODE" == "--dry-run" ]]; then
  echo
  echo "DRY RUN ONLY — nothing was deleted."
  echo "Review the branch-only commits before executing. Then run:"
  echo "  bash scripts/cleanup-github-history.sh --execute"
  exit 0
fi

echo
echo "WARNING: this permanently deletes the listed remote branches and Actions run history."
echo "Three branches are known to have commits not contained in main: gemini-35, hindi-videos, mac-n8n-setup."
read -r -p "Type DELETE to continue: " CONFIRM
[[ "$CONFIRM" == "DELETE" ]] || { echo "Cancelled."; exit 0; }

for branch in "${DELETE_BRANCHES[@]}"; do
  encoded_branch="$(jq -rn --arg value "$branch" '$value | @uri')"
  echo "Deleting branch: $branch"
  gh api --method DELETE "repos/$REPO/git/refs/heads/$encoded_branch" >/dev/null
done

for run_id in "${RUN_IDS[@]}"; do
  echo "Deleting workflow run: $run_id"
  gh api --method DELETE "repos/$REPO/actions/runs/$run_id" >/dev/null
done

echo
echo "Cleanup requests completed."
echo "Verify: gh api 'repos/$REPO/branches?per_page=100' --jq '.[].name'"
echo "Verify: gh api 'repos/$REPO/actions/runs?per_page=100' --jq '.total_count'"
