## Agent skills

### Issue tracker

GitHub Issues in `wuyuzaddd/ssh-ca-center`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default canonical labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root and `docs/adr/` for decisions. See `docs/agents/domain.md`.

### Git rules

- **Identity**: use the repo-local Git identity configured in `.git/config`. Never commit as `SSH CA Contract Bot` or `OpenCode`. Do not write the identity/email into tracked docs.
- **One issue, one branch**: branch from the current checkpoint (`main` for CA work after PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/3 merged, and `main` for contract work). Use `fix/tNN-slug`. Do not commit fix work directly to `main`.
- **Commit message**: start with the ticket id, e.g. `T03: gate approval capability through policy`. The body must include the issue reference and the test commands run.
- **Before commit**: worktree clean at start; run `go test ./...` and `go vet ./...` (contract changes also run `python3 scripts/validate_contract.py`). Commit only green code.
- **Do not push `main` directly**: push the feature branch and open a PR. Do not force-push `main` or published tags; history rewrites require explicit user approval.
- **Issue workflow**: comment “开始” with branch name; comment test evidence and handoff on completion. Close the issue only after the PR is merged and Acceptance criteria are verified.
- **Contract changes**: only T01, or an explicitly authorized contract follow-up ticket recorded here, may change OpenAPI/JSON Schema/Go types. `T48` is authorized for the v1.2.1 `AuthMethod=LOCAL_GRANT` change. `T49` is authorized for the **description-only, non-normative** `Approver_Device_UUID` wording correction (no requiredness/type change, no new tag). `T59` is authorized for the normative v1.3.0 audit-batch canonicalization/signature-coverage clarification. `T67` is authorized for the **description-only, non-normative** §14 replay-semantics clarification (no tag). `wuyuzaddd/ssh-ca-center#107` is authorized for the **description-only, non-normative** bearer token charset note (no tag). `wuyuzaddd/ssh-ca-center#113` is authorized for the additive contract v1.4.0 change: optional `AuditEvent` LocalGrant/auto-sign audit fields and conditional rules, the separate `DeviceLifecycleEvent` stream with `GET /v1/devices/{device_uuid}/events`, `DeviceStatus` with `GET /v1/devices/{device_uuid}`, and LocalGrant limit/clear-trigger documentation. `wuyuzaddd/ssh-ca-center#145` is authorized for the additive contract v1.5.0 change: new `BreakGlassEntitlement` schema and `POST/GET /v1/break-glass/entitlements` plus revoke API with new `BreakGlass` tag and `BREAK_GLASS_*` Problem codes, optional `AuditEvent` `BREAK_GLASS_ACTIVATION` event/fields/conditional rules with `Request_Origin=BREAK_GLASS`, `IssuedCertificate.break_glass_entitlement_id` conditional field, and BreakGlass entitlement/activation documentation (including deferred Emergency CA v1.1 optional scope). Bump the contract version/tag for semantic changes and update samples, docs and downstream sync notes in the same change.
- **Never commit**: secrets, private keys, `.scratch/`, generated binaries, local DB dumps, `__pycache__`, or `.env` files.
- **Scope**: one ticket per session; unrelated discoveries go to `TODO.md` or a new issue, not into the current commit.
- **Prompt docs stay local**: do not commit execution prompt documents (`docs/*-prompts.md`, `docs/*-common.md`, `docs/prompts/`). GitHub issues must be self-contained; local prompts are working aids only.
- **Prompt document convention**: every phase gets a local common-context document plus one or more copy-paste step prompts. The common document holds project state, order, global rules, git rules, functional role and handoff; each step prompt starts with an explicit "read the common document" instruction. Prompts must be written for a human to copy into the target session, not as repository docs.
- **Role, not persona**: assign a functional role (e.g. Go backend/security engineer) and explicit boundaries; do not use fictional personas or role-play that could distract from the spec.
- **Remote**: `origin` is `wuyuzaddd/ssh-ca-center` for this repo; CA/client code lives in their own repos and must not be mixed into the contract repo.
- **Upstream is read-only**: never push, open issues/PRs, comment, or create cross-references in parent/upstream repositories (`cloudtools/ssh-cert-authority`, `luoxiaoxin123/bwssh`, or any other upstream). Work only in `wuyuzaddd/*` forks. Set any `upstream` remote's push URL to `no_push`.
- **Branch roles for `ssh-cert-authority`**: `main` is the project main branch. `master` mirrors the upstream project only; never merge project work into `master`. Keep `upstream` fetch-only (`no_push`).
- **Branch roles for `bwssh`**: `master` is the project main branch. `main` mirrors the upstream project only; never merge project work into `main`. Keep `upstream` fetch-only (`no_push`).
- **Qualify cross-repo references**: in a fork, a bare `#N` can resolve to the upstream repository. Use full references such as `wuyuzaddd/ssh-ca-center#N` or a full GitHub URL in commit messages, PR bodies and issues. Never leave bare `#N` in fork commits or PR text.
