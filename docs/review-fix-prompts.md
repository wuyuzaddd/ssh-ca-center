# S1–S5 修复任务提示词

本文是当前修复阶段的执行提示词。这里的 **S1–S5** 指 `specs/001-s1-fix.md` … `specs/005-s5-fix.md` 对应的修复会话，不是最初的 S1–S5 开发会话。

> 当前 issue tracker：GitHub Issues in `wuyuzaddd/ssh-ca-center`。
> 本地 `.scratch/` 只是已发布 issue 的草稿，已加入 `.gitignore`；执行时以 GitHub issue 为准。

## 1. 项目基本状态

- 契约仓库：`/workspace/sshCA-center`，GitHub `wuyuzaddd/ssh-ca-center`，`main`，tag `contract-v1.0.0`。
- CA 仓库：`/workspace/ssh-cert-authority`，分支 `s1-ca-v1-foundation`，**S1–S5 代码仍全部未提交/未跟踪**。
- 客户端仓库：`/workspace/bwssh`、`/workspace/ssh-ca-linux`、`/workspace/ssh-ca-android` **尚未创建/开发**。
- 契约状态：OpenAPI + Schema + Go 模型可用，`validate_contract.py` 全绿；T01 会把契约升到 `v1.1.0` 以加入 LocalGrant。
- CA 代码状态：S1–S5 已有实现，`go test ./...` 和 `go vet ./...` 通过；但 S2–S4 复审仍有 18 项 smell + 5 项 spec 问题，S5 还有关键安全缺口。按“代码有问题算未完成”，**S1–S5 均未验收**。
- 测试缺口：Postgres 集成测试默认跳过，覆盖率 0%；没有真实 KMS 集成测试；没有客户端 E2E。
- Issue 状态：14 个 issue 已发布，全部 `ready-for-agent`，native `blocked_by` 已写入。当前 frontier 是 **#1 T01** 和 **#2 T02**。
- Git identity 已设置为 `wuyuzaddd <125140965+wuyuzaddd@users.noreply.github.com>`；不要改回 bot。
- Agent 配置：`AGENTS.md`、`docs/agents/*`、`GLOSSARY.md`、`specs/*` 已存在；单 context。

## 2. Issue 映射

| 会话 | GitHub issues | 说明 |
|---|---|---|
| **S1** | #2 T02 | 共享脚手架 prefactor |
| **S2** | #3 T03 → #4 T04 → #5 T05 | 设备能力/token/撤销链 |
| **S3** | #6 T06 → #7 T07 | 单设备/零审批 + 策略接线 |
| **S4** | #8 T08 | Signer 边界硬化 |
| **S5** | #1 T01, #9–#14 | 契约前置 + S5 六个安全/契约 ticket；**不要在一个会话里全做** |

## 3. 全局注意事项

1. **先 checkpoint 当前 WIP**：CA 仓库的 S1–S5 全部未提交。开始任何修复前，先建分支并提交当前状态（例如 `wip/s1-s5-review`），否则一次误操作会丢失现有实现。
2. **一个 issue 一个会话**，或一个会话只做一个 issue；S5 的 #9–#14 必须逐个做，不要试图一次改完。
3. **只做 issue 的 Acceptance criteria**；范围外发现的问题写进 `TODO.md` 或新 issue，不要顺手修。
4. **不得隐藏契约字段**。需要新字段时，先做 #1 T01，更新 OpenAPI/Schema/Go/样例/文档，升契约 tag，再让下游消费。
5. **安全不变量**：
   - 设备 UUID 不进入证书 Principal/KeyID/Comment；
   - 只有 GUI 且 `approval_capable=true` 可审批；
   - 离线不得签发普通证书；
   - 不信任 body 的 Subject/Initiator/Approver/IP；
   - 不允许 `required_approvals=0` 在没有 LocalGrant + `auto_sign_allowed` 时签发。
6. **测试证据**：`go test ./...`、`go vet ./...`；契约变更跑 `python3 /workspace/sshCA-center/scripts/validate_contract.py`；Postgres 集成测试要显式设置 `SSHCA_TEST_DATABASE_URL`，跳过不算通过。
7. **GitHub 操作**：开工前在 issue 下 comment“开始”，完成后 comment 测试证据和 handoff；只有 Acceptance 全部通过才 close。不要改 issue 的依赖边。
8. **停止条件**：前置 issue 未完成、需要新的安全策略、需要契约变更但 ticket 未授权、缺少 Postgres/KMS 环境、实现与 spec 冲突时，停止并回报，不要猜。

## 4. S1 提示词 — 共享脚手架

```text
【S1-FIX：CA 共享脚手架 prefactor】

工作目录：/workspace/ssh-cert-authority
GitHub issue：#2 T02
Spec：specs/001-s1-fix.md

项目状态：
- S1–S5 代码全部未提交；先创建 checkpoint 分支并提交当前 WIP。
- S1 基础状态机、DB、幂等已有；本会话只清理共享脚手架，不改变业务语义。
- 当前测试 `go test ./...`、`go vet ./...` 通过；Postgres 集成默认跳过。

任务：
1. 配置整数键表驱动，验证与解析共用一张表。
2. route owner 自己注册路由，删除中央 server 的字符串前缀过滤。
3. devices/certificates 共用 error→problem mapper。
4. 幂等入口统一，删除 Middle Man。
5. 删除未使用的 logger 构造参数。
6. 补路由注册、错误映射、配置默认值测试。

注意事项：
- 不改设备/审批/证书业务行为。
- 不改公开环境变量名。
- 与 S5 的 api/server 改动可能冲突；完成后在 handoff 中标注。
- 不用 .scratch；issue 在 GitHub。

验收：
- 现有 HTTP 行为/错误码/环境变量兼容。
- `go test ./...`、`go vet ./...` 全绿。
- issue 下 comment 改动与测试证据，close #2。
```

## 5. S2 提示词 — 设备能力、token、撤销

```text
【S2-FIX：设备能力、token 生命周期与撤销链】

工作目录：/workspace/ssh-cert-authority
GitHub issues：#3 T03 → #4 T04 → #5 T05（按顺序）
Spec：specs/002-s2-fix.md
前置：#2 T02 已完成。

项目状态：
- client_type/Subject 的 enrollment token 权威来源已修复；本会话补 policy 限制、approver TTL 和撤销收口。
- 当前 `IssueApproverToken` 仍使用 admin TTL；headless-as-GUI 测试已存在。
- 设备撤销已有基础实现，但审批能力/证书队列/缓存清理需要完整验收。

任务：
1. #3：approval_capable = GUI client_type 且 PolicyProvider 允许；headless 永远 false；body 不能自封；策略拒绝写入审计；真实 TLS 测试。
2. #4：approver token 用 approver TTL；device/approver token 共用 fingerprint helper；审计用存储 Subject；删 ValidateSubjectBinding 冗余分支。
3. #5：撤销后 approval_capable=false、token/mTLS 失败、未过期证书进 KRL 队列、BreakGlass 缓存清除、审计受影响序列号；重复撤销幂等。

注意事项：
- 不改设备注册成功响应结构。
- 不实现 TPM attestation、MDM token endpoint、device CA HSM（后续 issue）。
- 不得让 body 的 client_type/approval_capable 授予能力。
- 每个 issue 完成后再做下一个；不要一次性改完三个。

验收：
- 每个 issue 的 Acceptance 全绿；`go test ./...`、`go vet ./...`。
- 真实 TLS enrollment/revocation 测试通过。
- 分别 comment/close #3、#4、#5。
```

## 6. S3 提示词 — 策略完整性

```text
【S3-FIX：单设备、零审批与策略生产接线】

工作目录：/workspace/ssh-cert-authority
GitHub issues：#6 T06 → #7 T07
Spec：specs/003-s3-fix.md
前置：#3 T03 已完成。

项目状态：
- YAML/OPA/AttributeProvider 已接线，但单设备模式仍允许 required_approvals=0。
- policy 仍重复 domain 的 Principal/UUID 校验；uniqueSorted 实际不排序；yaml.go 724 行。
- 当前策略输出字段已被 S5 部分消费，但 fallback/single-device 语义不完整。

任务：
1. #6：single_device_mode 必须且只能 required_approvals=1；0/2 在加载时拒绝；0 审批只在 auto_sign_allowed=true 时进入；审计 SINGLE_DEVICE_EXCEPTION。
2. #7：IdP/CMDB provider 非 nil、OPA 可配置 fail-closed；ttlLimits 具名 struct；uniqueSorted 改名或排序；复用 domain 校验；拆分 YAML schema/validation/evaluation。

注意事项：
- 不写客户 OPA 策略，不做动态 reload/multi-tenant。
- 不实现 LocalGrant 验证（#11）。
- 策略只能收紧，不能授予；OPA 不能把 DENY 改 ALLOW。

验收：
- 策略向量覆盖单设备/0/1/2/auto-sign/fallback/OPA failure/CMDB groups。
- 启动测试证明 AttributeProvider 非 nil。
- comment/close #6、#7。
```

## 7. S4 提示词 — Signer 边界

```text
【S4-FIX：Signer 边界硬化】

工作目录：/workspace/ssh-cert-authority
GitHub issue：#8 T08
Spec：specs/004-s4-fix.md
前置：#2 T02 已完成。

项目状态：
- OpenBao/GCP/local 与证书编码已实现；options 单一验证源、PKCS#11 不暴露、ssh-keygen 测试已有。
- 剩余：GCP KMS 错误分类、signer 重复 domain 类型/正则。

任务：
1. signer 复用 domain.CertificatePurpose、IsUUID、ValidatePrincipals；删重复常量/正则。
2. GCP KMS 区分 KMS_POLICY_DENIED / SIGNING_TIMEOUT / INTERNAL_ERROR；错误用 %w。
3. PKCS#11 不作为 backend 暴露；未知 backend fail closed。
4. certificate options 预校验与签发共用规则。
5. 证书不变量测试：KeyID、无 UUID Principal、TTL、ValidAfter、Ed25519/ECDSA、BreakGlass。

注意事项：
- 不实现 PKCS#11。
- 不把真实云凭据放进 CI；集成测试 opt-in。
- 不改 OpenAPI。

验收：
- `go test ./...`、`go vet ./...`。
- 证书样本经 `ssh-keygen -L` 验证。
- comment/close #8。
```

## 8. S5 提示词 — 审批/契约收口

> S5 不是单个会话。先做 #1 T01；#9–#14 每次只做一个 issue。不要把六个 ticket 塞进一个上下文。

```text
【S5-FIX：证书/审批 API 安全与契约收口】

工作目录：
- #1：/workspace/sshCA-center（契约仓库）
- #9–#14：/workspace/ssh-cert-authority（CA 仓库）
GitHub issues：#1 T01 → #9 T09 → #10 T10 → #11 T11 / #12 T12 → #13 T13 → #14 T14
Spec：specs/005-s5-fix.md
前置：#3、#4、#6 已完成；#1 是 #11 的契约前置。

项目状态：
- S5 端点和轮询已有；但 Subject 绑定、审批主体、断言、LocalGrant、fallback、410、观测 IP、契约测试仍缺失。
- 当前证书创建只比较 Initiator/TransportHop UUID；审批审计取 body.Approver.Account。
- required_approvals=0 可在没有 LocalGrant 时签发；15s fallback 无条件开放。
- 当前契约 v1.0.0 没有 LocalGrant 字段；#11 依赖 #1 升到 v1.1.0。

任务（逐个 issue，不要一次全做）：
1. #1：添加 LocalGrant 契约（设备/进程/Target/Principal/公钥指纹/有效期/签名），升 v1.1.0，更新样例/类型/文档。
2. #9：证书申请 Subject/Initiator 绑定认证主体；伪造返回 DEVICE_MISMATCH/FORBIDDEN。
3. #10：审批主体取认证 token；仅 GUI+approval_capable；断言绑定 request_id+revision+decision；缺失/错绑拒绝。
4. #11：LocalGrant 签名/作用域校验；仅 0 审批 + auto_sign_allowed + 有效 grant 才签发；审计 grant_id。
5. #12：双人审批不同 Subject、至少一人非发起人；第二审批人路由/eligibility；fallback 策略开关。
6. #13：过期清理返回 410；观测 IP 只信 transport/可信代理；审计字段完整。
7. #14：OpenAPI/Schema 契约测试；拆分 certificates.go；统一 error mapper；删除 server 路由过滤。

注意事项：
- 不得引入隐藏 body 字段；#1 未完成前不要做 #11。
- 不信任 body 的 Subject/Initiator/Approver/IP。
- 不实现完整 WebAuthn/Passkey、通用 attestation、BreakGlass entitlement、post-sign crash recovery（后续 issue）。
- #14 最后做；不要在前面提前重构 certificates.go。
- 每个 issue 单独 comment/close；测试证据必须包含契约校验。

验收：
- 每个 issue 的 Acceptance 全绿；`go test ./...`、`go vet`；契约校验。
- 安全测试覆盖伪造 Subject、伪造账号、缺失断言、单设备 0 审批、fallback 禁用、跨 Subject 第二审批。
- #14 完成后，S5 才能整体验收。
```

## 9. 交接模板

每个 issue/session 结束都输出：

```text
【Handoff】
- Issue：#N
- 分支/commit：
- 改动摘要：
- 契约版本：
- 测试命令与结果：
- 未完成项 / 新 issue：
- 下一个 issue 的前置条件：
- 需要人工确认的决策：
```
