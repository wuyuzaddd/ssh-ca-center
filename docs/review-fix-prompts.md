# 代码评审修复会话

本文针对 S2/S3/S4/S5 评审发现的问题，给出可复制的修复提示词。

## 问题归属

| 问题 | 责任会话 | 性质 |
|---|---|---|
| `approval_capable` 可由客户端 body 自封；`client_type` 未绑定 enrollment token/MDM 记录 | **S2** | 任务提示词缺少“token 是权威来源”的显式约束；实现也违反了验收项 |
| `Subject_UUID` 可由客户端伪造，未与认证主体绑定 | **S2 + S5** | S2 未把 Subject 绑定到 token；S5 未校验请求 Subject 与认证主体 |
| 审批审计使用 body 中的 `Approver.Account`，丢弃认证主体 | **S5** | 实现错误 |
| Windows Hello 断言、LocalGrant 断言未读取/校验 | **S5** | 任务提示词列出了要求，但未定义断言字段与验收 |
| `required_approvals=0` 无条件签发；15s fallback 无条件开放；第二审批人可跨 Subject | **S5** | 实现与 spec 偏差 |
| 单设备模式未进入 YAML 策略、`SingleDeviceMode` 未接线 | **S3 + S5** | 任务提示词只有名词，没有字段与验收 |
| IdP/CMDB AttributeProvider 未接线、OPA 不可配置 | **S3** | 验收缺少“生产 wiring”检查 |
| 410 Gone 不可达、IP 未按服务端观测值校准、无 OpenAPI 契约测试 | **S5** | 验收项未逐条落实 |
| policy 重复 domain 校验、TTL 返回值、Config env 重复 | **S3 / S1** | 规范问题 |
| `api/certificates.go` 1054 行、重复 error mapper、server 路由过滤 | **S5** | 规范问题 |
| PKCS#11 预留、`boolDefault` 重复、certificate option 双校验 | **S4** | 规范问题 |
| `ValidateSubjectBinding` 冗余分支、fingerprint 比较重复、`s.idempotent` Middle Man | **S2 / S1** | 规范问题 |

**结论：不是单个会话的问题。最严重的是 S2 的“能力绑定”与 S5 的“Subject/审批主体绑定”；S3 缺生产 wiring；S4 只需清理。**

## 修复会话启动顺序

```text
S2-FIX ─┐
S3-FIX ─┼─> S5-FIX（S5 依赖 S2/S3 的接口与策略字段）
S4-FIX ─┘
S1-FIX（可并行，处理共享规范问题）
```

- S2-FIX：现在可开始。
- S3-FIX：现在可开始，与 S2 并行。
- S4-FIX：现在可开始，与 S2/S3 并行。
- S5-FIX：等 S2/S3/S4 合并后开始。
- S1-FIX：可并行，但不要与 S5 同时改 `api/server.go` 的同一区域。

---

## S2-FIX 提示词

```text
【S2-FIX：设备能力与 Subject 绑定安全修复】

工作目录：/workspace/ssh-cert-authority
基线：HEAD 59dae40；S2 改动未提交。先读 CA-SERVICE.md、internal/domain/device*.go、internal/api/devices.go、internal/deviceca/、internal/devicetoken/、migrations/0002_s2_devices.sql。

目标：
修复 S2 评审中的安全缺陷，不扩展新功能。

必须修：
1. client_type 与 approval_capable 的权威来源必须是一次性 enrollment token / MDM 预置记录，不能取 body。
   - 如果 token 未携带允许的 client_type，拒绝注册；body 的 client_type 只能用于一致性校验。
   - approval_capable 永远由服务端根据 token + client_type + 策略计算，忽略 body 值。
2. Subject 绑定：
   - token 的 subject_uuid/subject_account 是权威值；body 必须匹配，不匹配返回 DEVICE_MISMATCH。
   - headless 设备不能注册成 GUI；LINUX_HEADLESS 的 approval_capable 必须为 false。
3. 审计：设备注册/撤销事件使用 token/DB 中的 Subject，不使用 body 的自由文本。
4. 修复 ValidateSubjectBinding 的冗余分支：HUMAN 禁止 OwnerSubjectUUID；SERVICE 必须存在且不能等于自身。
5. 提取 fingerprint constant-time 比较 helper，供 device/approver token 共用。
6. 为上述规则补测试：
   - body 伪造 client_type/approval_capable 被忽略或拒绝；
   - headless token + GUI body 被拒绝；
   - Subject 不匹配被拒绝；
   - 60/30 天撤权后审批接口 403。

验收：
- go test ./...、go vet ./... 全绿。
- 不修改 OpenAPI 契约；若需要 token 字段，先更新 /workspace/sshCA-center 的契约并升级 tag。
- 输出交接：改了哪些文件、测试结果、S5 需要注意的接口变化。
```

---

## S3-FIX 提示词

```text
【S3-FIX：策略完整性与接线修复】

工作目录：/workspace/ssh-cert-authority
基线：HEAD 59dae40；S3 改动未提交。先读 internal/policy/、internal/config、cmd/ca-service/main.go、docs/architecture.md §0、docs/data-dictionary.md §3。

目标：
让策略层真正支撑 S5 的审批/自动签发/单设备/路由，并清理重复校验。

必须修：
1. 删除 policy 层重复的 UUID/Principal/GUI 校验；复用 internal/domain 的验证函数与 ClientType.IsGUI。
2. 新增/接通 YAML 策略字段：
   - single_device_mode（bool）
   - required_approvals（0/1/2）
   - auto_sign_allowed（bool）
   - approver_routing（default_self / designated / fallback_after_seconds）
   - break_glass_allowed
3. 策略输出必须包含：ALLOW/DENY、policy_id、reasons、ttl_cap、required_approvals、auto_sign_allowed、approver_device_uuid 解析结果、single_device_mode。
4. IdP/CMDB AttributeProvider：
   - 在 cmd/ca-service 中接线，不得再传 nil；
   - cmdb_groups / idp_groups 规则必须可用；
   - OPA 通过配置启用，超时/错误 fail-closed。
5. ttlLimits 改为具名 struct，消除四返回值 positional API。
6. 测试：
   - cmdb_groups 命中；
   - single_device_mode 只允许 1 人；
   - auto_sign_allowed 与 LocalGrant 断言组合；
   - OPA 超时 fail-closed；
   - fallback_after_seconds 由策略控制，不是硬编码 15s。

验收：
- go test ./...、go vet ./...。
- 输出策略字段清单，供 S5 接线。
```

---

## S4-FIX 提示词

```text
【S4-FIX：Signer 与证书校验规范清理】

工作目录：/workspace/ssh-cert-authority
基线：HEAD 59dae40；S4 改动未提交。先读 internal/signer/、internal/policy/、internal/api/certificates.go。

目标：
消除 S4 的重复校验与推测性抽象，保持证书安全不变量。

必须修：
1. effectiveOptions 与 validateCertificateOptions 只能有一个事实源：
   - API 预校验调用 signer 的验证函数，或共享一个 options 包；
   - 禁止两处分别实现 force-command/CIDR/break-glass 规则。
2. 删除/收敛 Speculative Generality：
   - PKCS#11 若未实现，不要暴露 config field/constructor；保留接口可以，但用 build tag 或 TODO 标注。
3. 合并重复的 boolDefault helper，放到共享内部工具或 signer 包。
4. 增加证书不变量测试：
   - KeyID=sshca:<RequestID>；
   - Principal 不含设备 UUID；
   - 标准证书 TTL ≤15m，BreakGlass ≤7d；
   - ValidAfter = now-30s；
   - PKCS#11 未实现时不会误选。
5. 不改变 OpenAPI 契约。

验收：
- go test ./...、go vet ./...。
- 输出证书样本与 ssh-keygen -L 校验结果。
```

---

## S5-FIX 提示词

```text
【S5-FIX：证书/审批 API 安全与契约修复】

工作目录：/workspace/ssh-cert-authority
基线：HEAD 59dae40；S5 改动未提交。前置：S2-FIX、S3-FIX、S4-FIX 已合并。先读 internal/api/、internal/domain/、internal/audit/、CA-SERVICE.md，以及 /workspace/sshCA-center 的 OpenAPI/Schema/数据字典。

目标：
修复 S5 评审中的安全与契约偏差，不新增未定义功能。

必须修：
1. Subject/Initiator 绑定：
   - 认证主体（mTLS/device token）是权威来源；
   - 校验请求 Subject_UUID/Subject_Account 与认证主体绑定；
   - headless 不能冒充他人 Subject；缺失绑定返回 DEVICE_MISMATCH/FORBIDDEN。
2. 审批主体：
   - 只有 GUI 且 approval_capable=true 的已注册设备可决策；
   - actor.Account/DecidedBy 必须来自认证主体，不取 body.Approver.Account；
   - 双人审批要求不同 Subject 且至少一人非发起人；第二审批人必须经过路由/eligibility 检查。
3. Windows Hello 断言：
   - 定义 canonical payload：request_id + revision + decision；
   - 校验设备签名/断言；策略要求时缺失则拒绝；
   - 不把 body 的 auth_method 当证据。
4. LocalGrant / auto-sign：
   - 接受并校验签名断言；写入 audit；
   - required_approvals=0 只有在策略 auto_sign_allowed=true 且 LocalGrant 有效时才签发；
   - 禁止无条件内联签发。
5. 单设备模式：
   - 从 S3 策略读取 SingleDeviceMode；required_approvals 强制为 1；
   - 审计标记 SINGLE_DEVICE_EXCEPTION。
6. 15s fallback：
   - 由 S3 策略 approver_routing.fallback_after_seconds 控制；
   - 策略禁止时不得向其他 GUI 开放。
7. 410 Gone：
   - 已过期且被清理的 request 返回 410；
   - 未找到返回 404；不要再用 200 表示过期。
8. IP 校准：
   - 使用服务端观测源 IP（可信反代配置）写入审计；
   - 不信任 body 的 Initiator_IP/TransportHop_IP 作为事实。
9. 契约测试：
   - 增加测试加载 /workspace/sshCA-center/api/openapi.yaml 与 schemas，校验请求/响应/错误码。
10. 规范清理：
   - 拆分 api/certificates.go（create/status/pending/decision/mapper/cursor/error）；
   - 统一 devices/certificates 的 error→problem mapper；
   - 删除 server.go 的 stub 过滤，改为 route owner 注册；
   - 删除 NewServerWithHandler 未使用 logger；
   - 删除 created 变量占位；
   - 消除 s.idempotent Middle Man。

验收：
- go test ./...、go vet ./...。
- 新增安全测试：伪造 Subject、伪造 approval_capable、缺失断言、跨 Subject 第二审批、无 LocalGrant 的 0 审批、策略禁止 fallback。
- OpenAPI 契约测试全绿。
- 输出改动清单与仍需后续处理的 TODO。
```

---

## S1-FIX 提示词（共享规范清理，可并行）

```text
【S1-FIX：共享基础规范清理】

工作目录：/workspace/ssh-cert-authority
基线：HEAD 59dae40；S1 改动未提交。

目标：
只清理跨 S1/S5 的共享规范问题，不改变业务语义。

必须修：
1. config/config.go：消除 integer env key 在 validation loop 与 envInt 中的重复登记；改为表驱动。
2. api/server.go：让 route owner 注册自己的路由，删除先注册再字符串过滤的 stub 列表。
3. 删除 NewServerWithHandler 未使用的 logger 参数。
4. domain/service.go：删除 s.idempotent Middle Man，统一调用 runIdempotent 或保留一层但消除分叉。
5. 为 error→problem 映射提供共享包，devices/certificates 共用。
6. 补测试：路由注册、错误映射、配置默认值。

验收：
- go test ./...、go vet ./...。
- 不修改 OpenAPI 契约。
- 不与 S5-FIX 同时改同一段 server 路由；合并顺序由你决定，但要在交接中说明。
```

## 使用建议

1. 先跑 **S2-FIX + S3-FIX + S4-FIX**，三者可并行。
2. 再跑 **S5-FIX**，因为它依赖 S2 的认证主体和 S3 的策略字段。
3. **S1-FIX** 可并行，但和 S5-FIX 都要改 `api/server.go`，建议 S5-FIX 合并后再做，避免冲突。
4. 每个修复会话结束都要求提交：改动文件、测试结果、契约是否变化、未完成项。
