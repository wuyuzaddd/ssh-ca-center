# 安全核对项证据（S13 / T152）

> 基线：[`security-baseline.md`](security-baseline.md)（contract-v1.5.3 docs-only；wire 仍为 contract-v1.5.0）。
> 本文件记录 T152（https://github.com/wuyuzaddd/ssh-ca-center/issues/171）对 `SEC-01`–`SEC-12` 的验证证据与已知边界；不改变 normative 基线与任何 wire 字段/端点。
> 证据采集分支：`wuyuzaddd/ssh-cert-authority` / `wuyuzaddd/ssh-ca-center` 的 `fix/t152-s13-security-evidence`；T152 修复分支已合并，历史 CI 运行与本文件的当前收尾状态见下文。日期：2026-12-16（S13 T156 收尾状态更新：2026-12-27）。

## 1. 结论与风险判定

- **自动化核对结果：SEC-01–SEC-12 全部通过，无未关闭高危项。** 新增的单元/HTTP/TLS/策略/signer/compose 测试没有直接调用 `t.Skip`，不依赖未运行的 live KMS/HSM/IdP；Postgres 集成测试只在本地未设置 `SSHCA_TEST_DATABASE_URL` 时通过既有共享 helper 间接跳过，CI `policy-ci.yml` 强制“0 skip”，T152 本地执行时设置了该变量。
- **T152 修复并回归验证的安全缺口（明确为安全修复，非静默范围扩张；无 wire 契约变更）：**
  1. `deviceToken` JWT 的 `role` 按 T146 基线/OpenAPI 修正为 `cli`；approverToken 签发并校验 `auth_time`（含未来时间超过 30s skew 拒绝）；adminToken 校验非空 `sub`；补齐 admin/approver/device 全角色过期、篡改、issuer/audience/role、跨角色互换负例矩阵。
  2. approverToken 增加注册设备 mTLS 指纹绑定校验，并与设备认证共享 `ValidateDeviceMTLSFingerprint`；存储指纹为空或损坏时失败关闭（不再因空存储指纹放行），修复前可跨 GUI 设备错配。
  3. signer/KMS 与 policy provider 错误响应不再回显原始错误文本；OPA/policy 失败写入 `Decision.Reasons`（进而进入请求 `Policy_Reasons` 与 AuditEvent）的原因改为稳定机器码，避免 URL/凭据/响应片段进入持久化审计。`writePolicyProblem` 只返回固定文案。
  4. Postgres 连接/查询失败统一映射为 `503 SERVICE_UNAVAILABLE`（不泄漏驱动细节），并新增真实 HTTP 路由级 domain/trust/audit/break-glass 503 映射测试；存储层不再把 `context.Canceled`/`context.DeadlineExceeded` 伪装为存储不可用，路由显式映射为 408/504 稳定问题响应（存储中断仍 503 fail-closed）。清理了不再使用的 `truncate` helper。
  5. compose smoke 增加真实栈负例、`/metrics` 暴露面、signer 故障 `/readyz` fail-closed 与日志秘密/私钥扫描。
- **设计边界（非缺陷）：** 非浏览器客户端不使用 cookie/CSRF token（[`security-baseline.md` §2](security-baseline.md#2-非浏览器客户端与-csrf)）；`/healthz`、`/readyz` 仅供内部运维探针，不在客户端 OpenAPI 中，compose 仅以 `127.0.0.1` 发布 CA 端口；当前**未实现 `/metrics`**（匿名请求返回 404）。生产部署仍须按 [`release-and-deployment.md`](release-and-deployment.md) 将运维面限制在内部网络/监听地址。
- **S13 T156 收尾状态（2026-12-27）：** 安全 checklist 无未关闭高危/中危项；wire 文件（`api/openapi.yaml`、`schemas/`、`models/go/contracts.go`）与 `contract-v1.5.0` 字节一致且未变（docs-only `contract-v1.5.3`；产品 `v1.0.0`）；真实目标机 sshd 与真实 CA+客户端 BreakGlass 离线激活人工门禁未执行；macOS 继续 deferred/manual，Android S14 尚未开始；最终 T156 closeout 验证/CI/PR merge 记录在 S13 本地 handoff 与 https://github.com/wuyuzaddd/ssh-ca-center/issues/175。

## 2. 可复现验证命令与执行记录

在 `wuyuzaddd/ssh-cert-authority`（CA 仓库）根目录：

```bash
# 全部单元/HTTP/TLS/策略/signer/CLI/compose 资产测试（本地 CPU-bounded wrapper）
SSHCA_TEST_DATABASE_URL='postgres://test:test@127.0.0.1:55432/sshca?sslmode=disable' \
  scripts/agent-test.sh

# 聚焦 T152 安全套件（不依赖 Postgres；含 storage error 分类单测）
go test ./internal/devicetoken ./internal/api ./internal/policy ./internal/signer \
  ./cmd/ca-service ./deploy/compose -run 'T152|StorageErrorClassification' -count=1 -v
go test ./internal/store/postgres -run 'TestStorageErrorClassification' -count=1 -v

# T152 + 既有安全/认证/审批/时间边界回归
go test ./internal/api ./internal/domain ./internal/audit ./internal/worm \
  ./internal/approvalassert ./internal/localgrant ./internal/admin ./cmd/ca-admin \
  ./cmd/ca-audit-verify -count=1

# 真实 Postgres：readyz/存储异常 fail-closed、取消/超时区分、enrollment token 过期/绑定/重放、
# 审计存储失败回滚、审计链/导出/verifier（CI policy-ci.yml 要求 0 skip）
SSHCA_TEST_DATABASE_URL='postgres://test:test@127.0.0.1:55432/sshca?sslmode=disable' \
  go test ./internal/store/postgres -run 'Integration' -count=1 -v

# 真实 compose 栈：零起点部署 + 安全负例 + 故障 fail-closed + 日志扫描
SSHCA_CONTRACT_DIR=/workspace/sshCA-center scripts/compose-smoke.sh
```

T152 本地执行结果（2026-12-16，基于 `integration/s13`：CA `db606b1`、contract `a3a249c`）：上述 CA `scripts/agent-test.sh`（精确使用上面的 `SSHCA_TEST_DATABASE_URL`）通过，含真实 Postgres `Integration` 0 skip；contract `scripts/agent-test.sh` 通过；Linux 客户端选定包命令通过。原始 T152 commit 的 compose smoke 曾真实栈通过（新增负例、停 `mock-openbao` `/readyz` 503/恢复、日志秘密与私钥扫描、临时目录清理）；本轮 review 修复后复跑 compose smoke 时，Docker 构建在解析 `docker/dockerfile:1` 前端阶段被外部镜像源 `docker.1ms.run` 返回 `429 Too Many Requests` 阻断（非仓库代码失败，保留为历史记录）。T152 修复分支后续合并后 CI 已验证通过（历史运行：CA compose smoke https://github.com/wuyuzaddd/ssh-cert-authority/actions/runs/49815531607、CA policy https://github.com/wuyuzaddd/ssh-cert-authority/actions/runs/49815531614、contract https://github.com/wuyuzaddd/ssh-ca-center/actions/runs/49814878434）；T156 最终收尾验证/CI/PR merge 记录跟踪在 S13 本地 handoff 与 https://github.com/wuyuzaddd/ssh-ca-center/issues/175。

CI 门禁与工作流链接（T152 修复分支历史运行已通过；最终 T156 收尾验证/CI/merge 记录在 S13 handoff 与 issue https://github.com/wuyuzaddd/ssh-ca-center/issues/175；本文件不预先声称未记录的后续运行）：

- CA `.github/workflows/policy-ci.yml`（https://github.com/wuyuzaddd/ssh-cert-authority/actions/workflows/policy-ci.yml）：gofmt/vet、policy vectors、Postgres 集成（显式 grep 拒绝 `--- SKIP` 且要求 `--- PASS`）、全量 `go test ./...`。
- CA `.github/workflows/compose-smoke.yml`（https://github.com/wuyuzaddd/ssh-cert-authority/actions/workflows/compose-smoke.yml）：连续两次 `scripts/compose-smoke.sh`（含 T152 负例/暴露面/故障/日志扫描）。
- contract `.github/workflows/contract-ci.yml`（https://github.com/wuyuzaddd/ssh-ca-center/actions/workflows/contract-ci.yml）：`scripts/validate_contract.py`、链接检查、文档基线与 Go contract models 测试；本文件仅文档，不改变 wire 文件。

## 3. 核对项证据矩阵

状态：`PASS`；证据类型：`T`=自动化测试，`C`=compose 真实栈/部署检查，`M`=人工/仓库扫描，`D`=文档决策。

| ID | 核对项 | 状态 | 主要证据（仓库/测试/脚本） |
|---|---|---|---|
| SEC-01 | mTLS 边界 | PASS | `TestT152TLSBoundaryAndTokenNegatives`、`TestEnrollmentAndRevocationOverRealTLS`、`TestRevocationBlocksApprovalAndDeviceAPIs`、compose `compose-smoke.sh` 缺 mTLS/错 token 401 |
| SEC-02 | Enrollment token | PASS | `TestT152EnrollmentTokenNegatives`、`TestIntegrationT152EnrollmentTokenExpiryAndBinding`、`TestEnrollmentTokenReplayReturns401`、`TestT152OperationalSurfaceIsNotInClientContractAndMetrics404` |
| SEC-03 | Token 过期与角色混淆 | PASS | `TestT152IssuedTokenClaimsMatchSecurityBaseline`、`TestT152TokenNegativeMatrix`、`TestT152TLSBoundaryAndTokenNegatives`、`TestTokenRolesAreNotInterchangeable` |
| SEC-04 | 身份与 mTLS 绑定 | PASS | `TestT152TLSBoundaryAndTokenNegatives`（跨设备证书/指纹、approver stored-binding、空/损坏存储指纹、撤销后握手与 token 均失败）、`TestAuthenticateDeviceBindsTokenToFingerprint`、`TestT152AuthenticateDeviceRejectsEmptyOrCorruptStoredFingerprint`、`TestEnrollmentAndRevocationOverRealTLS` |
| SEC-05 | Subject/Approver 绑定 | PASS | `TestT152TLSBoundaryAndTokenNegatives`、`TestCreateRejectsForgedSubjectUUID`/`TestCreateRejectsForgedSubjectAccount`/`TestCreateRejectsForgedInitiator`、`TestHeadlessApproverForbidden`、`TestTwoPersonApprovalRequiresDistinctSubjects`、`TestDecisionUsesAuthenticatedIdentityAndAuditsTrustChain` |
| SEC-06 | 非浏览器无 CSRF | PASS | `security-baseline.md` §2；`TestT152TLSBoundaryAndTokenNegatives` 验证 cookie-only 拒绝、正确响应不发 `Set-Cookie`、bearer-only/mTLS-only 管理请求拒绝 |
| SEC-07 | 私钥不落盘/不泄漏 | PASS | `TestOpenRejectsDevelopmentBackendsOutsideDevMode`、`TestAddKeyRejectsPrivateKey`、`TestCLIRejectsPrivateKeyAndLastActiveRotation`、`TestEnsureRuntimeRejectsUnsafeExistingSecretFiles`、`TestComposeAssetsAndMockSourcesContainNoCommittedSecrets`、`TestT152EnrollmentRevocationLogsRedacted`、compose 日志/临时文件检查 |
| SEC-08 | 日志脱敏 | PASS | `TestT152AuditAndLogsRedactionScan`、`TestT152EnrollmentRevocationLogsRedacted`、`TestT152PolicyProviderErrorFailsClosedAndRedacts`、`TestT152RealOPAProviderErrorRedactsHTTPAndAuditPolicyReasons`、`TestT152SignerFailuresFailClosedAndRedact`、`TestLogRequestsRecordsStatusWithoutSecrets`、compose 日志扫描 |
| SEC-09 | Fail-closed | PASS | `TestT152StorageUnavailableRoutesFailClosedWithStable503`、`TestIntegrationT152ReadyzAndPostgresFailureFailClosed`、`TestT152ReadyzRouteFailsClosedAndRedactsProbeErrors`、`TestIntegrationT152AuditStorageFailureRollsBack`、`TestT152AuditStorageFailureRollsBack`、`TestT152StorageUnavailableMapsToStable503`、`TestT152CancellationAndTimeoutRoutesAreDistinctFromStorageOutage`、`TestIntegrationT152StorageCancellationDistinctFromOutage`、`TestStorageErrorClassification`、`TestT152SignerFailuresFailClosedAndRedact`、`TestT152PolicyProviderErrorFailsClosedAndRedacts`、`TestT152RealOPAProviderErrorRedactsHTTPAndAuditPolicyReasons`、`TestT152OPAProviderFailureReasonsAreStableAndRedacted`、`TestT152BuildPolicyProviderAttributeFailureFailsClosed`、`TestOPAProviderFailClosed`/`TestOPAProviderTimeout`、`TestEvaluateAttributeFailureIsFailClosed`、compose 停 `mock-openbao` `/readyz` 503 |
| SEC-10 | 运维面隔离 | PASS | `TestT152OperationalSurfaceIsNotInClientContractAndMetrics404`、`TestT152ComposePublishedPortsAreInternalOnly`、`TestReadyzRequiresDatabaseAndSigner`、`TestHealthzStaysLiveWhenDependenciesFail`、compose `/metrics` 404 与 loopback 绑定 |
| SEC-11 | 时间/窗口/状态边界 | PASS | `TestT134BreakGlassTTLAndWindowClipping`、`TestT134BreakGlassSignerClockCrossingWindowBoundaryFailsClosed`、`TestT134BreakGlassCreateReplayPrecedesEntitlementRevocationAndExpiry`、`TestT134MarkIssuedRevalidatesBreakGlassAuthorizationAndTiming`、`TestT135AuditActivationTimeViolationsAreRejectedPerEvent`、`TestT135IngestBatchActivationTimingRejectionsAndReplay`、`TestStaleApprovalCapabilityReturns403`、`TestDecisionRejectsExpiredAuthenticatedAt`/`TestDecisionRejectsFutureAuthenticatedAt`、`TestLocalGrantMismatchIsRejectedAndAudited` |
| SEC-12 | 审计完整性/导出 | PASS | `go test ./internal/audit ./internal/worm ./cmd/ca-audit-verify ./internal/api ./internal/store/postgres -run 'Audit|Chain|Export|Verify|Batch|T1'`；覆盖 T57–T68/T121/T135/T139 的链、投影版本、WORM 导出/重试/成员完整性、离线 verifier 与部分拒绝批 |

以下逐项补充证据口径与复现命令。

### SEC-01 mTLS 边界

- 自动化（TLS 外部 seam，`internal/api/t152_security_tls_test.go`）：
  - 已注册接口缺客户端证书：`/v1/devices/{uuid}`、`/v1/ca/public-keys`、`/v1/certificates` 返回 `401 UNAUTHENTICATED`。
  - 非设备 CA 签发的证书（即使 CN 是合法已知设备 UUID）在 TLS 握手阶段失败（`x509: certificate signed by unknown authority`）。
  - 用设备 B 的证书携带设备 A 的 token 访问 A：`401/403`，且响应不回显 token。
  - 设备撤销后：新建 TLS 握手被 `VerifyConnection` 拒绝；即使关闭握手层撤销检查，API 认证仍返回 `403 FORBIDDEN`。
- Enrollment 例外：仅 `POST /v1/devices/enroll` 可用 HTTPS + 一次性 `Authorization: Bearer <opaque token>` 无 mTLS 完成；其余已注册客户端路由（certificates/approvals/trust/audit/device status/break-glass）均要求 mTLS（见 SEC-02/03/04 负例）。
- Compose（真实栈，`scripts/compose-smoke.sh`）：无客户端证书携带有效 device token 访问 `/v1/ca/public-keys` 返回 401；有 mTLS 但无 bearer 也返回 401。
- 复现：`go test ./internal/api -run 'TestT152TLSBoundaryAndTokenNegatives|TestEnrollmentAndRevocationOverRealTLS|TestRevocationBlocksApprovalAndDeviceAPIs' -count=1 -v`；`scripts/compose-smoke.sh`。

### SEC-02 Enrollment token

- `TestT152EnrollmentTokenNegatives`：未知/篡改 token、device UUID 绑定错误、subject UUID/account/client_type 不一致均失败；**不创建 device、不写 device event、不签发 mTLS 证书/device token**；domain 层 `ErrDeviceMismatch` 映射为 `403 DEVICE_MISMATCH`；失败校验回滚 token 消费；成功后重放（新 `Idempotency-Key`）返回 `401 UNAUTHENTICATED` 且设备事件数仍为 1。
- 过期边界：测试将时钟设到 `expires_at`（`now == expires_at`）拒绝；Postgres 集成测试把 `enrollment_tokens.expires_at` 更新到 `now()` 后验证真实 SQL 消费条件拒绝且 0 device。
- Postgres `TestIntegrationT152EnrollmentTokenExpiryAndBinding`：真实表只存 SHA-256 哈希（`TestCLIEnrollmentTokenIssueShowsPlaintextOnceAndStoresHash` 与既有 T147 集成也验证不存明文）；错误绑定不消费 token，正确绑定成功后再次使用被拒；`device_events` 仅 1 条。
- 无 HTTP token 管理端点：`TestT152OperationalSurfaceIsNotInClientContractAndMetrics404` 校验 OpenAPI paths 不含 enrollment+token 端点，且 `POST /v1/enrollment-tokens` 返回 404。发放仍仅经 T147 `ca-admin enrollment-token issue`。
- 复现：`go test ./internal/api ./internal/domain ./internal/store/postgres -run 'TestT152Enrollment|TestEnrollmentToken|TestIntegrationT152EnrollmentToken' -count=1 -v`（Postgres 需 `SSHCA_TEST_DATABASE_URL`）。

### SEC-03 Token 过期与角色混淆

- 签发 claims（`TestT152IssuedTokenClaimsMatchSecurityBaseline`）：header `alg=HS256, typ=JWT`；`iss=sshca`；device token `role=cli`、`aud=sshca-device`、`sub=device_uuid`、`exp`、`iat`、`jti`、`mtls_fingerprint_sha256`；admin token `role=admin`、`aud=sshca-admin`、非空 `sub`；approver token `role=approver`、`aud=sshca-approver`、`device_uuid`、`amr=WINDOWS_HELLO`、`auth_time`、指纹。
- 负例矩阵（`TestT152TokenNegativeMatrix` + HTTP `TestT152TLSBoundaryAndTokenNegatives` 的 `token tamper expiry...` 与 `admin and approver HTTP token negative matrices` 子测试）：
  - device/admin/approver 三种角色分别覆盖：`now >= exp` 拒绝（含 `exp == now` 边界；`exp = now+1` 在窗口内可用）；篡改签名、`alg=none`、未知算法、未知 HMAC secret 拒绝；`exp`/`sub` 缺失拒绝；错误 `iss`/`aud`/`role` 拒绝；未来 `iat` 超过 30s skew 拒绝。
  - approver 额外要求 `device_uuid`/`amr`/`auth_time`/指纹；`auth_time` 缺失、非正数或超出当前时钟 + 30s skew 的“未来认证时间”拒绝（skew 内仍可用）；device/approver 指纹缺失或不匹配拒绝。
  - 跨角色互换：device/admin/approver 已签发 token 分别在另外两个 verifier 上全部拒绝（单元矩阵 6 组互换 + HTTP 路由互换：device token 当 admin/approver、admin token 当 approver、approver token 当 admin/device 均 `401 UNAUTHENTICATED`）。
  - HTTP 层：expired/tampered/wrong issuer/audience/role/fingerprint/missing claims/future `auth_time` 返回 `401 UNAUTHENTICATED`；admin token 不能用于设备证书签发或 approver 端点；device token 不能用于审批列表。
  - 重放语义：未过期且指纹匹配的 JWT 在有效期内可重复使用（文档化 bearer 断言语义），但换另一设备证书重放失败；设备撤销后立即失效（SEC-04）；enrollment token 一次性（SEC-02）。
- 复现：`go test ./internal/devicetoken ./internal/api -run 'TestT152IssuedTokenClaims|TestT152TokenNegativeMatrix|TestT152TLSBoundaryAndTokenNegatives' -count=1 -v`。

### SEC-04 身份与 mTLS 绑定

- 设备 token 绑定：`AuthenticateDevice` 校验 token 指纹与对端证书、注册设备指纹一致；`ValidateDeviceMTLSFingerprint` 对空/损坏的存储指纹失败关闭；`TestT152TLSBoundaryAndTokenNegatives` 验证跨设备 token/证书、篡改指纹、撤销后 token、空或损坏存储指纹均失败；`TestT152AuthenticateDeviceRejectsEmptyOrCorruptStoredFingerprint` 在 domain seam 覆盖同一失败关闭语义。
- 审批 token 绑定：`requireApprover` 除校验 token 指纹等于对端证书外，还要求注册审批设备的 `mTLS_fingerprint_sha256` 等于对端证书（复用 `ValidateDeviceMTLSFingerprint`）；新负例构造“指纹匹配 A 证书但 `device_uuid` 指向 B”的 token，修复前可通过，修复后返回 401；空/损坏存储指纹同样 401。
- 设备撤销：TLS 握手（`VerifyConnection`）与 API（`AuthenticateDevice`）双重拒绝；撤销后 token 仍为未过期 JWT 也不能使用。
- 跨设备审计/状态查询：device token 上传审计批时 `batch.device_uuid`/`signature.key_id` 必须等于认证设备（`TestAuditEventsRejectsCrossDeviceAndBadSignature`）；非自身设备查询返回与不存在设备相同的 404（`TestT152TLSBoundaryAndTokenNegatives`、`TestT114DeviceStatusAuthAndFields`）。
- 复现：`go test ./internal/api ./internal/domain -run 'T152TLSBoundary|T152AuthenticateDeviceRejectsEmpty|AuthenticateDeviceBinds|ApprovalCapableDeviceTokenVerification|AuditEventsRejectsCrossDevice' -count=1 -v`。

### SEC-05 Subject/Approver 绑定

- 请求主体不可伪造：`TestCreateRejectsForgedSubjectUUID`、`TestCreateRejectsForgedSubjectAccount`、`TestCreateRejectsForgedInitiator`、真实 TLS 下 `TestT152TLSBoundaryAndTokenNegatives` 验证伪造 Subject/Initiator 返回 `403 DEVICE_MISMATCH`；TransportHop 不能冒充 Initiator/Subject。
- 审批设备/主体：headless 设备 `approval_capable=false` 且审批路由 `403 FORBIDDEN`（`TestHeadlessApproverForbidden`、`TestT152TLSBoundaryAndTokenNegatives`）；审批设备必须属于认证 Subject；双人审批要求不同 Subject 且至少一人非发起人（`TestTwoPersonApprovalRequiresDistinctSubjects`、`TestDecisionUsesAuthenticatedIdentityAndAuditsTrustChain`）；正文 `Approver.Account`/`AuthMethod` 仅展示不覆盖认证主体（`TestDecisionUsesAuthenticatedIdentityAndAuditsTrustChain`、`TestDecisionRejectsMissingAssertion`、`TestDecisionRejectsAssertionBoundToAnotherRequest`、`TestDecisionRejectsAssertionBoundToAnotherRevision`、`TestDecisionRejectsAssertionBoundToAnotherDecision`、`TestDecisionRejectsAssertionFromUnregisteredKey`、`TestDecisionAllowsMissingAssertionWhenPolicyDisablesIt`、`TestDecisionStillRejectsInvalidAssertionWhenPolicyDisablesIt`）。
- 复现：`go test ./internal/api -run 'T152TLSBoundary|SubjectBinding|TestCreateRejectsForged|HeadlessApprover|TwoPersonApproval|DecisionUsesAuthenticatedIdentity|Decision.*Assertion' -count=1 -v`。

### SEC-06 非浏览器无 CSRF

- 文档决策：[`security-baseline.md` §2](security-baseline.md#2-非浏览器客户端与-csrf) 明确所有客户端为原生非浏览器客户端，认证仅 mTLS + `Authorization: Bearer`，不使用 cookie 会话/自动凭据，不引入 CSRF token。
- 实现验证（`TestT152TLSBoundaryAndTokenNegatives`）：携带伪造 `Cookie` 但无 bearer 访问受保护接口返回 401；成功认证响应无 `Set-Cookie`；admin 管理操作 bearer-only（无 mTLS）和 mTLS-only（无 bearer）均返回 401。
- 代码扫描：`internal/api` 非测试源码的认证只读 `Authorization` 头与 `r.TLS.PeerCertificates`，没有 Cookie/CORS 认证路径：
  `grep -RIn "Cookie\|Access-Control-Allow" internal/api --exclude='*_test.go'`（无匹配）。
- 复现：上述 Go test；`grep -RIn "Cookie\|Access-Control-Allow" wuyuzaddd/ssh-cert-authority/internal/api --exclude='*_test.go'`（无匹配）。

### SEC-07 私钥不落盘/不泄漏

- 生产 signer 边界：`signer.Open` 对 `file`、`ssh-agent` 后端在未显式 `DevMode` 时启动失败（`TestOpenRejectsDevelopmentBackendsOutsideDevMode`）；`TestUnimplementedBackendIsNotSelectable` 拒绝未知后端；`ca-admin key add` 拒绝 PEM/OpenSSH 私钥输入（`TestAddKeyRejectsPrivateKey`、`TestCLIRejectsPrivateKeyAndLastActiveRotation`）。
- 开发/验收边界：compose 使用 runtime-only `ca-dev-init` 生成的 dev cert/key（0600 在独立 volume，仅 CA 容器挂载）；`TestEnsureRuntimeRejectsUnsafeExistingSecretFiles`/`TestEnsureRuntimeRejectsPartialAndMalformedMaterial` 拒绝 symlink/目录/错误权限/空/部分/畸形文件；compose README 明确 mock OpenBao、mock IdP、dev TLS/device CA 与 dev signer 非生产边界。生产 KMS/HSM/OpenBao Transit 不导出私钥（OpenBao/GCP KMS 实现只持有公钥并调用远程签名）。
- 响应/日志/文件扫描：
  - `TestT152EnrollmentRevocationLogsRedacted`：enroll 响应只含 certificate/chain/token，不含 `PRIVATE KEY`；enrollment/revocation/bad-auth 全量 debug 日志不含 enrollment token、device token、admin token、`Authorization`、`Bearer`、`PRIVATE KEY`；device event 不含上述秘密。
  - `TestT152AuditAndLogsRedactionScan`：审批/审计路径日志和 AuditEvent payload 不含 token、Authorization、私钥；错误响应不回显提交的 bearer token。
  - `TestT152SignerFailuresFailClosedAndRedact`/`TestT152PolicyProviderErrorFailsClosedAndRedacts`/`TestT152RealOPAProviderErrorRedactsHTTPAndAuditPolicyReasons`：signer/KMS 与 policy 故障的响应、请求 `Policy_Reasons` 与审计事件不含注入的秘密/堆栈/内部 URL。
  - `TestComposeAssetsAndMockSourcesContainNoCommittedSecrets`：compose、deploy、scripts、mock 源码无提交的私钥/secret 字面量；`ca.env` 无 secret 设置。
  - compose `scripts/compose-smoke.sh`：设备私钥临时文件权限校验为 0600；扫描全部 `docker compose logs` 无 `-----BEGIN ... PRIVATE KEY-----`、`Authorization: Bearer`、明文 enrollment token/device token；扫描后立即删除 token 临时文件，EXIT trap 清理整个 0700 临时目录与容器/volume。
  - 客户端仓库既有证据见 §4。
- 复现：`go test ./internal/signer ./internal/admin ./cmd/ca-admin ./cmd/ca-dev-init ./deploy/compose ./internal/api -run 'T152|OpenRejects|PrivateKey|EnsureRuntime|CommittedSecrets|LogsRedacted' -count=1 -v`；`scripts/compose-smoke.sh`。

### SEC-08 日志脱敏

- 新测试见 SEC-07；覆盖认证失败、签名失败、策略错误、审批错误/路由拒绝、审计拒绝等路径，Problem 响应与日志不含 `Authorization`/token/私钥/内部堆栈/内部 URL。
- 既有回归：`TestLogRequestsRecordsStatusWithoutSecrets`（devhttp mock 日志不记录 query/header/body）、`TestRoutingDenialLogsAuthenticatedIdentityAndStableReasonCode`、`TestT152PolicyProviderErrorFailsClosedAndRedacts`、`TestT152RealOPAProviderErrorRedactsHTTPAndAuditPolicyReasons`、`TestT152SignerFailuresFailClosedAndRedact`。
- 实现修复：`failureFromSigner`、`writePolicyProblem` 与 OPA/policy `fail()` 路径不再拼接 `err.Error()`；`Decision.Reasons`/`Policy_Reasons` 仅写入稳定机器码（如 `POLICY_PROVIDER_UNAVAILABLE`/`POLICY_ATTRIBUTES_UNAVAILABLE`/`INVALID_POLICY_INPUT`），只输出稳定错误码与固定安全文本；storage 错误统一为 `storage service unavailable` / `service not ready`；`/readyz` 503 不回显依赖错误。
- 复现：`go test ./internal/api ./internal/policy ./internal/devhttp -run 'T152|LogRequests|DenialLogs' -count=1 -v`；compose 日志扫描。

### SEC-09 Fail-closed

- **Postgres 不可用/超时/未迁移**：
  - `TestIntegrationT152ReadyzAndPostgresFailureFailClosed`：真实 Postgres 可用时经真实 handler `/readyz=200`；连接池关闭（模拟不可用）时请求 `/readyz` 返回 `503 SERVICE_UNAVAILABLE` Problem（detail `service not ready`，无 password/pool 细节），`/healthz=200` liveness；业务写 `CreateRequest` 返回 `domain.ErrStorageUnavailable`，`certificate_requests`/`audit_events` 均为 0；不可达地址 `postgres.Open` 直接失败，不降级内存模式。
  - `TestT152StorageUnavailableRoutesFailClosedWithStable503`：经真实路由 handler（非直接调用 private `write*Problem`）覆盖 domain（设备状态服务/认证失败、证书请求服务失败）、trust（服务/认证失败）、audit（摄取服务/认证失败）、break-glass（读取服务/设备认证失败）全部存储不可用 503 映射，且不泄漏驱动错误；`TestT152StorageUnavailableMapsToStable503` 仅作为 private mapper 的补充单测保留。
  - `TestT152CancellationAndTimeoutRoutesAreDistinctFromStorageOutage`、`TestIntegrationT152StorageCancellationDistinctFromOutage`、`TestStorageErrorClassification`：存储层不把 `context.Canceled`/`context.DeadlineExceeded` 标记为 `ErrStorageUnavailable`；路由显式返回 408 `request canceled` / 504 `request timed out` 稳定 Problem，业务/事务取消不会误报 503 存储故障；真正连接池关闭仍返回 `ErrStorageUnavailable` 与 503。`TestStorageErrorClassification` 还锁定 `pgx.ErrNoRows` 保持原 identity（不误标存储故障）且 `pgconn.PgError` constraint 可通过 `errors.As` 识别，既有 Postgres 集成测试（not-found/unique/idempotency）保持通过。
  - `TestT152ReadyzRouteFailsClosedAndRedactsProbeErrors`、`TestReadyzRequiresDatabaseAndSigner`、`TestLegacyConstructorsFailClosedWithoutSignerProbe`：经真实 handler 验证 Database 或 Signer 探针失败/nil 时 `/readyz=503` 且脱敏；旧构造器缺 Signer 探针 fail closed；`/healthz` 仅 liveness。
- **Signer/KMS**：`TestT152SignerFailuresFailClosedAndRedact` 覆盖 `KMS_UNAVAILABLE`/`KMS_POLICY_DENIED`/`SIGNING_TIMEOUT`/`INTERNAL_ERROR`：不产生证书、无 `CERTIFICATE_ISSUED` 事件、请求终态 `FAILED` 带稳定 code/retryable，响应与错误信息不含原始 secret/堆栈；`TestProbeSigningFailsClosed` 覆盖 nil/签名错误/空签名/错误公钥，`/readyz` 失败。Compose 停止 `mock-openbao` 后 `/readyz` 在超时内变为 503 `SERVICE_UNAVAILABLE` 且无依赖细节，重启后恢复 ready。
- **Policy/OPA/IdP**：`TestT152PolicyProviderErrorFailsClosedAndRedacts`（标准证书创建 + 审计持久化 DENIED、issuer 调用 0、503、脱敏）；`TestT152RealOPAProviderErrorRedactsHTTPAndAuditPolicyReasons`（真实 `OPAProvider` transport 失败含 secret URL/token：HTTP 503 响应与 AuditEvent `Policy_Reasons` 均只含稳定码 `POLICY_PROVIDER_UNAVAILABLE`）与 `TestT152OPAProviderFailureReasonsAreStableAndRedacted`；`TestT152BuildPolicyProviderAttributeFailureFailsClosed`（IdP/CMDB 503/畸形/decision 注入均失败关闭）；既有 `TestOPAProviderFailClosed`/`TestOPAProviderTimeout`/`TestGuardedProviderFailClosed`/`TestBuildPolicyProviderOPACannotOverrideYAMLDeny`、`TestHTTPAttributeProviderFailClosed`/`TestEvaluateAttributeFailureIsFailClosed`。
- **审计/outbox 存储**：`TestT152AuditStorageFailureRollsBack`（内存事务：请求、幂等键、审计批/事件全部回滚）；`TestIntegrationT152AuditStorageFailureRollsBack`（真实 Postgres 在 `audit_events` 注入触发失败：`ErrStorageUnavailable`，`certificate_requests`/`audit_events`/`idempotency_keys` 均为 0）；既有 `TestIntegrationBreakGlassRevokeRollsBackOnAuditFailure`、`TestT134BreakGlassCacheInsertFailureRollsBackIssuance`。
- 复现：`SSHCA_TEST_DATABASE_URL=... go test ./internal/store/postgres -run 'TestIntegrationT152|Integration' -count=1 -v`；`go test ./internal/api ./internal/policy ./internal/signer ./cmd/ca-service -run 'T152|StorageErrorClassification|ProbeSigning|OPA|Attribute|Guarded' -count=1 -v`；`scripts/compose-smoke.sh`。

### SEC-10 运维面隔离

- 客户端契约边界：`TestT152OperationalSurfaceIsNotInClientContractAndMetrics404` 校验 OpenAPI paths 不含 `healthz`/`readyz`/`metrics`/enrollment-token 路径；handler 上 `/metrics` 与 `/v1/enrollment-tokens` 返回 404，`/healthz` 仅 `ok`、`/readyz` 仅 `ready`/问题 envelope，不含业务数据。
- 部署暴露面：`TestT152ComposePublishedPortsAreInternalOnly` 校验 `compose.yaml` 所有发布端口均带 `127.0.0.1:` 前缀，CA 只发布一个 HTTPS 端口（8443），compose 无 metrics 端口/监听项；`deploy/compose/README.md` 记录内部运维探针语义与生产边界。Compose smoke 匿名请求 `/metrics` 返回 404。
- 探针语义：`TestReadyzRequiresDatabaseAndSigner` 与 `TestLegacyConstructorsFailClosedWithoutSignerProbe`（T147）锁定数据库+signer 双探针 fail-closed；`TestHealthzStaysLiveWhenDependenciesFail` 锁定 liveness 与不泄漏依赖细节；`TestT152ReadyzRouteFailsClosedAndRedactsProbeErrors` / `TestIntegrationT152ReadyzAndPostgresFailureFailClosed` 经真实路由复验 503 与脱敏。
- 备注：`/healthz` 与 `/readyz` 是内部运维探针，不要求客户端证书以便编排器探测，但只存在于 CA 内部监听面，未被公开为客户端 API；生产部署必须保持内部监听/网络访问控制，不可将其反向代理到公网。
- 复现：`go test ./internal/api ./deploy/compose -run 'T152OperationalSurface|T152ComposePublishedPorts|Readyz|Healthz|LegacyConstructors' -count=1 -v`；`grep -RIn "healthz\\|readyz\\|metrics" api/openapi.yaml`（无结果）；`scripts/compose-smoke.sh`。

### SEC-11 时间/窗口/状态边界

- 审批/授权时间窗口：`TestT134BreakGlassTTLAndWindowClipping`、`TestT134BreakGlassSignerClockCrossingWindowBoundaryFailsClosed`、`TestT134BreakGlassCreateReplayPrecedesEntitlementRevocationAndExpiry`、`TestT134MarkIssuedRevalidatesBreakGlassAuthorizationAndTiming`、`TestT134MarkIssuedAndRevocationRaceNeverLeavesOrphanCertificate`、`TestT134MarkIssuedAndDeviceRevokeRaceNeverLeavesOrphanCertificate`。
- 审批新鲜度/撤销/过期：`TestStaleApprovalCapabilityReturns403`、`TestDecisionRejectsExpiredAuthenticatedAt`、`TestDecisionRejectsFutureAuthenticatedAt`、`TestDecisionStillRejectsStaleAuthenticatedAtWhenPolicyDisablesIt`、`TestLocalGrantMismatchIsRejectedAndAudited`、`TestRevocationBlocksApprovalAndDeviceAPIs`。
- BreakGlass 激活时序 `EventTime <= RecordedAt <= sent_at`：`TestT135AuditActivationTimeViolationsAreRejectedPerEvent`、`TestT135IngestBatchActivationTimingRejectionsAndReplay`、`TestT135AuditActivationDuplicateConflictPrecedesTimeRejection`、`TestT135AuditActivationOffsetTimestampsAcceptedAndNormalized`。
- 复现：`go test ./internal/api ./internal/domain -run 'T134|T135|Stale|Expired|Future|Boundary|Window|Race' -count=1 -v`。

### SEC-12 审计完整性/导出

- 既有自动化套件（均位于 CA 仓库，T152 回归执行通过）：
  - 哈希链/篡改/删除/anchor：`internal/audit/chain_test.go`、`internal/store/postgres/t57_audit_chain_integration_test.go`、`t60_purge_chain_anchor_integration_test.go`。
  - 批签名/canonical/幂等/冲突/成员完整性与 `rejected_event_ids`：`internal/audit/batch_test.go`、`internal/api/audit_test.go`、`t58/t63/t64/t65/t66/t67/t68*` 相关测试、`internal/worm/t139_rejected_membership_test.go`。
  - 事件级拒绝不省略 accepted signed 事件：`TestT135AuditActivationTimeViolationsAreRejectedPerEvent`、`TestT135AuditActivationAllRejectedBatchIs202AndReplayable`。
  - WORM 导出/重试/保留/离线验签：`internal/worm/t61_*`、`internal/audit/export_file_test.go`、`cmd/ca-audit-verify/t61/t62/t65`。
  - 投影版本/历史兼容：`internal/audit/t121_projection_version_test.go`、`t135_activation_projection_test.go`、`TestT121ProjectionVersionV1DropsAllSixV14Fields` 等。
- 复现：`go test ./internal/audit ./internal/worm ./cmd/ca-audit-verify ./internal/api -count=1 -v`；`SSHCA_TEST_DATABASE_URL=... go test ./internal/store/postgres -run 'Integration' -count=1 -v`。审计链/导出的 compose 端到端证据另见 S13 T153（如已合入）与发布记录；本矩阵仅引用仓内可复现测试。

## 4. 客户端覆盖边界（Linux / bwssh）

- **Linux 客户端（`wuyuzaddd/ssh-ca-linux`）既有自动化证据**（`integration/s13` = `8e989ca60db2462510ee07055e2513bea8e462f5`）：临时私钥仅存于内存/tmpfs 并在结束清理（`internal/ephemeral`、`internal/sshagent` 零化测试）、enroll token 文件权限/一次性删除（`internal/enroll/token_test.go`、`internal/securefile`）、daemon/CLI 不记录/暴露 token/私钥（`internal/trust/status_test.go` 脱敏错误、`internal/localgrant` 无 key/token 测试、`internal/daemon`/`internal/cli` 认证与撤销测试）。T152 本地复跑命令与结果（2026-12-16）：
  ```bash
  cd /workspace/ssh-ca-linux
  scripts/agent-test.sh ./internal/ephemeral ./internal/sshagent ./internal/securefile \
    ./internal/enroll ./internal/trust ./internal/localgrant ./internal/cli ./internal/daemon
  ```
  CI 工作流：https://github.com/wuyuzaddd/ssh-ca-linux/actions/workflows/ci.yml（必需 job `build-test`，运行 `python3 scripts/check_contract_sync.py --contract-dir ../sshCA-center --bwssh-root ../bwssh`、`go test ./...`、真实 sshd agent/CertificateFile 非 skip 门禁、`go vet ./...`、gofmt、构建与 systemd 校验）。T152 当时分支 CI 尚未运行（历史说明）；后续 Linux CI 已验证通过（历史运行示例：https://github.com/wuyuzaddd/ssh-ca-linux/actions/runs/50073247010，T155 `c367726`）；当前下游已同步 `contract-v1.5.3`（Linux `352f8e4`），最终 T156 closeout 验证/CI/PR merge 记录在 S13 handoff 与 https://github.com/wuyuzaddd/ssh-ca-center/issues/175。
- **Windows/Linux GUI（`wuyuzaddd/bwssh`）既有自动化证据**（`integration/s13` = `ec033da1ca2d7e0d1f515e1b4d0682b28d4330f9`）：`tests/BwSshAgent.Core.Tests/CaTlsTests.cs`、`CaClientTests.cs`、`DeviceIdentityStoreTests.cs`、`KeyManagementTests.cs`、`CredentialProviderTests.cs`、`BreakGlassTests.cs`、`AuditUploaderTests.cs` 等覆盖真实 mTLS、设备身份 DPAPI/OS 保护、token/私钥不写日志/UI、失败关闭。按仓库规则 T152 不在本地运行 dotnet，仅引用可复现 CI 命令与测试文件：
  - Windows CI 命令（workflow 在 `Windows (x64)` 与 `Windows (arm64)` native runner 上执行）：
    `dotnet test --project tests/BwSshAgent.Core.Tests -p:Platform=x64`（arm64 leg 对应 `-p:Platform=arm64`）
  - Linux CI 命令（`Linux (x64)` job，先 `python3 scripts/check_contract_sync.py --contract-dir sshCA-center`）：
    `dotnet test --project tests/BwSshAgent.Linux.Tests/BwSshAgent.Linux.Tests.csproj -c Release --no-build`
  - 必需 job 与工作流链接：https://github.com/wuyuzaddd/bwssh/actions/workflows/ci.yml 的 `Windows (x64)`、`Windows (arm64)`、`Linux (x64)`。T152 当时分支 CI 尚未运行（历史说明）；后续 bwssh CI 已验证通过 Windows x64/arm64 + Linux（历史运行示例：https://github.com/wuyuzaddd/bwssh/actions/runs/50073260179，T155 `d3c745f`；本地按规则不运行 dotnet）；当前下游已同步 `contract-v1.5.3`（bwssh `ca9a0e1`），最终 T156 closeout 验证/CI/PR merge 记录在 S13 handoff 与 https://github.com/wuyuzaddd/ssh-ca-center/issues/175。macOS job 仅在手动 `workflow_dispatch`（`run_macos=true`）时运行，明确 deferred/不声称绿。
- **平台范围**：macOS 继续 deferred/manual，**不声称绿**；真实目标机 sshd 人工验收与真实 CA+客户端 BreakGlass 离线激活人工门禁保持独立记录（见 S13 handoff），T152 不以其替代 CI 证据。

## 5. 已知边界与未关闭项

- 无高危/中危未关闭项；T152 发现的上述安全缺口已在修复分支显式修复并新增回归测试（token 角色/claims、approver 存储指纹空/损坏失败关闭、OPA/policy 审计原因脱敏、路由级存储 503 映射、取消/超时与存储中断区分、未使用 helper 清理）。
- 生产 KMS/HSM/真实 IdP 集成不在 T152 范围：OpenBao/GCP KMS live 测试仍为 opt-in（需外部凭据，不纳入本地/PR 必过证据）；协议级 mock/httptest + compose mock 边界已覆盖 fail-closed；生产部署必须替换 mock 边界（`deploy/compose/README.md`、[`release-and-deployment.md`](release-and-deployment.md)）。
- 新测试无直接静默 skip；Postgres 集成测试复用既有 `integrationStore` helper，仅在本地未设置 `SSHCA_TEST_DATABASE_URL` 时 skip，CI `policy-ci.yml` 显式拒绝 `--- SKIP` 且要求 `--- PASS`；T152 本地运行已设置该变量并全部通过。compose smoke 的临时目录、容器、volume 在成功/失败/中断均清理；本轮 compose 复跑受外部 Docker 镜像源 429 影响（保留为历史记录），T152 修复分支后续合并 CI 已验证通过，最终 T156 收尾验证/CI/PR merge 记录见 S13 handoff 与 https://github.com/wuyuzaddd/ssh-ca-center/issues/175。
- 未改变 `api/openapi.yaml`、`schemas/`、`models/go/contracts.go`、错误码/字段/枚举/端点；未提交 secrets/私钥/DB dump/.env/.scratch。
