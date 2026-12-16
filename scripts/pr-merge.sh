#!/usr/bin/env bash
# Wait for a PR head commit's CI to pass, then merge with head-SHA guard.
# Usage: pr-merge.sh <owner/repo> <pr-number> [timeout-seconds] [--squash|--rebase]
set -euo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 4 ]; then
  echo "usage: $0 <owner/repo> <pr-number> [timeout-seconds] [--squash|--rebase]" >&2
  exit 2
fi

repo="$1"
pr="$2"
timeout="${3:-900}"
mode="${4:---merge}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "$mode" in
  --merge|--squash|--rebase) ;;
  *) echo "unsupported merge mode: $mode" >&2; exit 2 ;;
esac

read -r state sha <<<"$(gh pr view "$pr" --repo "$repo" --json state,headRefOid --jq '"\(.state) \(.headRefOid)"')"
if [ "$state" != "OPEN" ]; then
  echo "PR $repo#$pr is not open (state=$state)" >&2
  exit 1
fi
if [ -z "$sha" ] || [ "$sha" = "null" ]; then
  echo "could not resolve PR head SHA" >&2
  exit 1
fi

"$script_dir/wait-ci.sh" "$repo" "$sha" "$timeout"
gh pr merge "$pr" --repo "$repo" "$mode" --match-head-commit "$sha"
gh pr view "$pr" --repo "$repo" --json state,mergeCommit --jq '"merged=\(.state) commit=\(.mergeCommit.oid // "unknown")"'
