# Code Review Checklist

Use two independent axes (Standards + Spec) on the integration diff. Fix tickets are opened for actionable findings, reviewed, fixed, and re-reviewed until there are no HARD/MED or suggested LOW findings.

## Standards axis

- Follows documented repo conventions, naming, formatting (`gofmt`, C# conventions), error handling, and existing patterns.
- Transaction/locking/race correctness; no lost updates or TOCTOU; cancellation/timeouts are explicit.
- Error mapping is stable and does not leak secrets/internal details.
- Tests are deterministic, isolate clocks/timers/network, clean up temp state, and cover failure paths.
- Docs/TODO/version references stay consistent; contract copies stay byte-identical; docs-only releases keep wire files byte-identical and pass `scripts/check_docs_baseline.py`.
- Performance-sensitive changes (issuance/signing, persistence/transactions, audit chain/export, bundle/KRL/ETag, auth/token paths, load harness) must rerun or cite the appropriate `docs/performance-baseline.md` profile/stage, record evidence and storage/environment deviations per the stage-report rules, and must not lower thresholds unilaterally; any threshold/stage adjustment requires a user-approved docs-only contract revision.

## Spec axis

- Every ticket AC and review resolution is implemented, including boundaries and negative cases.
- No scope creep, no unrequested contract/API changes, no new endpoints/event types/receipt codes.
- Backward compatibility and legacy data/hash behavior are preserved or explicitly documented.
- Shared interfaces from the epic (RPC names/params, golden lists, error precedence) match exactly.
- Security/audit/performance invariants in `docs/security-baseline.md`, `docs/audit-chain-and-export.md`, `docs/performance-baseline.md` and `docs/release-and-deployment.md` are preserved and evidenced (mTLS/enroll exception, token claims/replay, no CSRF for non-browser clients, fail-closed, hash-chain/export membership and verifier expectations).

## Security-critical checklist (CA signing, certificate/cache parsing, approval state machines, KRL, key/crypto storage)

- **Input validation**: strict schema/format/length/Unicode/NUL-CR-LF checks; canonical UUID/ID comparisons; reject unknown fields; validate timestamps/instants and normalize canonical forms.
- **Fail-closed**: unavailable policy/KMS/audit/storage, corrupt files, bad permissions/symlinks/wrong owner, revoked/expired/stopped state must deny, never degrade to plaintext or skip authorization.
- **Auth boundary**: mTLS + bearer token roles, subject/device/target binding, self-only vs admin access, no existence leaks (404), no secrets in logs/RPC/CLI/UI.
- **State transitions and concurrency**: lock ordering is deadlock-free; issuance vs revocation/device revoke/KRL queueing is atomic or safely ordered; clear/wipe cannot be resurrected by in-flight operations; cache RMW is serialized/monotonic.
- **Clock and windows**: server clock authoritative; boundary cases (`now == not_before/not_after`, remaining == minimum TTL, clock skew/crossing second) fail closed; local last-known state honored under skew.
- **Crypto/storage**: dedicated keys isolated from other identities/ephemeral keys; nonces unique; private material encrypted at rest or protected by OS keystore; zeroize temporary copies; atomic replace and durable clear/quarantine; no private material in heap/serialization outputs.
- **Audit/export integrity**: event timing/field conditions validated; event-level rejections reflected in receipt and cannot be abused to omit accepted signed events during export; offline verifier recomputes legality rather than trusting unauthenticated header metadata.
- **Testing**: regression test required for every fix; timing/concurrency tests run repeatedly (`-count=N`) and/or with `-race`; parser/decoder inputs include malformed/boundary/Unicode cases (add fuzz/property tests where practical).

## Review output format

- Per finding: severity (`HARD`/`MED`/`LOW`), file:line, quoted spec/standard/checklist rule, concrete failure scenario, suggested fix direction.
- Re-review: verify each prior finding explicitly; report only remaining/new findings and finish with `NO BLOCKING FINDINGS` when clean.
- No code changes by reviewers; fixes happen in fresh implementation worktrees/tickets.
