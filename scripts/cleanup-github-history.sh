#!/usr/bin/env bash
# Destructive repository cleanup: keep only main and delete all Actions run records.
# Dry-run by default. Execute only with: bash scripts/cleanup-github-history.sh --execute
# Uses GitHub CLI; no LLM/API provider key is required.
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

# Bash 3.2-compatible arrays (the version bundled with older macOS releases).
BRANCHES=()
while IFS= read -r branch; do
  [[ -n "$branch" ]] && BRANCHES+=("$branch")
done < <(gh api --paginate "repos/$REPO/branches?per_page=100" --jq '.[].name' | sort -u)

RUN_IDS=()
while IFS= read -r run_id; do
  [[ -n "$run_id" ]] && RUN_IDS+=("$run_id")
done < <(gh api --paginate "repos/$REPO/actions/runs?per_page=100" --jq '.workflow_runs[].id' | sort -u)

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
  echo "The following branches have branch-only commits: gemini-35, hindi-videos, mac-n8n-setup."
  echo "Review them before executing. Then run:"
  echo "  bash scripts/cleanup-github-history.sh --execute"
  exit 0
fi

echo
echo "WARNING: this permanently deletes the listed remote branches and Actions run history."
echo "A local patch backup of branch-only changes will be saved under your home folder first."
read -r -p "Type DELETE to continue: " CONFIRM
[[ "$CONFIRM" == "DELETE" ]] || { echo "Cancelled."; exit 0; }

BACKUP_DIR="$HOME/ig_test-branch-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
for branch in "${DELETE_BRANCHES[@]}"; do
  compare_json="$(gh api "repos/$REPO/compare/main...$branch")"
  ahead="$(printf '%s' "$compare_json" | gh api --input - --jq '.ahead_by' 2>/dev/null || true)"
  if [[ "${ahead:-0}" != "0" ]]; then
    safe_name="$(printf '%s' "$branch" | tr '/ ' '__')"
    printf '%s' "$compare_json" | gh api --input - --jq '{branch: .head.ref, ahead_by: .ahead_by, commits: [.commits[] | {sha: .sha, message: .commit.message}], files: [.files[] | {filename: .filename, patch: (.patch // "Patch not supplied by GitHub")}]} ' > "$BACKUP_DIR/$safe_name.json"
    echo "Saved branch-only diff: $branch"
  fi
done

for branch in "${DELETE_BRANCHES[@]}"; do
  # Current branch names are simple; encode slash for GitHub's ref path if present.
  encoded_branch="${branch//\//%2F}"
  echo "Deleting branch: $branch"
  gh api --method DELETE "repos/$REPO/git/refs/heads/$encoded_branch" >/dev/null
done

for run_id in "${RUN_IDS[@]}"; do
  echo "Deleting workflow run: $run_id"
  gh api --method DELETE "repos/$REPO/actions/runs/$run_id" >/dev/null
done

echo
echo "Cleanup requests completed."
echo "Branch-only patch backups: $BACKUP_DIR"
echo "Verify branches: gh api 'repos/$REPO/branches?per_page=100' --jq '.[].name'"
echo "Verify run count: gh api 'repos/$REPO/actions/runs?per_page=100' --jq '.total_count'"
