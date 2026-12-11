# S1–S5 修复任务提示词

本文基于 2026-12-11 的 Code Review（固定点 `59dae40`，HEAD `e1be6c5`）重写。这里的 **S1–S5** 指 `specs/001-s1-fix.md` … `specs/005-s5-fix.md` 的修复会话。

## 0. Review 结论

**不需要重写，按 ticket 增量修复。**

- 状态机、Postgres repository、Signer、证书编码、设备撤销、TLS enrollment 的 seam 是可用的，测试也覆盖了核心路径。
- 当前 HEAD 是 **pre-fix baseline**，不是修复完成态。
- 所有缺口都是局部的：配置/路由/错误映射、policy/token、signer 类型与错误分类、S5 handler 硬化，以及 #1 的 LocalGrant 契约。
- `go test ./...` 与 `go vet ./...` 当前通过，但 Postgres 集成默认跳过，不能把“跳过”当通过。

## 1. 当前状态与 issue 映射

- 契约仓库：`/workspace/sshCA-center`，GitHub `wuyuzaddd/ssh-ca-center`，tag `contract-v1.0.0`。
- CA 仓库：`/workspace/ssh-cert-authority`，checkpoint 分支 `wip/s1-s5-review`，commit `e1be6c5`。
- 客户端仓库尚未开发；本阶段不要碰。
- 14 个 GitHub issues 已发布，全部 `ready-for-agent`，native `blocked_by` 已写入。当前 frontier：#1、#2。
- Git identity：`wuyuzaddd <125140965+wuyuzaddd@users.noreply.github.com>`。

| 会话 | Issue | 分支建议 |
|---|---|---|
| S1 | #2 T02 | `fix/t02-ca-scaffolding` |
| S2 | #3 T03 → #4 T04 → #5 T05 | `fix/t03-policy-approval-capability` 等 |
| S3 | #6 T06 → #7 T07 | `fix/t06-single-device` 等 |
| S4 | #8 T08 | `fix/t08-signer-boundary` |
| S5 | #1 T01 → #9 T09 → #10 T10 → #13 T13 → #12 T12 → #11 T11 → #14 T14 | 每个 issue 单独分支 |

## 2. 推荐修复顺序

严格串行时按下面走；允许并行时，只有不同仓库/不同模块才并行。

```text
0. 已完成：checkpoint WIP（wip/s1-s5-review）
1. S1  #2 T02                    共享脚手架
2. S5a #1 T01                    LocalGrant 契约（契约仓库）
3. S2  #3 T03 → #4 T04 → #5 T05  设备能力/token/撤销
4. S4  #8 T08                    Signer 边界
5. S3  #6 T06 → #7 T07           单设备/策略接线
6. S5b #9 T09 → #10 T10 → #13 T13 → #12 T12 → #11 T11 → #14 T14
```

说明：

- #1 可以和 #2 并行，因为在不同仓库；但 #11 必须等 #1。
- #8 可以在 S2 之后独立做；不依赖 S3。
- #9 必须等 #3、#6；#10 等 #4、#9；#11 等 #1、#6、#10；#13 等 #2、#9；#12 等 #6、#10；#14 最后。
- S5 不要整体开一个会话。一次只做一个 issue。

## 3. 全局注意事项

1. **checkpoint 已完成**；每个修复分支从 `wip/s1-s5-review` 创建，不要直接改 checkpoint。
2. **一个 issue 一个会话**；S5 的每个子步骤单独会话。
3. **只做 issue 的 Acceptance criteria**；范围外写 `TODO.md` 或新 issue。
4. **契约变更只允许在 #1**；其他 ticket 需要新字段时停下来，先补 #1。
5. 安全不变量：
   - 设备 UUID 不进入证书 Principal/KeyID/Comment；
   - 只有 GUI 且 `approval_capable=true` 可审批；
   - 离线不得签发普通证书；
   - 不信任 body 的 Subject/Initiator/Approver/IP；
   - 无 LocalGrant + `auto_sign_allowed` 不得 0 审批签发。
6. 测试证据：
   - `go test ./...`、`go vet ./...`；
   - 契约变更跑 `python3 /workspace/sshCA-center/scripts/validate_contract.py`；
   - Postgres 集成必须设置 `SSHCA_TEST_DATABASE_URL`，跳过不算通过。
7. GitHub：开工 comment“开始”，完成 comment 证据；Acceptance 全绿才 close；不要改 native blocked_by。
8. 停止条件：前置未完成、需要新安全策略、需要契约变更但非 #1、缺少 Postgres/KMS、实现与 spec 冲突时停止并回报。

### 3.1 Git 提交规则（详见 `AGENTS.md`）

- 身份固定为 `wuyuzaddd <125140965+wuyuzaddd@users.noreply.github.com>`。
- 一个 issue 一个分支：CA 工作从 `wip/s1-s5-review` 建 `fix/tNN-...`；契约工作从 `main` 建 `fix/tNN-...`。
- 不直接提交 `main`；不 force-push `main` 或已发布 tag；历史重写需用户明确同意。
- commit message 以 ticket 开头，例如 `T03: gate approval capability through policy`；body 写 issue 编号和测试命令。
- 提交前：`go test ./...`、`go vet ./...`；契约变更再跑 `python3 scripts/validate_contract.py`；Postgres 集成若未设置 `SSHCA_TEST_DATABASE_URL`，不能声称通过。
- 开工在 issue comment“开始 + 分支”；完成后 comment 测试证据/handoff；PR 合并且 Acceptance 全绿才 close。
- 禁止提交 secrets、私钥、`.scratch/`、二进制、`.env`、本地 DB dump。

---

## 4. S1 — 共享脚手架（#2）

### Step 1.1：配置表驱动 + 重复校验/常量

```text
【S1 / Step 1.1：配置表驱动与 TTL 常量收敛】

工作目录：/workspace/ssh-cert-authority
分支：从 wip/s1-s5-review 创建 fix/t02-ca-scaffolding
GitHub issue：#2 T02
Spec：specs/001-s1-fix.md

当前问题（Review）：
- config.LoadFromEnv 同时有手写 int-key 验证循环和逐个 envInt 调用，新增 key 要改两处。
- TTL 上限有三处来源：domain prepareNewRequest（MaxTTL/60s floor）、signer.HardMaxStandardTTL=15m、policy.standardHardMaxTTL=3600；其中 3600s 与标准证书 15m 冲突。
- Config.normalize 与 DeviceConfig.normalize 形状重复。

任务：
1. 用一张表驱动整数配置：name、default、min、max；验证与解析共用。
2. 统一标准证书 TTL 上限为 15 分钟、默认 5 分钟；BreakGlass 仍 7 天。找出所有 hard max，消除 3600s 冲突。
3. 收敛 Config.normalize/DeviceConfig.normalize 的重复 clamp 逻辑（共享 helper 或类型）。
4. 补配置默认值/边界测试。

注意：
- 不改公开环境变量名。
- 不改业务行为，只改常量来源/配置解析。
- 如果改 signer/policy 的 TTL，记录到 #2 handoff，供 #6/#8 使用。

验收：
- 新 key 只加一处。
- 标准 TTL >15m 被拒绝；默认 5m。
- go test ./...、go vet ./...。
```

### Step 1.2：路由注册 + error mapper + 幂等入口

```text
【S1 / Step 1.2：路由 owner 注册、统一 problem mapper、幂等入口】

工作目录：/workspace/ssh-cert-authority
分支：继续 fix/t02-ca-scaffolding
GitHub issue：#2 T02

当前问题（Review）：
- server.go 先注册 contract routes 再用字符串前缀过滤，新增端点要改两处。
- writeDeviceProblem 与 writeCertificateProblem 映射重叠错误集，容易分叉。
- NewServerWithHandler 的 logger 参数未使用。
- Service.idempotent 只是转发 runIdempotent（Middle Man）。

任务：
1. 让 device/cert route owner 自己注册；中央 server 只组合，不维护 stub 列表/过滤。
2. 提取共享 error→problem mapper，devices/certificates 共用；保持现有错误码/状态码兼容。
3. 删除未使用的 logger 构造参数。
4. 删除 s.idempotent Middle Man，统一调用 runIdempotent。
5. 补路由注册、error mapping、幂等测试。

注意：
- 不实现 S5 新端点。
- 不改 API contract。
- 与 S5 #14 的 server 收口可能重叠；在 handoff 中标注，S5 不要重复重构。

验收：
- 已实现端点可达；未实现端点仍 501。
- 现有错误码不变。
- go test ./...、go vet ./...。
```

---

## 5. S2 — 设备能力、token、撤销

### Step 2.1：策略门控 approval_capable（#3）

```text
【S2 / Step 2.1：approval_capable 接策略】

工作目录：/workspace/ssh-cert-authority
分支：从 wip/s1-s5-review 创建 fix/t03-policy-approval-capability
GitHub issue：#3 T03
Spec：specs/002-s2-fix.md
前置：#2 完成。

当前问题（Review）：
- approvalCapableFor 只返回 clientType.IsGUI()；PolicyProvider 无法收紧。
- body 的 client_type/approval_capable 已不作为权威，但策略限制缺失。

任务：
1. approval_capable = GUI client_type && PolicyProvider 允许；headless 永远 false。
2. 策略拒绝时注册成功但 approval_capable=false，写审计原因。
3. body 仍只做一致性检查/忽略，不能授予。
4. 补真实 TLS 测试：headless 冒充 GUI、策略拒绝 GUI、正常 GUI。
5. 删除 approvalCapableFor Middle Man。

验收：
- 三种 enrollment 场景测试通过。
- issue comment/close #3。
```

### Step 2.2：approver token TTL 与审计身份（#4）

```text
【S2 / Step 2.2：approver token TTL 与审计身份】

工作目录：/workspace/ssh-cert-authority
分支：fix/t04-token-audit-identity
GitHub issue：#4 T04
前置：#3 完成。

当前问题（Review）：
- IssueApproverToken 使用 m.adminTTL（token.go:183）；approver token 生命周期错误。
- 三个 token issue 方法重复 Claims/JTI 形状。
- ValidateSubjectBinding 有冗余不可达分支。
- 设备审计 Subject 需要继续用存储值。

任务：
1. approver token 使用独立 approver TTL；测试 device/admin/approver TTL 不同。
2. 提取 token claim 构建 helper；device/approver fingerprint 比较共用 securecompare。
3. 修复 ValidateSubjectBinding：HUMAN 禁止 owner；SERVICE 必须有 owner 且不等于自身。
4. enrollment/revocation 审计使用存储 Subject，不取 body。
5. 补 token 重放、fingerprint mismatch、audit subject 测试。

验收：
- TTL 测试；审计测试；go test/vet。
- comment/close #4。
```

### Step 2.3：撤销联动验收（#5）

```text
【S2 / Step 2.3：设备撤销联动验收】

工作目录：/workspace/ssh-cert-authority
分支：fix/t05-revocation-cascade
GitHub issue：#5 T05
前置：#3、#4 完成。

Review 结论：撤销核心已实现（approval off、KRL queue、cache clear、幂等），本会话**不要重写**，只做验收补强。

任务：
1. 验证撤销后：approval_capable=false、token/mTLS 失败、未过期证书进 pending KRL、BreakGlass 清除、审计记录序列号。
2. 补重复撤销幂等、撤销后审批 403、token 失败、队列/缓存断言。
3. 若发现缺口，局部修复；不要重构整个 device service。
4. 记录 pending KRL 输入给 S6。

验收：
- 撤销集成测试通过；go test/vet。
- comment/close #5。
```

---

## 6. S4 — Signer 边界（#8）

### Step 4.1：复用 domain 类型与 GCP 错误分类

```text
【S4 / Step 4.1：Signer 类型复用与 KMS 错误分类】

工作目录：/workspace/ssh-cert-authority
分支：从 wip/s1-s5-review 创建 fix/t08-signer-boundary
GitHub issue：#8 T08
Spec：specs/004-s4-fix.md
前置：#2 完成（可与 S2 并行）。

当前问题（Review）：
- signer.CertificatePurpose 重复 domain 定义；uuidPattern/principalPattern 重复。
- GCP KMS 只分类 init 错误，签名失败未区分 policy/timeout/format。
- signer.CertificateOptions 与 domain.CertificateOptions 字段重复。

任务：
1. 复用 domain.CertificatePurpose/IsUUID/ValidatePrincipals；删除重复常量/正则。
2. GCP KMS 签名失败映射 KMS_POLICY_DENIED/SIGNING_TIMEOUT/INTERNAL_ERROR；错误用 %w。
3. 收敛 signer.CertificateOptions 与 domain 类型（共享类型或明确转换）。
4. 保持 PKCS#11 fail-closed；未知 backend 拒绝。
5. 补 Ed25519/ECDSA/BreakGlass 证书不变量测试；ssh-keygen -L。

验收：
- go test/vet；证书样本可解析。
- comment/close #8。
```

---

## 7. S3 — 单设备与策略接线

### Step 3.1：单设备模式禁止 0/2 审批（#6）

```text
【S3 / Step 3.1：单设备模式与零审批语义】

工作目录：/workspace/ssh-cert-authority
分支：从 wip/s1-s5-review 创建 fix/t06-single-device
GitHub issue：#6 T06
Spec：specs/003-s3-fix.md
前置：#2、#3 完成。

当前问题（Review）：
- validateApprovals 允许 0；normalizeAndValidate 不拒绝 single_device_mode + 0/2。
- required_approvals=0 在 S5 可直接签发，没有 LocalGrant。

任务：
1. single_device_mode=true 必须 required_approvals=1；0/2 在策略加载时拒绝。
2. required_approvals=0 只有 auto_sign_allowed=true 才允许进入；最终仍需 #11 LocalGrant。
3. 审计 SINGLE_DEVICE_EXCEPTION。
4. 策略/API 测试覆盖 0/1/2、单设备、auto-sign allowed/denied。

验收：
- 单设备配置 0/2 被拒绝；API 不再真实 0 审批签发（未接 LocalGrant 前拒绝或保持 PENDING）。
- comment/close #6。
```

### Step 3.2：策略接线与卫生（#7）

```text
【S3 / Step 3.2：策略生产接线与卫生】

工作目录：/workspace/ssh-cert-authority
分支：fix/t07-policy-wiring
GitHub issue：#7 T07
前置：#6 完成。

当前问题（Review）：
- uniqueSorted 仍不排序。
- yaml.go 724 行混合 schema/validation/evaluation。
- policy 仍重复 domain 的 Principal/UUID/GUI 校验（注释却声称单源）。
- ttlLimitsResult、AttributeProvider/OPA wiring 已完成；TTL 3600s 冲突在 S1 Step 1.1 处理。

任务：
1. uniqueSorted 改名 dedupePreserveOrder 或真正排序；选一个并写注释。
2. 复用 domain 校验，删除重复 principalPattern/appCtxRE/UUID 判断。
3. YAML 拆 schema/validation/evaluation，行为不变。
4. 确认 IdP/CMDB provider 非 nil、OPA 可配置 fail-closed；补生产启动测试。
5. 补策略向量：single-device、auto-sign、fallback、CMDB、OPA failure。

验收：
- 策略测试全绿；启动测试；go test/vet。
- comment/close #7。
```

---

## 8. S5 — 契约与审批收口

> S5 每个 Step 是一个独立 issue、独立分支、独立会话。不要合并。

### Step 5.1：LocalGrant 契约（#1）

```text
【S5 / Step 5.1：LocalGrant 契约扩展】

工作目录：/workspace/sshCA-center
分支：从 main 创建 fix/t01-localgrant-contract
GitHub issue：#1 T01
Spec：specs/005-s5-fix.md、specs/000-project-overall.md

任务：
1. 在 OpenAPI/JSON Schema/Go 类型/样例增加 `local_grant`：
   grant_id、device_uuid、process_identity、target_uuid、principal、public_key_fingerprint、issued_at、expires_at、signature。
2. 定义 canonical payload：grant_id|device_uuid|process_identity|target_uuid|principal|public_key_fingerprint|expires_at。
3. 契约升到 v1.1.0；更新 docs/CONTRACT-VERSION.md。
4. 加合法样例 + 过期/错 Target 反例。
5. validate_contract.py 全绿；commit/push；不要改 CA 仓库。

验收：
- 契约 tag v1.1.0；校验全绿；下游同步说明。
- comment/close #1。
```

### Step 5.2：Subject/Initiator 绑定（#9）

```text
【S5 / Step 5.2：证书申请 Subject/Initiator 绑定】

工作目录：/workspace/ssh-cert-authority
分支：从 wip/s1-s5-review 创建 fix/t09-subject-binding
GitHub issue：#9 T09
前置：#3、#6 完成。

当前问题（Review）：
- matchesRequestDevice 只比较 Initiator/TransportHop UUID，不校验存储 Subject。
- S5 body Subject 可伪造。

任务：
1. 认证设备/ token 的 Subject 是权威；Subject_UUID/Subject_Account 不匹配返回 DEVICE_MISMATCH/FORBIDDEN。
2. Initiator_UUID 必须匹配认证设备；TransportHop 声明单独校验。
3. 审计记录认证主体。
4. HTTP API 测试：伪造 Subject、伪造 Initiator、正常 GUI、正常 headless。

验收：
- 伪造路径拒绝；正常路径通过。
- comment/close #9。
```

### Step 5.3：审批决策信任链（#10）

```text
【S5 / Step 5.3：审批主体与断言】

工作目录：/workspace/ssh-cert-authority
分支：fix/t10-approval-trust
GitHub issue：#10 T10
前置：#4、#9 完成。

当前问题（Review）：
- actor/DecidedBy 取 body.Approver.Account。
- assertion/AuthenticatedAt 未校验；只有 GUI 能力检查。
- required_approvals=0 可无条件签发。

任务：
1. 审批主体/账号从认证 token/device 取，body 只做 display。
2. 只有 GUI + approval_capable 可决策。
3. 断言 canonical payload=request_id+revision+decision；验证设备签名；缺失/错绑/revision 不符拒绝。
4. 删除 Unconditional 0 审批路径：0 审批必须等 #11 LocalGrant；在此之前拒绝或保持 PENDING。
5. 审计认证主体、Approver_Device_UUID、auth method、reason。

验收：
- 伪造账号、缺失断言、错 revision、headless 403、合法 GUI 测试。
- comment/close #10。
```

### Step 5.4：410、观测 IP、审计（#13）

```text
【S5 / Step 5.4：410、观测 IP 与审计完整性】

工作目录：/workspace/ssh-cert-authority
分支：fix/t13-retention-observed-ip
GitHub issue：#13 T13
前置：#2、#9 完成。

当前问题（Review）：
- 410 映射存在但过期记录返回 terminal status，没有 purge。
- 审计写 body.InitiatorIP。
- fallback 无条件 15s（本 Step 先加策略开关，供 #12 使用）。

任务：
1. 过期清理任务/保留期；清理后返回 410 REQUEST_EXPIRED；未知 404。
2. 仅可信 reverse-proxy 读 forwarded；否则 transport remote addr；审计 Observed_Source_IP。
3. 审计 Policy_ID/Decision/Reasons、Approver_Device_UUID、Certificate_Purpose 完整。
4. fallback 由 policy fallback_enabled/fallback_after_seconds 控制，先不实现双人。
5. Postgres 集成：清理、410、404、观测 IP。

验收：
- 410/404 测试；IP 测试；审计样本；go test/vet。
- comment/close #13。
```

### Step 5.5：双人审批与 fallback（#12）

```text
【S5 / Step 5.5：双人审批与策略化 fallback】

工作目录：/workspace/ssh-cert-authority
分支：fix/t12-two-person
GitHub issue：#12 T12
前置：#6、#10 完成（#13 已加 fallback 策略）。

当前问题（Review）：
- 任意不同 Subject 的第二审批人可直接决策，绕过 routing/eligibility。
- fallback 在 #13 前无条件；本 Step 消费 #13 的策略字段。

任务：
1. required_approvals=2：两个不同 Subject，至少一人非发起人。
2. 第二审批人必须通过 routing/eligibility 检查，不能任意 GUI。
3. fallback 只按 #13 的 policy 开关/秒数；禁用时 403/409。
4. 两次审批分别审计。
5. API 测试：同 Subject 第二审批、跨 Subject 直接决策、fallback 禁用/超时。

验收：
- 双人/路由/fallback 测试；go test/vet。
- comment/close #12。
```

### Step 5.6：LocalGrant auto-sign（#11）

```text
【S5 / Step 5.6：LocalGrant auto-sign】

工作目录：/workspace/ssh-cert-authority
分支：fix/t11-localgrant-auto-sign
GitHub issue：#11 T11
前置：#1、#6、#10 完成。

当前问题（Review）：
- 无 LocalGrant 校验；required_approvals=0 可直接签发。
- 契约 v1.1.0 已由 #1 提供。

任务：
1. 校验 LocalGrant 签名、设备、进程、Target、Principal、公钥指纹、有效期。
2. 只有 required_approvals=0 + auto_sign_allowed=true + LocalGrant 有效才自动签发。
3. 过期/错设备/错 Target/错 Principal/错指纹/无签名拒绝并审计。
4. LocalGrant 不改证书 TTL；审计 grant_id + LOCAL_GRANT/AUTO_SIGN。
5. API 测试成功与五类失败。

验收：
- 0 审批只在有效 LocalGrant 下签发；其余拒绝。
- comment/close #11。
```

### Step 5.7：契约一致性与 API 收口（#14）

```text
【S5 / Step 5.7：OpenAPI 契约测试与 API 收口】

工作目录：/workspace/ssh-cert-authority
分支：fix/t14-contract-conformance
GitHub issue：#14 T14
前置：#8、#9、#10、#11、#12、#13 完成。

当前问题（Review）：
- 无 OpenAPI/Schema 契约测试。
- certificates.go 1019 行混合 handlers/mappers/issuance/cursor/error。
- server 路由过滤、重复 error mapper。
- 这是最后收口，不要提前重构。

任务：
1. 加载 `/workspace/sshCA-center` 的 OpenAPI+Schema，校验请求/响应/错误码。
2. 拆分 certificates create/status/pending/decision/mapper/cursor/error。
3. devices/certificates 共用 error mapper；route owner 注册。
4. 确认所有 S2–S5 已实现端点契约一致；未实现仍 501。
5. 全量 go test/vet + 契约校验。

验收：
- 契约测试全绿；结构拆分不改变行为。
- comment/close #14；S5 整体可验收。
```

## 9. 交接模板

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
