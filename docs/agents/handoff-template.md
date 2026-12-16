# Phase Handoff Template

Write handoff files under `.scratch/<phase>-handoff.md` (local only, never committed). Keep them concise and evidence-based so a fresh session can continue without relying on chat history.

```markdown
# Sxx Handoff — <phase title>

Date:
Status: <IN PROGRESS | COMPLETE | BLOCKED>

## 1. Contract baseline / decisions
- contract tag/OpenAPI version:
- key ADRs/decisions:

## 2. Merged PRs / final SHAs
| Repository | PR | Merge commit | Notes |
|---|---|---|---|

## 3. Final CI evidence
- CA / Linux / bwssh / contract CI run URLs and covered platforms.
- Explicitly state deferred platforms (e.g. macOS skipped/deferred; do not claim green).

## 4. Code review
- Two-axis rounds and fix tickets (Txxx/#N).
- Final re-review status per axis/repo (`NO BLOCKING FINDINGS`).
- Notable hardened areas/decisions.

## 5. Manual acceptance gates (executed / not executed)
- Steps are in repo docs; record current status (`not executed in CI` or execution evidence).
- When executed record: date, operator, commit/tag, environment/config, evidence paths, deviations.

## 6. Known limitations / deferred
- ...

## 7. Metrics (required)
- Review rounds (initial + re-review) per repo:
- Review findings by axis/severity; escaped defects found in CI/PR after implementation:
- CI wait time / reruns; flaky tests fixed:
- Session interruptions/restarts/compactions:
- Main rework causes (spec mismatch, contract drift, CI env, etc.):

## 8. Next move
- Concrete next step, blockers, and where to start.
```

Update the handoff at phase close and whenever a long session pauses. Link PRs/issues with full repository references.
