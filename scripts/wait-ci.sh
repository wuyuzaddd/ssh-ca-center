#!/usr/bin/env bash
# Wait (with a bounded timeout) for GitHub Actions runs on a branch or commit.
# Usage: wait-ci.sh <owner/repo> <branch-or-sha> [timeout-seconds] [interval-seconds]
set -euo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 4 ]; then
  echo "usage: $0 <owner/repo> <branch-or-sha> [timeout-seconds] [interval-seconds]" >&2
  exit 2
fi

repo="$1"
ref="$2"
timeout="${3:-900}"
interval="${4:-10}"
start="$(date +%s)"

while :; do
  if [[ "$ref" =~ ^[0-9a-fA-F]{40}$ ]]; then
    args=(--commit "$ref")
  else
    args=(--branch "$ref")
  fi
  runs="$(gh run list --repo "$repo" "${args[@]}" --limit 20 \
    --json databaseId,status,conclusion,headSha,workflowName,url 2>/dev/null || true)"
  if [ -n "$runs" ]; then
    state="$(printf '%s' "$runs" | python3 -c '
import json, sys
runs = json.load(sys.stdin)
if not runs:
    print("none")
    raise SystemExit
statuses = {r.get("status", "") for r in runs}
conclusions = [r.get("conclusion") or "" for r in runs]
if any(s != "completed" for s in statuses):
    print("pending")
    raise SystemExit
bad = {"failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale"}
if any(c in bad for c in conclusions):
    print("failed")
elif any(c == "success" for c in conclusions):
    print("success")
else:
    print("failed")
')"
    case "$state" in
      success)
        printf '%s' "$runs" | python3 -c '
import json, sys
for r in json.load(sys.stdin):
    print("OK", r.get("workflowName"), r.get("headSha", "")[:7], r.get("conclusion"), r.get("url"))
'
        exit 0
        ;;
      failed)
        printf '%s' "$runs" | python3 -c '
import json, sys
for r in json.load(sys.stdin):
    print("RUN", r.get("workflowName"), r.get("headSha", "")[:7],
          r.get("status"), r.get("conclusion"), r.get("url"), file=sys.stderr)
' >&2
        exit 1
        ;;
    esac
  fi
  elapsed=$(( $(date +%s) - start ))
  if [ "$elapsed" -ge "$timeout" ]; then
    echo "timed out after ${timeout}s waiting for CI on $repo $ref" >&2
    exit 1
  fi
  sleep "$interval"
done
