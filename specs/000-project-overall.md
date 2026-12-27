# Project Overall Spec — 企业级 SSH 短时效证书与审计系统

## Problem Statement

企业的 SSH 访问仍然依赖长期私钥、共享密钥或分散的 authorized_keys。工程师需要记住多套密钥，跳板机与目标机之间缺少可追溯的审批链；安全团队无法快速回答“谁在什么时候、从哪台设备、为了什么目标、经过哪个 TransportHop、访问了什么”。CA 私钥如果落在普通服务器上，一次服务被攻破就可能导致整个信任链失守。

项目要在不牺牲日常开发体验的前提下，把 SSH 访问变成：**短时效证书、人工审批、设备身份、可审计、CA 私钥不出 KMS**。

## Solution

建设一套零信任 SSH 访问体系：

- 独立 KMS/HSM 持有 CA 私钥，CA 编排服务只调用受限签名接口。
- Windows/Linux GUI 生成临时密钥、申请短时效证书、通过 Toast/审批窗口完成人工审批。
- Linux headless 客户端负责直接申请与 CA 公钥/KRL 信任链收敛，不承担审批 UI。
- 目标机只信任 CA 公钥；设备 UUID 只用于设备身份、审批路由与审计，不进入证书主体。
- 审计分为 CA 授权/签发事实源、目标机 sshd 实际连接日志、GUI 本地审计批量上传三层。
- CA 公钥按 ACTIVE/DEPRECATED/REVOKED 四阶段轮换，KRL 兜底紧急吊销。

## User Stories

1. As a security administrator, I want the CA private key to remain inside KMS/HSM, so that compromising the CA service cannot exfiltrate the trust root.
2. As a security administrator, I want every certificate to be short-lived, so that a leaked certificate has a bounded blast radius.
3. As a security administrator, I want device UUIDs to stay out of certificate principals, so that device identity and SSH account identity remain separate concepts.
4. As a platform operator, I want to deploy the CA service with Postgres and a production Signer backend, so that request state and audit survive restarts.
5. As a platform operator, I want to enroll devices with a one-time token and CSR, so that only provisioned devices receive mTLS credentials.
6. As a platform operator, I want to revoke a device and have its approval capability, tokens, outstanding certificates and BreakGlass cache invalidated together, so that a stolen device cannot keep access.
7. As a platform operator, I want to rotate CA keys in four phases, so that old certificates expire naturally before the old trust anchor is removed.
8. As a platform operator, I want a KRL endpoint and refresh loop, so that emergency revocation does not wait for short TTLs.
9. As a Linux user, I want a headless CLI that requests a certificate and installs it for a direct SSH connection, so that I can work without a GUI on servers.
10. As a Linux user, I want the headless CLI to request approval through a designated GUI device, so that headless access still follows the human approval model.
11. As a Windows user, I want a GUI client that generates a temporary key and requests a certificate, so that my daily keys are not long-lived.
12. As a Windows user, I want the GUI to take over the OpenSSH agent pipe, so that my existing `ssh` and Git workflows keep working.
13. As a Windows user, I want to connect through a TransportHop using standard OpenSSH ProxyJump, so that no custom relay or agent forwarding is required.
14. As an approver, I want a Toast/approval window showing Subject, Initiator, Target, TransportHop, App_Context and risk, so that I can make an informed decision.
15. As an approver, I want Windows Hello or system biometrics to gate the approval, so that a malicious process cannot silently approve.
16. As an approver, I want the approval decision to be signed by the GUI device, so that the CA can verify the decision came from an enrolled device.
17. As an approver, I want the default to be “approve myself” when I initiated from my own GUI, so that routine access is fast.
18. As an approver, I want to designate another GUI device for a headless request, so that server-side access can be approved by my laptop.
19. As an approver, I want a 15-second fallback to my other GUI devices when the designated device is offline, so that a lost device does not block work.
20. As an approver, I want a LocalGrant with a configurable duration, so that repeated requests from the same process and target do not prompt every time.
21. As an approver, I want LocalGrant to clear on lock, idle lock, exit or manual revocation, so that “remember” is not permanent.
22. As an approver, I want auto-sign mode to require explicit confirmation and re-authentication, so that convenience does not become silent standing access.
23. As a security administrator, I want single-device deployments to be explicitly marked, so that the two-person rule is not silently bypassed.
24. As a security administrator, I want two-person approval to require two distinct Subjects and at least one non-initiator, so that “two devices” cannot substitute for “two people”.
25. As an auditor, I want every request, approval, issuance and revocation recorded with Subject, Initiator, Target, Approver Device, policy and certificate serial, so that access is traceable.
26. As an auditor, I want CA audit events in WORM storage and device-side audit batches uploaded with signatures, so that logs are tamper-evident.
27. As an auditor, I want target sshd logs correlated by certificate serial, so that I can distinguish “issued” from “actually connected”.
28. As an auditor, I want a BreakGlass cache certificate to be a pre-issued main-CA certificate, not a device self-signed certificate, so that target trust does not change.
29. As an auditor, I want every BreakGlass activation to require local re-authentication and a reason, so that offline access is exceptional and attributable.
30. As a policy owner, I want a built-in YAML policy, optional OPA and IdP/CMDB attributes, so that I can start simple and tighten later.
31. As a policy owner, I want policy failures to fail closed, so that an unavailable IdP or OPA cannot silently allow access.
32. As a developer, I want generated client types from the OpenAPI contract, so that CA, Windows, Linux and Android do not drift.
33. As a developer, I want a single contract version and validation gate, so that schema changes are visible before implementation.
34. As an Android user, I want a full SSH client with CA enrollment, approval and audit, so that mobile access follows the same policy.
35. As an operator, I want staged load targets S0–S4 with S2 (50k devices at 1k requests/s peak) as the current acceptance target and 200k as a non-blocking stretch, so that the open-source deployment can scale incrementally without an unrealistic blocking target.

## Implementation Decisions

- **Contract-first**: OpenAPI + JSON Schema are the wire contract; Go/C#/Kotlin types are generated or synchronized. 版本基线以 [`docs/CONTRACT-VERSION.md` §1](../docs/CONTRACT-VERSION.md#1-当前冻结版本) 的规范表为准。
- **New CA service**: the `/v1` service is added to the existing CA repository; the legacy `/cert/requests` API is not restored. Signer and certificate-encoding code are reused.
- **Trust root**: KMS/HSM holds the CA key. Development may use file/ssh-agent; production must use OpenBao Transit, GCP KMS or an HSM-backed Signer.
- **State**: Postgres stores requests, approvals, devices, subjects, idempotency keys, audit outbox, CA keys, bundles, KRL versions and BreakGlass entitlements.
- **Identity**: `Subject` (human/workload) is distinct from `Initiator` (device); `Approver` is a human using an approval-capable GUI device.
- **Connection model**: GUI holds the temporary key; `TransportHop` is TCP/ProxyJump-only and does not hold the target certificate.
- **Approval**: only GUI clients can approve. Default is self-approval; headless requests route to `Approver_Device_UUID`; fallback is policy-controlled; two-person requires distinct Subjects.
- **LocalGrant**: local, per device+process+target+principal+public-key fingerprint; 1–1440 minutes; cleared on lock/exit/restart.
- **Offline**: no offline issuance of normal certificates. BreakGlass cache certificates are pre-issued by the main CA, bound to a dedicated OS-keystore key, default 24h / max 7d.
- **CA public key lifecycle**: ACTIVE signs and verifies; DEPRECATED verifies only until grace end; REVOKED is removed immediately and reflected in KRL.
- **Audit**: CA audit is the authorization/issuance source; target sshd logs actual connections; GUI uploads process/approval audit batches to WORM.
- **Clients**: v1 Windows GUI (C#/.NET fork of bwssh), Linux GUI + Go daemon, Linux headless CLI; Android full SSH client after v1.
- **Policy**: built-in YAML default; OPA optional and fail-closed; IdP/CMDB supply attributes only.
- **Testing seams**: HTTP API, Postgres integration, Policy Provider, Signer/Issuer, TLS enrollment, contract validation. Prefer these over new low-level seams.

## Testing Decisions

- **External behavior over implementation**: tests assert HTTP status/code, state transitions, certificate contents, KRL/bundle invariants and audit fields; not private function calls.
- **Contract**: every response/request example validates against OpenAPI + JSON Schema; a contract test must load the contract, not a copy.
- **API seam**: `httptest` with in-memory repository and fake signer covers create/poll/approval/routing/fallback/410/403/409.
- **Postgres seam**: real Postgres covers migrations, transaction boundaries, idempotency, revision conflict, pending inbox, revocation queue and expiry.
- **Signer seam**: fake + real local key; generated certificates are checked with `ssh-keygen -L`; KMS adapters have opt-in integration tests.
- **Policy seam**: YAML vectors, OPA timeout/fail-closed, AttributeProvider group matching, single-device validation.
- **TLS seam**: real client certificate handshake for enrollment and device revocation.
- **Client E2E**: Windows/Linux GUI + headless against a compose CA, target sshd and mock IdP/KMS; direct, TransportHop and degraded App_Context paths.
- **Load**: staged acceptance ladder per [docs/performance-baseline.md](../docs/performance-baseline.md): S0 5k devices (250 req/s, 1,250 audit events/s) → S1 20k (500/2,500) → S2 50k current target (1,000 req/s peak, 5,000 audit events/s, 3 rounds) → S3 100k only after S2 passes smoothly and user confirms → S4 200k legacy full non-blocking stretch; ETag/304 bundle traffic throughout. Reference environment is a single VMware Workstation Linux x86_64 VM (16 vCPU, 16 GiB RAM, no swap, local ext4 single-file VMDK; configurable local path, legacy `/data` local ZFS compatibility) with budgets (Postgres 4 CPU/3.5 GiB RSS, staged storage Postgres data+WAL ≤6 GiB/temp ≤1 GiB/total peak ≤7 GiB) per `docs/performance-baseline.md` §1.2.

## Out of Scope

- Android client in v1 (S14 after v1).
- Server-push/WebSocket approval in v1 (polling only).
- Full WebAuthn approval in v1 (device-signed approval + local biometrics; WebAuthn later).
- Emergency CA in v1 (product v1.1 milestone optional, not a contract version).
- Multi-tenant deployment in v1.
- Session recording / command-level audit inside the target.
- Host certificate issuance; host key trust remains separate.
- SIEM/WORM vendor connectors beyond the generic export boundary.
- Migration from legacy `/cert/requests` users (project has no legacy users).

## Further Notes

- The project is contract-first but not yet fully spec-first; the S2–S5 fixes exist because behavioral invariants were missing from early session prompts.
- `docs/architecture.md`, `docs/data-dictionary.md`, `GLOSSARY.md`, `TODO.md` and `specs/` are the maintained sources. The initial architecture text is background, not current truth.
- No issue tracker is configured; these specs are local files. Publish to a tracker only after `/setup-matt-pocock-skills`.
