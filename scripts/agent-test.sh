#!/usr/bin/env bash
# Local/CI test wrapper for the contract repository.
# GitHub Actions has no local CPU restriction; local runs are CPU-bounded.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

LAUNCH=()
GOARGS=()
if [ "${GITHUB_ACTIONS:-}" = "true" ] || [ -n "${CI:-}" ]; then
  :
else
  local_parallel="${AGENT_GO_PARALLEL:-4}"
  GOARGS=(-p "$local_parallel")
  if command -v taskset >/dev/null 2>&1; then
    LAUNCH=(taskset -c "${AGENT_CPUS:-0-3}" env "GOMAXPROCS=${GOMAXPROCS:-4}")
  else
    LAUNCH=(env "GOMAXPROCS=${GOMAXPROCS:-4}")
  fi
fi

run() {
  if [ "${#LAUNCH[@]}" -gt 0 ]; then
    "${LAUNCH[@]}" "$@"
  else
    "$@"
  fi
}

python3 scripts/validate_contract.py
python3 scripts/check_links.py
python3 scripts/check_docs_baseline.py
python3 scripts/test_check_docs_baseline.py
python3 scripts/test_check_downstream_sync.py
find scripts -maxdepth 1 -name '*.py' -print0 | xargs -0 -r python3 -m py_compile
find scripts -maxdepth 1 -name '*.sh' -print0 | xargs -0 -r bash -n

(
  cd models/go
  test -z "$(gofmt -l .)"
  run go vet ./...
  run go test "${GOARGS[@]}" ./...
)

echo "contract agent-test passed"
