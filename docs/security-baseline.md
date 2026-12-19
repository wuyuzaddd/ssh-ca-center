# 安全基线与核对项（v1.0.0 / contract-v1.5.2）

> 版本基线：以 [`CONTRACT-VERSION.md` §1](CONTRACT-VERSION.md#1-当前冻结版本) 的规范表为准（本文随 docs-only `contract-v1.5.2` 发布，不改变 wire 契约与错误码；wire 仍为 `contract-v1.5.0`）。
> 本文澄清既有安全语义，**不改变** `api/openapi.yaml`、`schemas/*.schema.json`、`models/go/contracts.go` 或错误码。实现与验收必须以此作为共同基线；具体证据由 S13 安全验证票（T152）和 QA/发布记录引用核对。

## 1. 传输与认证边界

### 1.1 mTLS 与 enrollment 例外

- **已注册客户端接口全部运行在 HTTPS + mTLS 之上**：CA 验证客户端证书由企业设备 CA 签发、未撤销，并与设备记录/令牌绑定一致。缺证书、错误证书、已撤销设备证书或证书指纹不匹配均拒绝（`401`/`403`，按合约错误码）。
- **唯一首次注册例外**：`POST /v1/devices/enroll` 不要求已有设备证书，使用 HTTPS + MDM/CMDB 预置的一次性 `enrollmentToken`（请求体携带 CSR，私钥不离开设备）。若部署已预置客户端证书，可同时要求 mTLS；不得因注册例外放宽其他已注册接口。
- **enrollment token**：OpenAPI 中为 `bearerFormat: opaque` 的一次性不透明凭据（不是 JWT），短有效期、单次使用、绑定 `device_uuid` 与 `subject_uuid`（以及 `client_type`、Subject 归属/类型），服务端只存哈希，消费必须原子（未使用且在有效期内）；重放/过期/绑定不匹配/正文与 token 不一致（`DEVICE_MISMATCH`）必须失败且不得签发 mTLS 证书或 device token。不新增 enrollment token HTTP 管理端点；生产由 MDM/CMDB 通过 CA 运维 CLI/seed 路径发放，开发/compose 复用同一路径。

### 1.2 Token 模型、最少 claims、过期与重放语义

`adminToken`、`deviceToken`、`approverToken` 是短时 JWT（OpenAPI `bearerFormat: JWT`；服务端验签，拒绝 `alg=none`/未知算法、篡改、错误 `iss`/`aud`/`role`），具体角色见下表。`enrollmentToken` 为 `bearerFormat: opaque`，**不是 JWT**，不得按 JWT 解析/验签，也不适用下表的 JWT 最少 claims/过期规则；其一次性与绑定语义见 §1.1。所有上述 bearer token 仅通过 `Authorization: Bearer` 传输；作为 Bearer 头时必须是可打印 ASCII `0x21`–`0x7E` 且长度 32–8192（OpenAPI 既有约束）。具体角色：

| Token | 用途与强制 mTLS | 最少 claims（服务端必须校验） | 过期与绑定 |
|---|---|---|---|
| `adminToken` | 设备撤销、BreakGlass entitlement 创建/撤销等管理操作；**必须同时有有效 mTLS 客户端证书**，仅泄漏 bearer token 不足以通过 | `sub`（管理员账号，非空）、`role`（admin 角色）、`aud`（管理受众）、`exp` | `exp` 为 UTC Unix 秒且必须存在；`now >= exp` 立即拒绝（不给予过期宽限）；建议/实现同时校验 `iss`、`iat`/未来时钟偏差与记录 `jti`；每次管理操作写 CA 内部管理审计（不新增 v1.5 `AuditEvent`） |
| `deviceToken` | 已注册设备/CLI 的证书、轮询、信任、设备状态、审计上传等；必须 mTLS，且绑定设备身份 | `sub`（= 设备 UUID）、`role=cli`（固定值，与 OpenAPI `deviceToken` 描述一致；拒绝 `admin`/`approver` 等其他角色）、`aud`（设备接口受众）、`exp`，以及与 mTLS 客户端证书绑定的指纹 claim（如 `mtls_fingerprint_sha256` 等于对端证书指纹）或等效通道校验 | `now >= exp` 拒绝；设备被撤销/停用后即使 token 未过期也拒绝；token 的 device UUID 必须与请求路径/正文/审计 `Initiator_UUID` 及 mTLS 证书绑定一致，跨设备使用拒绝 |
| `approverToken` | GUI 审批端待审批列表/详情/决策；必须 mTLS，且设备必须为 GUI 且 `approval_capable=true` | `sub`（审批 Subject/账号）、`role`（approver 角色）、`device_uuid`、`amr`（含 `hwk`/Windows Hello 等本地认证）、`auth_time`（或等价认证时间 claim；决策还校验正文 `approver.authenticated_at` 新鲜度，默认 5 分钟内且不得超前服务器时钟）、`aud`（审批受众）、`exp`，以及 mTLS 指纹绑定 | `now >= exp` 拒绝；审批设备撤销或审批能力撤销后立即拒绝；审批设备必须属于认证 Subject，第二审批人必须为不同 Subject 且至少一人非发起人；正文 `Approver.Account` 仅展示，不覆盖认证主体 |

通用规则：

- **角色混淆**：device/admin/approver 角色与受众不可互换；同一 JWT 不能跨角色使用；缺失必要 claims、空 `sub`/设备字段、过期或指纹不匹配一律 `401`/`403`，不得降级为匿名/其他角色。
- **时钟**：`exp` 采用服务器时钟严格拒绝（`now >= exp`）；未来 `iat` 允许的偏差仅用于时钟偏移防护（当前实现至多 30 秒），不得延长 `exp`；所有节点强制 NTP。
- **重放语义**：v1 token 是短时 bearer 断言，不是一次性 nonce；无状态 JWT 在有效期内可被重放，但设备/审批 token 绑定 mTLS 证书指纹，缺少对应私钥/证书的盗用 token 无法使用；撤销设备/审批能力立即生效。写接口（含审计批、审批决策、entitlement 创建/撤销）依赖 `Idempotency-Key` + 同 key 同体重放返回首次结果、同 key 不同体 `409`/冲突，防止重复副作用；同一 `batch_id`/`event_id` 重放按契约幂等/冲突规则处理。`enrollmentToken` 是一次性凭据，重放必须拒绝（与 JWT 重放区分）。`jti` 用于追踪/关联，不要求 v1 引入集中式 JTI 黑名单，但不得以重放合法的未过期 token 绕过设备撤销、角色/受众绑定或幂等约束。
- **授权边界**：设备 token 只能查询自身设备/生命周期事件（非自身返回 `404` 而非存在性泄漏）；未知/不匹配的 entitlement 查询同样 `404`；管理操作必须 `adminToken` + mTLS，不接受仅 bearer 或仅 mTLS。

## 2. 非浏览器客户端与 CSRF

- 所有客户端（Windows/Linux GUI、Linux headless/daemon、运维/管理 CLI）都是原生非浏览器客户端；认证通过 mTLS + `Authorization: Bearer`，**不使用 cookie 会话或浏览器自动附带凭据**。因此 v1 **不引入 CSRF token、SameSite cookie 或浏览器表单防护机制**；评审不得把缺少 CSRF token 误判为缺陷。
- 服务端不得接受 cookie/环境自动凭据作为上述 API 的认证来源；默认不启用面向不可信浏览器的 CORS/ credentialed CORS。浏览器调用不属于受支持客户端范围。

## 3. 私钥、凭据与日志脱敏

- **私钥不落盘**：生产 CA 私钥只能在 KMS/HSM/OpenBao Transit 内，不可导出；`file`/`ssh-agent` signer 仅显式开发模式可用且生产启动失败拒绝。设备日常临时私钥只存在于内存/`tmpfs`、进程结束或连接结束销毁；OS keystore/TPM/Keychain 仅用于受保护存储；BreakGlass 专用应急密钥存放 OS Keystore/TPM 并与日常临时密钥隔离；不把私钥写入日志、审计、API 响应、崩溃报告或安装包。
- **令牌与秘密**：禁止在日志、错误响应、审计事件、指标标签、命令输出中记录 `Authorization`/Bearer token、enrollment token、CSRF/会话秘密、KMS 凭据、私钥 PEM 或 BreakGlass 密钥材料。日志仅记录必要关联字段（request/event/device/subject ID、错误码、耗时等）；如必须输出配置摘要须脱敏。审计事件 schema 本身禁止私钥/令牌字段。
- **密钥管理/轮换**：CA 公钥轮换遵循四阶段（并行信任→切换签发→自然过期→收缩），任一时刻至少一个 `ACTIVE`；KRL 与 bundle 原子更新并回滚安全；设备/审批密钥轮换可保留多候选公钥用于离线验证。WORM 导出与离线验证不得包含或依赖在线私钥。
- **Dev mode 边界**：开发/测试 secret、mock 凭据、本地 CA/DB 数据与 `.env` 不得提交仓库或进入发布制品；本地测试用临时密钥/临时 DB 必须在结束后清理。

## 4. Fail-closed 与内部运维面

所有安全关键依赖不可用或输入异常时必须 fail closed（fail-closed），不得降级为放行、明文或跳过授权：

- **Postgres 不可用/超时/迁移未完成**：`/readyz` 返回 503（非就绪），业务请求返回 `503` 且不产生签发/状态变更；不得回退到内存/无持久化模式。
- **Policy/IdP/OPA 不可用、超时或返回畸形**：策略评估失败即拒绝/`503`，策略只能收紧不能放宽；IdP/CMDB 属性缺失不得默认为允许；单设备模式配置为 0/非法在加载时拒绝。
- **Signer/KMS/OpenBao 不可用、策略拒绝、超时、畸形签名**：不得签发证书；返回稳定错误（如 `KMS_UNAVAILABLE`/`KMS_POLICY_DENIED`/`SIGNING_TIMEOUT`/`INTERNAL_ERROR`）并记录失败，不向客户端泄漏内部密钥/堆栈。
- **审计存储/outbox 不可用**：状态变更与审计/outbox 写入必须原子/同事务提交失败回滚；不得“先签发后补审计”或静默丢事件。
- **输入与时钟**：严格 schema/格式/长度/Unicode/NUL-CR-LF、未知字段拒绝、UUID 按值校验、时间戳规范解析、证书有效期/授权窗口/激活时间顺序/时钟偏移边界失败即拒绝；损坏文件、错误权限/符号链接/错误 owner、损坏缓存/keystore 均 fail closed；离线不得签发新证书。
- **内部运维端点**：`/healthz`（liveness）与 `/readyz`（Postgres 可用性 + 当前 signer/KMS 可签名性）只属于 CA 内部运维面，**不得放入客户端 OpenAPI 契约**；`/readyz` 在对依赖不可用或 signer 无法签名时返回失败，不得报告 ready；如需 `/metrics` 仅绑定内部监听地址/网络，不匿名暴露公网。健康检查不得绕过认证暴露业务数据。

## 5. 安全核对项（T152 证据清单）

S13 安全验证必须在部署/HTTP/TLS 外部 seam 逐项留证（状态与证据由 T152 记录，发布前无未关闭高危项）：

| ID | 核对项 | 必须覆盖的反例/证据 |
|---|---|---|
| SEC-01 | mTLS 边界 | 缺证书、错 CA 签发证书、已撤销设备证书、错误设备证书导致 401/403；enroll 例外仅限一次性 token（预置证书同时 mTLS 场景通过） |
| SEC-02 | Enrollment token | 重放/过期/未知/绑定 subject/device/client_type 不匹配、篡改/正文伪造 `DEVICE_MISMATCH`；无 HTTP token 管理 API |
| SEC-03 | Token 过期与角色混淆 | 过期（`now >= exp`）、篡改/未知 alg、缺 claim、device/admin/approver 互换、错误 aud/role 一律拒绝 |
| SEC-04 | 身份与 mTLS 绑定 | 设备/审批 token 配错误 mTLS 证书/指纹被拒；设备 token 跨设备访问/审计/查询被拒；设备撤销后 token 与 mTLS 同时失效 |
| SEC-05 | Subject/Approver 绑定 | 伪造 Subject/Initiator、headless 审批、同 Subject 双审批、越权 fallback 被拒；只有 GUI 且 approval_capable 可审批 |
| SEC-06 | 非浏览器无 CSRF | 无 cookie 认证路径；未引入 CSRF token 且文档/评审一致；Bearer-only 或 mTLS-only 管理请求被拒 |
| SEC-07 | 私钥不落盘/不泄漏 | 生产拒绝 file/ssh-agent signer；扫描临时/测试目录与日志/响应不含私钥、令牌、enrollment token、BreakGlass 密钥 |
| SEC-08 | 日志脱敏 | 触发认证失败/签名失败/审批错误/审计拒绝等路径，日志与 Problem 响应不含 Authorization/令牌/私钥/内部堆栈 |
| SEC-09 | Fail-closed | Postgres、policy/OPA/IdP、KMS/signer、审计存储分别不可用/超时/畸形时拒绝签发且不写状态；损坏缓存/配置/权限 fail closed |
| SEC-10 | 运维面隔离 | `/healthz`/`/readyz` 不在客户端 OpenAPI；Postgres 或 signer 不可用时 `/readyz` 非就绪；`/metrics` 若启用仅内部地址，不匿名公开 |
| SEC-11 | 时间/窗口/状态边界 | 审批/证书/entitlement 窗口边界、BreakGlass 激活 `EventTime <= RecordedAt <= sent_at`、撤销/过期/清除竞态均按契约拒绝或安全排序 |
| SEC-12 | 审计完整性/导出 | 事件级拒绝不省略 accepted signed 事件；`rejected_event_ids` 重算合法；链/导出/离线验签按 `docs/audit-chain-and-export.md` 通过 |

## 6. 与规范文档的关系

- 认证/字段 wire 定义见 `api/openapi.yaml` 与 `schemas/*.schema.json`；错误码与状态见 `docs/data-dictionary.md`。
- 审计哈希链/导出/离线验签见 [`audit-chain-and-export.md`](audit-chain-and-export.md)；性能安全容量见 [`performance-baseline.md`](performance-baseline.md)；跨组件发布与部署职责见 [`release-and-deployment.md`](release-and-deployment.md)。T152 对 §5 核对项的逐项可复现证据与客户端覆盖边界见 [`security-checklist-evidence.md`](security-checklist-evidence.md)。任何安全语义变更属于 wire 变更时，必须按 `docs/CONTRACT-VERSION.md` 升级契约，不得在本文静默改义。
