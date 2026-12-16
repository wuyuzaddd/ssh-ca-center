# Ticket Templates

GitHub issues in `wuyuzaddd/ssh-ca-center` are the task graph for the project. Templates are mandatory for new tickets; every ticket must be self-contained (no local prompt files required to understand it).

## Epic template

Use one epic per phase (e.g. S11/S12) with:

```markdown
> Target repositories: ...
> Epic ID: Sxx

## Goal
One paragraph: user-visible outcome and why it is needed.

## Frozen decisions
- Decision 1 (link ADR/contract issue)
- Decision 2

## Shared interfaces / pins
Single source of truth for every cross-ticket interface. Child tickets MUST reference these and MUST NOT redefine them:
- HTTP endpoints / auth / status codes / Problem codes
- RPC method names, params, result fields, error codes
- Event/audit fields and exact golden field lists (paste literals)
- Error precedence and state derivation boundaries
- Cross-repo invariants (e.g. event-level rejection still exports/verifies)
- Contract tag/baseline and downstream CI pins

## Task graph
- Tx/Ex: ... (blocked by: ...)
Include dependencies and the critical path; tickets without blockers form the initial frontier.

## Acceptance criteria (phase exit)
- [ ] ...

## Non-goals / deferred
- ...
```

## Child ticket template

```markdown
> Target repository(ies): `wuyuzaddd/...`
> Ticket ID: Txxx / Sxx-n

**What to build:** one or two sentences.

## Shared interfaces (reference only)
Link to the epic section or issue URL; do not restate differently.

## File scope
- Expected files/packages touched:
- Explicitly out of scope:

## Requirements / constraints
Precise behavior, error mappings, security/concurrency/clock invariants, contract compatibility.

## Test plan
- Unit:
- Integration/Postgres/TLS:
- Negative/error precedence:
- Concurrency/race/timing (state repeat count / `-race` expectation):
- Contract schema/golden:
- Manual gate (if not CI-covered) and exact evidence fields:

## Acceptance criteria
- [ ] Each criterion is independently verifiable and includes test/CI/doc evidence.

## DoD (definition of done)
- [ ] Tests/CI green with commands recorded; new/changed tests cover the requirement.
- [ ] Docs/TODO/contract copies updated where applicable.
- [ ] Issue completion comment includes branch/commit SHA, test commands, CI run URL, and known gaps.
- [ ] Review findings addressed (or follow-up ticket linked).
```

## Fix ticket template

A fix/regression ticket must include:

- Origin: which review finding / failing CI / escaped defect (quote it).
- Root cause and exact behavior change.
- **Regression test required**: a test that fails on the pre-fix code and passes after the fix (for timing/concurrency tests, note repeat/`-race` command).
- Scope/risk of the targeted fix; explicitly state no unrelated behavior changes.
- Re-review requirement: original reviewer(s) verify each finding and check for new issues.

## Rules

- Cross-repo references use full `wuyuzaddd/<repo>#N` or URLs (never bare `#N` in fork text).
- Fix tickets must not bundle unrelated cleanups.
- If implementation discovers a mismatch with a shared interface, stop and update/review the epic/ticket before coding around it.
