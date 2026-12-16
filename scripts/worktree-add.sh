#!/usr/bin/env bash
# Create a worktree for a ticket branch in a repository.
# Usage: worktree-add.sh <repo-path> <worktree-path> <branch> <base-ref>
set -euo pipefail

if [ "$#" -ne 4 ]; then
  echo "usage: $0 <repo-path> <worktree-path> <branch> <base-ref>" >&2
  exit 2
fi

repo="$1"
worktree="$2"
branch="$3"
base="$4"

repo="$(git -C "$repo" rev-parse --show-toplevel)"
if git -C "$repo" show-ref --verify --quiet "refs/heads/$branch"; then
  echo "branch already exists: $branch" >&2
  exit 1
fi
if [ -e "$worktree" ]; then
  echo "worktree path already exists: $worktree" >&2
  exit 1
fi

git -C "$repo" rev-parse --verify --quiet "$base^{commit}" >/dev/null || {
  echo "base ref not found: $base" >&2
  exit 1
}

git -C "$repo" worktree add -b "$branch" "$worktree" "$base"
echo "created $worktree on $branch from $base"
