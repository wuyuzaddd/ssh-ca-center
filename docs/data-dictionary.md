# 数据字典

本文定义 `api/openapi.yaml` 与 `schemas/*.schema.json` 中的字段语义。**JSON Schema 是机器可校验的权威定义**；本文补充业务语义、信任边界与跨字段校验规则。

- 时间：RFC 3339 UTC（`2026-12-09T08:00:00Z`）。
- 传输字段：`snake_case`；唯一例外是 `audit` 对象，保留规范审计名（`Initiator_UUID` 等）。
- 字符串长度按 Unicode 字符计数；IP 同时接受 IPv4/IPv6。
- “必填”指在该对象出现时必填；条件必填在备注中说明。

---

## 1. 通用类型

| 类型 | 定义 | 约束 |
|---|---|---|
| `Uuid` | RFC 4122 UUID | 带连字符；版本 1–8、variant 8/9/a/b |
| `Hostname` | 主机名/FQDN | 1–253 字符，RFC 1123 label |
| `IpAddress` | IPv4/IPv6 | `format: ipv4` 或 `format: ipv6` |
| `Timestamp` | RFC 3339 | UTC，通常以 `Z` 结尾 |
| `Sha256Fingerprint` | OpenSSH 指纹 | `SHA256:` + 43 字符 Base64（可带 `=`） |
| `Principal` | SSH 账号名 | 1–64 字符，`[A-Za-z_][A-Za-z0-9._-]*`；**禁止 UUID**、逗号、空白、换行 |
| `PublicKey` | OpenSSH 公钥 | 单行；允许 `ssh-ed25519`、`ecdsa-sha2-nistp256`、`sk-ssh-ed25519@openssh.com`、`sk-ecdsa-sha2-nistp256@openssh.com`；禁止私钥/PEM/多行 |
| `DeviceRef` | 设备三元组 | `device_uuid` + `hostname` + `ip`；可选 `platform` |

> **UUID 边界**：`device_uuid` 只用于 API 元数据与审计关联，**不得**写入证书 Principal、KeyID、Comment 或 `authorized_keys`。

---

## 2. 证书申请 `CertificateRequest`

`POST /v1/certificates` 请求体。

| 字段 | 类型 | 必填 | 约束/默认 | 说明 |
|---|---|---|---|---|
| `public_key` | `PublicKey` | 是 | ≤ 4096 字符，单行 | 调用方生成的**公钥**；私钥绝不上传 |
| `certificate_purpose` | enum | 否 | `STANDARD`（默认）/`BREAK_GLASS_CACHE` | 标准短时效证书或预签发离线缓存证书 |
| `break_glass_entitlement_id` | string | 条件 | `BREAK_GLASS_CACHE` 必填 | 限时应急授权 ID |
| `public_key_fingerprint_sha256` | `Sha256Fingerprint` | 否 | 服务端必须重算并比对 | 供审批 UI 展示；不一致返回 422 |
| `ttl_seconds` | integer | 是 | STANDARD 60–3600；BREAK_GLASS_CACHE 300–604800 | 请求必须显式提供，Schema 不省略默认。STANDARD Schema 默认 300s、最大 3600s；BREAK_GLASS_CACHE 推荐客户端默认 `86400`（24h），CA policy `break_glass_ttl_cap_seconds` 默认 `86400`、最大 `604800`（7d），并受 entitlement `ttl_seconds` 与剩余窗口收紧；证书 `not_after <= entitlement.not_after`。不声称服务端会省略默认。此条以 JSON Schema 为准 |
| `principals` | array<`Principal`> | 是 | 1–16，唯一 | 目标 SSH 账号；禁止 UUID |
| `audit` | `AuditContext` | 是 | 见 §3 | 审计元数据；不可信输入 |
| `certificate_options` | `CertificateOptions` | 否 | 见 §2.1 | 请求的 OpenSSH 扩展/关键选项 |
| `attestation` | `Attestation` | 否 | 见 §2.2 | Windows/跳板代理对请求载荷的签名 |
| `client` | object | 否 | `component`/`version`/`os` | 仅遥测，不参与授权 |

### 2.1 `CertificateOptions`

| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `force_command` | string | 否 | 1–1024，禁止 NUL/CR/LF | `force-command` critical option |
| `source_address` | array<string> | 否 | 1–16，CIDR | `source-address` critical option |
| `permit_pty` | boolean | 否 | 默认 `true` | 是否允许分配 PTY |
| `permit_port_forwarding` | boolean | 否 | 默认 `false` | 端口转发 |
| `permit_agent_forwarding` | boolean | 否 | 默认 `false` | Agent 转发 |
| `permit_x11_forwarding` | boolean | 否 | 默认 `false` | X11 转发 |

CA 可将选项进一步收紧；最终生效值以签发响应 `extensions` 为准。

### 2.2 `Attestation`

| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `signer` | enum | 是 | `WINDOWS_AGENT` / `TRANSPORT_HOP_AGENT` / `CLI` | 签名主体类型；`TRANSPORT_HOP_AGENT` 为 v1 名称，不再使用旧 `FORWARDER_AGENT` |
| `key_id` | string | 否 | ≤128 | 签名密钥标识，公钥由 CA 侧解析 |
| `signature` | string(base64) | 是 | 16–16384 | 对规范化载荷的签名 |
| `signed_at` | timestamp | 是 | 与服务端时间偏差受限 | 签名时间 |
| `nonce` | string(base64) | 是 | 8–256 | 防重放随机数 |
| `payload_sha256` | string(hex) | 是 | 64 位小写十六进制 | 规范化 JSON 载荷哈希 |

### 2.3 `LocalGrant`

`CertificateRequest.local_grant` 是客户端本地的免审批授权，不是服务端长期授权。它不改变证书 TTL，也不允许离线签发。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `grant_id` | `Uuid` | 是 | 本地授权 ID |
| `device_uuid` | `Uuid` | 是 | 授权所属设备，必须与认证设备一致 |
| `process_identity` | string | 是 | 稳定的进程实例标识，1–256 字符；v1 由客户端本地强制，CA 只验签，不比较请求侧进程 |
| `target_uuid` | `Uuid` | 是 | 必须与请求的 `Target_UUID` 一致 |
| `principal` | `Principal` | 是 | 必须与请求的 Principal 一致 |
| `public_key_fingerprint_sha256` | fingerprint | 是 | 必须与请求公钥指纹一致 |
| `issued_at` | timestamp | 是 | 签发时间 |
| `expires_at` | timestamp | 是 | 过期时间；必须晚于 `issued_at`，且有效期 1–1440 分钟（最大 24h） |
| `signature` | string(base64) | 是 | 设备密钥对 canonical payload 的签名 |
| `signature_key_id` | string | 否 | 签名密钥标识 |

限制与生命周期：

- 有效期 1–1440 分钟；默认 15 分钟，最大 24h。
- 锁屏、退出（logout）、重启或手动撤销时客户端必须清除授权，不得跨重启持久化。
- 启用 auto-sign 需要显式二次确认并再认证；解锁/恢复时再认证；不要求每次签发都再认证。
- CA 验签器必须校验 `0 < expires_at - issued_at <= 24h`（CA 实现跟进）。

Canonical payload（UTF-8）：

```text
grant_id|device_uuid|process_identity|target_uuid|principal|public_key_fingerprint_sha256|issued_at|expires_at
```

canonical payload 中的 `issued_at` / `expires_at` 必须是 UTC `time.RFC3339Nano` 形式（Go 规则会去除秒以下小数的尾随零）。`+00:00`、固定 3/6/9 位小数等变体不是 canonical，签名会失败。示例：`2026-12-09T08:00:00Z`、`2026-12-09T08:00:00.123456789Z`；`2026-12-09T08:00:00.100Z` 不是 canonical。

服务端必须校验：签名、设备、进程、Target、Principal、公钥指纹、有效期；任何不匹配都拒绝并审计。

---

## 3. 审计上下文 `AuditContext`

`CertificateRequest.audit` 与审计事件共享的字段集合。

| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `ConnectionMode` | enum | 是 | `DIRECT` / `VIA_TRANSPORT_HOP` | 区分直连与跳板 |
| `Subject_UUID` | `Uuid` | 是 | 不是设备 UUID | 人/工作负载的稳定身份；来自 IdP 或 CA 本地账号 |
| `Subject_Account` | string | 是 | ≤256 | UPN、sAMAccountName、服务账号名或 CA 本地账号 |
| `Subject_Type` | enum | 是 | `HUMAN` / `SERVICE` | 人类或工作负载 |
| `Subject_Owner_UUID` | `Uuid` | 条件 | `SERVICE` 必填，`HUMAN` 禁止 | 服务账号的责任人 |
| `Approver_Device_UUID` | `Uuid` | 否 | 必须是 `approval_capable=true` 的 GUI 设备；schema 仅对 `APPROVAL_ROUTING_DENIED` 必填；CA 对 `APPROVAL_GRANTED`/`APPROVAL_DENIED`（含 LOCAL_GRANT auto-sign）始终填充 | 指定审批设备；缺省由策略解析 |
| `Initiator_UUID` | `Uuid` | 是 | 与 Target/TransportHop 两两不同 | 实际提交申请的设备；跳板场景为 Windows GUI |
| `Initiator_Hostname` | `Hostname` | 是 | — | 发起方主机名 |
| `Initiator_IP` | `IpAddress` | 是 | 服务端校准 | 发起方 IP；跳板场景为声明值 |
| `Initiator_Platform` | enum | 否 | `LINUX`/`WINDOWS`/`MACOS`/`OTHER` | 发起方平台 |
| `Initiator_Account` | string | 否 | ≤256 | 发起方 OS/域账号，仅取证 |
| `Target_UUID` | `Uuid` | 是 | — | 目标设备 UUID |
| `Target_Hostname` | `Hostname` | 是 | — | 目标主机名 |
| `Target_IP` | `IpAddress` | 是 | — | 目标 IP |
| `App_Context` | string | 是 | `^[a-z0-9][a-z0-9._-]{0,63}$` | 应用上下文，如 `vscode`/`cmd`/`powershell`/`wsl`/`ssh`/`unknown` |
| `App_Context_Source` | enum | 是 | `DECLARED`/`PROCESS_TREE`/`UNAVAILABLE` | 应用上下文来源；不可用时风险升级 |
| `TransportHop_UUID` | `Uuid` | 条件 | `VIA_TRANSPORT_HOP` 必填，`DIRECT` 禁止 | 跳板主机 UUID |
| `TransportHop_Hostname` | `Hostname` | 条件 | 同上 | 跳板主机名 |
| `TransportHop_IP` | `IpAddress` | 条件 | 同上 | 跳板 IP；通常是服务端观测源 IP |
| `TransportHop_Session_ID` | string | 否 | 8–128，`[A-Za-z0-9._:-]` | 跳板会话关联 ID |

条件规则（JSON Schema `if/then/else` 已编码）：

- `ConnectionMode=DIRECT`：`TransportHop_*` 必须全部缺省。
- `ConnectionMode=VIA_TRANSPORT_HOP`：`TransportHop_UUID`、`TransportHop_Hostname`、`TransportHop_IP` 必填。
- `VIA_TRANSPORT_HOP` 且 `App_Context_Source=UNAVAILABLE`：`App_Context` 必须为 `unknown`。

### 场景矩阵

| 场景 | ConnectionMode | Initiator | TransportHop | Target | App_Context |
|---|---|---|---|---|---|
| 无头 A 直连 B | `DIRECT` | A | — | B | `ssh` / 工具名 |
| Windows 经 A 到 B | `VIA_TRANSPORT_HOP` | Windows | A | B | `vscode`/`cmd`/… |
| 跳板降级 | `VIA_TRANSPORT_HOP` | Windows | A | B | `unknown`（`UNAVAILABLE`） |

### 3.1 设备能力与审批路由

设备注册时必须声明 `client_type` 与 `approval_capable`：

| `client_type` | 审批能力 | 说明 |
|---|---|---|
| `WINDOWS_GUI` | 是 | v1 审批端；fork bwssh 改造 |
| `LINUX_GUI` | 是 | v1 Linux 桌面客户端 |
| `LINUX_HEADLESS` | 否 | 仅申请/轮询/信任同步，不弹审批 |
| `ANDROID_GUI` | 是 | 后续版本完整 SSH 客户端 |

审批路由规则：

- 只有 `approval_capable=true` 的 GUI 设备能拉取和决策。
- GUI 发起的请求默认路由到本设备（自己批自己）。
- Headless 请求必须带 `Approver_Device_UUID`，或由 `PolicyProvider` 解析默认审批设备。
- 若指定设备在 `approval_fallback_at` 前未处理，按策略向该 Subject 的其他 GUI 设备开放；默认 15 秒。
- 审批设备 60 天无审批动作，或 30 天无心跳，自动撤销 `approval_capable`；需 CA 管理员或另一台已认证 GUI 重新指定。
- `Approver_Device_UUID`、`last_approval_at`、`last_seen_at`、`approval_revoked_at` 进入设备注册表与审计。

审批设备归属分两层：

- **每次审批**：该次审批的 Approver Device 必须属于**该次审批的认证 Subject**，且 `approval_capable=true`。
- **主审批路由**：请求里的 `Approver_Device_UUID` 是主审批目标，默认属于 Initiator Subject 或其 owner；跨 Subject 指派必须由策略显式允许。
- **双人审批**：第二审批人必须是不同 Subject，其设备属于第二审批人的 Subject，并通过审批角色/eligibility 检查；不能要求第二审批设备属于请求 Subject。

### 3.2 本地授权与自动签发

`LocalGrant` 是客户端本地的免审批授权，不是服务端长期授权：

- 作用域：`(Device_UUID, Process_Identity, Target_UUID, Principal, PublicKey_Fingerprint)`。v1 的 `Process_Identity` 由 GUI 本地强制；CA 没有请求侧进程字段，只验证它被签名覆盖，不能 attest 进程。强进程绑定（OS/TPM attestation）属于 v2。
- 时长：1–1440 分钟可配置，默认 15 分钟，最大 24h；CA 验签器校验 `0 < expires_at - issued_at <= 24h`（CA 实现跟进）。
- 锁屏、空闲锁定、退出、重启、手动撤销即清除；不得跨重启持久化。
- “自动签发模式”是 `LocalGrant` 的预设，不改变 CA 策略，也不允许离线签发。启用 auto-sign 需显式二次确认并再认证；解锁/恢复时再认证；不要求每次签发都再认证。
- **CA 是 LocalGrant / auto-sign 审批审计的唯一事实源**；客户端不得产生 `LOCAL_GRANT` / `AUTO_SIGN` 审批或 grant 审计事件。客户端仍通过 v1.1.0 的 `local_grant` 对象提交已签名的授权（含 `grant_id`、进程身份和签名）；CA 在校验通过或拒绝时写入 `AuditEvent` 的 `Grant_*` / `Local_Grant_Status` / `Auto_Sign` 字段。证书 TTL 仍由策略裁剪。

### 3.3 BreakGlass 缓存证书

当 CA 不可达时，允许使用**预签发缓存证书**（v1 唯一离线签发替代方案）：

- **人工批准的授权（BreakGlass entitlement）**：`BreakGlassEntitlement` 是管理员人工批准的限时应急授权；有效 entitlement + 在线 CA + 策略 `break_glass_allowed=true` 下，缓存证书首次签发与 6h 续期不再逐次人工审批，`required_approvals` 不阻塞缓存证书。entitlement 批准覆盖续期审批的权衡见 `docs/adr/0001-break-glass-entitlement-approval.md`。
- 绑定专用应急密钥，存 OS Keystore/TPM/Keychain，与日常临时密钥隔离。
- `ttl_seconds` 必填 300–604800s；推荐客户端默认 `86400`（24h），策略 `break_glass_ttl_cap_seconds` 默认 `86400`（最大 `604800`/7d），并受 entitlement `ttl_seconds` 与剩余窗口收紧；证书 `not_after <= entitlement.not_after`。最多 5 个 Target。
- 禁止端口转发、agent 转发、X11；可配置 `force-command`/`source-address`。
- 在线时每 6 小时自动续期（复用 `POST /v1/certificates`，无独立续期端点、无 `replaces_request_id`）；每 24h 要求一次本地再认证；entitlement 撤销会把未过期缓存证书序列号加入 KRL，entitlement 过期停止续期（已有证书按 `not_after` 自然失效），设备撤销沿用 `clear_break_glass_cache`。
- 离线激活必须本地再认证、填写 reason、显式确认，并产生单个高优先级 `BREAK_GLASS_ACTIVATION` 审计事件（`SUCCEEDED|FAILED`）；恢复联网后随审计批次补传。
- Emergency CA 不进入 v1.5/v1，无端点；仅作为产品 v1.1 里程碑（非契约版本号）的可选后续，未来启用需单独契约/tag：仅在缓存过期/未覆盖目标时启用，离线私钥/HSM/智能卡 + Shamir k-of-n、双人物理授权、TTL ≤ 15 分钟。

### 3.4 离线认证

- 企业模式：IdP 在线验证；离线只允许使用已签发且未过期的证书。
- 可缓存 Argon2id 密码验证器最多 8 小时，仅用于本地解锁/激活；不得离线签发新证书。
- Windows Hello / Linux keyring / Android biometrics 可作为本地认证器，但不作为 `Subject_UUID` 来源。

---

## 4. 审计事件 `AuditEvent`

落库/WORM/SIEM 的不可变记录。除 §3 全部字段外：

哈希链 `Record_Hash` 预像、genesis、purge anchor/head、投影版本、WORM 导出格式、批成员完整性、`rejected_event_ids` 重算与离线验签预期以 [`audit-chain-and-export.md`](audit-chain-and-export.md) 为规范性说明；`Prev_Record_Hash`/`Record_Hash` 由 CA 服务端生成，客户端上传值不具权威性。

`LOCAL_GRANT` 是 CA 生成的 auto-sign 审计值，表示零审批 LocalGrant 授权，不是人类认证；`APPROVAL_GRANTED` 的 `Approver_UUID`/`Approver_Device_UUID` 使用请求 Subject/Initiator，语义仍是“授权已成立”。

`APPROVAL_ROUTING_DENIED` 记录 **decide-time 的审批路由/eligibility 拒绝**：认证审批人尝试决策，但其设备/Subject、fallback 窗口或第二审批人路由不满足 §3.1 与 §10 rule 18a/18b/20。它不是一次审批决策：

- 不改变申请状态（申请仍为 `PENDING`），不得复用 `APPROVAL_DENIED` 冒充人工拒绝。
- 不复用 `ApprovedAt` / `Decision_Reason`；尝试时间写入 `AttemptedAt`，拒绝原因写入稳定机器码 `Routing_Denial_Reason`（如 `APPROVER_ROUTING_DENIED`），prose 只进服务日志。
- 发射范围：仅 decide-time 每次 attempt 一条；pending list 静默过滤，不发审计事件，也不写 routing-denial 日志（避免逐行 hash-chain 增长与请求枚举）。单条 detail 拒绝只写结构化日志；decide 拒绝写日志并发事件。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `SchemaVersion` | const `"1.0"` | 是 | 审计 schema 版本 |
| `EventID` | `Uuid` | 是 | 事件唯一 ID |
| `RequestID` | `Uuid` | 是 | 申请单 ID |
| `EventType` | enum | 是 | 见 §4.1 |
| `EventTime` | timestamp | 是 | 业务发生时间 |
| `RecordedAt` | timestamp | 是 | 服务端落盘时间 |
| `Observed_Source_IP` | `IpAddress` | 否 | CA/可信反代观测到的源 IP |
| `Declared_Initiator_IP` | `IpAddress` | 否 | 客户端声明的 Initiator IP，保留原值 |
| `Declared_TransportHop_IP` | `IpAddress` | 否 | 客户端声明的 TransportHop IP，保留原值 |
| `Effective_Public_IP` | `IpAddress` | 否 | 按 §3.5 校准后的公网 IP |
| `IP_Resolution` | enum | 否 | `MATCH` / `OBSERVED_PUBLIC_OVER_PRIVATE` / `DECLARED_PUBLIC_OVER_OBSERVED_PRIVATE` / `VPN_EGRESS_RESOLVED` / `AMBIGUOUS` / `DECLARED_ONLY` |
| `Declared_IP_Class` | enum | 否 | `PRIVATE` / `PUBLIC` / `VPN` / `UNKNOWN` |
| `Observed_IP_Class` | enum | 否 | `PRIVATE` / `PUBLIC` / `VPN` / `UNKNOWN` |
| `Principals` | array<`Principal`> | 是 | 1–16 |
| `TTL_Seconds` | integer | 是 | **策略裁剪后**的有效 TTL（STANDARD 60–3600；BREAK_GLASS_CACHE 300–604800） |
| `Certificate_Purpose` | enum | 否 | `STANDARD` / `BREAK_GLASS_CACHE`；缺省按 `STANDARD` |
| `PublicKey_Algorithm` | enum | 条件 | 签发事件必填 |
| `PublicKey_Fingerprint_SHA256` | fingerprint | 条件 | 签发事件必填 |
| `Certificate_Serial` | string(decimal) | 条件 | 签发事件必填；避免 JSON 数值精度丢失 |
| `Certificate_Key_ID` | string | 条件 | 约定 `sshca:<RequestID>` |
| `CA_Key_ID` | string | 条件 | 签发所用 CA key |
| `Certificate_Valid_After` | timestamp | 条件 | 签发事件必填 |
| `Certificate_Valid_Before` | timestamp | 条件 | 签发事件必填 |
| `Approver_UUID` | `Uuid` | 条件 | 审批事件必填 |
| `Approver_Account` | string | 条件 | 审批事件必填 |
| `Approval_Method` | enum | 条件 | 审批事件必填 |
| `ApprovedAt` | timestamp | 条件 | 人工决策（`APPROVAL_GRANTED`/`APPROVAL_DENIED`）必填；`APPROVAL_ROUTING_DENIED` 不得使用 |
| `Grant_ID` | `Uuid` | 条件 | LocalGrant 标识；出现时 `Grant_Type` 与 `Local_Grant_Status` 必填 |
| `Grant_Type` | enum | 条件 | 仅 `LOCAL_GRANT`；`Grant_ID` 存在时必填 |
| `Local_Grant_Status` | string | 条件 | `^(VERIFIED|REJECTED:[A-Z0-9_]+)$`；`REJECTED:*` 要求 `Grant_ID` + `Grant_Type=LOCAL_GRANT` + `EventType=ISSUANCE_FAILED` 且 `Auto_Sign` 不为 `true` |
| `Auto_Sign` | boolean | 否 | `true` 表示 CA 生成的零审批 LocalGrant auto-sign；要求 `EventType=APPROVAL_GRANTED`、`Grant_ID`、`Grant_Type=LOCAL_GRANT`、`Local_Grant_Status=VERIFIED`、`Approval_Method=LOCAL_GRANT` |
| `Approval_Assertion_Verified` | boolean | 否 | 人工审批断言是否验证通过；仅对人类审批方法有意义，`LOCAL_GRANT` 省略 |
| `Approval_Authenticated_At` | timestamp | 否 | 人类审批人认证时间；仅对人类审批方法有意义，`LOCAL_GRANT` 省略 |
| `AttemptedAt` | timestamp | 条件 | `APPROVAL_ROUTING_DENIED` 必填；审批尝试时间，不得用 `ApprovedAt` 代替 |
| `Decision_Reason` | string | 否 | 人工决策理由，≤1024；路由拒绝原因使用 `Routing_Denial_Reason` |
| `Routing_Denial_Reason` | string | 条件 | `APPROVAL_ROUTING_DENIED` 必填；稳定机器码 `^[A-Z][A-Z0-9_]{1,63}$`（当前 code：`APPROVER_ROUTING_DENIED`），≤64，不得写 prose |
| `Remembered_Authorization` | boolean | 否 | bwssh 本地记忆选择；仅审计 |
| `Policy_ID` | string | 否 | 命中的策略 ID |
| `Policy_Decision` | `ALLOW`/`DENY` | 否 | 策略结论 |
| `Policy_Reasons` | array<string> | 否 | 策略原因 |
| `Request_Origin` | enum | 是 | `CLI` / `WINDOWS_APPROVAL` / `SYSTEM` / `BREAK_GLASS`；`BREAK_GLASS` 仅用于 `BREAK_GLASS_ACTIVATION` |
| `Break_Glass_Entitlement_ID` | string | 条件 | 1–128，pattern `^[A-Za-z0-9._:-]+$`；`BREAK_GLASS_ACTIVATION` 必填，其他事件禁止 |
| `Cached_Certificate_Serial` | string(decimal) | 条件 | `^[0-9]{1,40}$`；`BREAK_GLASS_ACTIVATION` 必填，其他事件禁止 |
| `Activation_Result` | enum | 条件 | `SUCCEEDED` / `FAILED`；`BREAK_GLASS_ACTIVATION` 必填，其他事件禁止 |
| `Activation_Mode` | enum | 条件 | 仅 `OFFLINE`；`BREAK_GLASS_ACTIVATION` 必填，其他事件禁止 |
| `Activation_Reason` | string | 条件 | 1–1024，禁止 NUL/CR/LF；`BREAK_GLASS_ACTIVATION` 必填，其他事件禁止 |
| `Failure_Reason` | string | 条件 | 1–1024，禁止 NUL/CR/LF；仅 `Activation_Result=FAILED` 必填且允许，`SUCCEEDED` 与非激活事件禁止 |
| `Reauthenticated` | boolean | 条件 | `BREAK_GLASS_ACTIVATION` 必填；`SUCCEEDED` 必须为 `true`；`FAILED` 如实记录；其他事件禁止 |
| `Explicit_Confirmed` | boolean | 条件 | `BREAK_GLASS_ACTIVATION` 必填；`SUCCEEDED` 必须为 `true`；`FAILED` 如实记录；其他事件禁止 |
| `Reauth_Method` | `AuthMethod` | 条件 | 不得为 `LOCAL_GRANT`；`SUCCEEDED` 必填；`FAILED && Reauthenticated=true` 必填；其他事件禁止 |
| `Attestation_Verified` | boolean | 否 | 断言是否通过验证 |
| `Attestation` | `Attestation` | 否 | 原始断言 |
| `Prev_Record_Hash` | hex64 | 否 | CA 服务端生成的上一条记录哈希（哈希链前驱；客户端上传值不具权威性） |
| `Record_Hash` | hex64 | 否 | CA 服务端生成的本条记录哈希（预像与导出/验签规则见 [`audit-chain-and-export.md`](audit-chain-and-export.md)；客户端上传值不具权威性） |

LocalGrant 审计条件规则（JSON Schema `allOf` 已编码）：

- `Grant_ID` 存在 → `Grant_Type` 与 `Local_Grant_Status` 必填。
- `Auto_Sign=true` → `EventType=APPROVAL_GRANTED`、`Grant_ID`、`Grant_Type=LOCAL_GRANT`、`Local_Grant_Status=VERIFIED`、`Approval_Method=LOCAL_GRANT`。
- `Local_Grant_Status=REJECTED:<REASON>` → `Grant_ID` + `Grant_Type=LOCAL_GRANT` + `EventType=ISSUANCE_FAILED`，且 `Auto_Sign` 不得为 `true`。
- 不定义 `Approval_Method=LOCAL_GRANT → Auto_Sign=true` 反向规则，v1.3.0 遗留事件仍可校验。
- CA 是 approval/grant 审计唯一事实源；客户端不写 approval/grant 事件。设备生命周期事件见 §13.5，独立于 `AuditEvent`。

BreakGlass 激活事件审计规则（JSON Schema `allOf` 已编码）：

- `EventType=BREAK_GLASS_ACTIVATION` 条件必填：`Certificate_Purpose=BREAK_GLASS_CACHE`、`Request_Origin=BREAK_GLASS`、`Activation_Mode=OFFLINE`、`Break_Glass_Entitlement_ID`、`Cached_Certificate_Serial`、`PublicKey_Fingerprint_SHA256`、`Activation_Result`、`Activation_Reason`、`Reauthenticated`、`Explicit_Confirmed`；并禁止 `Certificate_Serial`（必须使用 `Cached_Certificate_Serial`）。
- 所有 BreakGlass 专用字段（`Break_Glass_Entitlement_ID`、`Cached_Certificate_Serial`、`Activation_Result`、`Activation_Mode`、`Activation_Reason`、`Failure_Reason`、`Reauthenticated`、`Explicit_Confirmed`、`Reauth_Method`）与 `Request_Origin=BREAK_GLASS` 在 `EventType != BREAK_GLASS_ACTIVATION` 时禁止。
- `Activation_Result=SUCCEEDED`：`Reauthenticated=true`、`Explicit_Confirmed=true`、`Reauth_Method` 必填且非 `LOCAL_GRANT`；`Failure_Reason` 不得出现。
- `Activation_Result=FAILED`：`Failure_Reason` 必填；`Reauthenticated=true` 时也必填 `Reauth_Method`（非 `LOCAL_GRANT`），`Reauthenticated=false` 时可省略；布尔值如实记录。
- `Reauth_Method` 属性本身使用 `AuthMethod` ref 且 `not const LOCAL_GRANT`。
- 语义：`RequestID` = 原缓存证书请求 ID；`EventTime` 为激活/失败发生时间（允许历史时间），`RecordedAt` 为本地写入时间，batch `sent_at` 为上报时间；CA 校验 `EventTime <= RecordedAt <= batch.sent_at`（严格 UTC RFC3339Nano 解析）。违规按事件拒绝，不新增 receipt code：202 批次 `rejected[].code=VALIDATION_FAILED`，message 指明 `EventTime/RecordedAt/sent_at`。
- 不要求逐事件签名，由 batch 设备签名覆盖；客户端不产生 approval/grant 审计。激活事件由设备本地产生、恢复联网后补传。

### 4.1 `EventType`

| 值 | 触发点 |
|---|---|
| `REQUEST_RECEIVED` | 申请创建、进入 Pending |
| `APPROVAL_GRANTED` | 人工批准，或零审批 auto-sign（`Approval_Method=LOCAL_GRANT`，Subject/设备来自请求，`ApprovedAt` 为签发授权时间；auto-sign 同时带 `Auto_Sign=true`、`Grant_ID`、`Grant_Type=LOCAL_GRANT`、`Local_Grant_Status=VERIFIED`） |
| `APPROVAL_DENIED` | 人工拒绝 |
| `APPROVAL_ROUTING_DENIED` | decide-time 审批路由/eligibility 拒绝（不改变申请状态） |
| `CERTIFICATE_ISSUED` | KMS 签名成功、证书落库 |
| `ISSUANCE_FAILED` | 签名/策略失败，或 `Local_Grant_Status=REJECTED:<REASON>` 的 LocalGrant 拒绝 |
| `REQUEST_EXPIRED` | 超过审批截止时间 |
| `REQUEST_CANCELLED` | 调用方撤销 |
| `CERTIFICATE_REVOKED` | 紧急吊销并进入 KRL |
| `BREAK_GLASS_ACTIVATION` | 设备离线激活/尝试激活缓存证书，单个事件用 `Activation_Result=SUCCEEDED\|FAILED` 区分成功/失败（不拆两个事件） |

---

## 5. 状态响应 `CertificateStatusResponse`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `request_id` | `Uuid` | 是 | 申请单 ID |
| `status` | enum | 是 | `PENDING`/`APPROVED`/`ISSUED`/`DENIED`/`EXPIRED`/`CANCELLED`/`FAILED` |
| `revision` | integer | 是 | 单调递增；作为 ETag |
| `created_at` | timestamp | 是 | 创建时间 |
| `updated_at` | timestamp | 是 | 最近状态变更 |
| `expires_at` | timestamp | 是 | **审批截止时间**，非证书有效期 |
| `poll_after_seconds` | integer | 条件 | PENDING/APPROVED 必填；0–300 |
| `decision` | object/null | 否 | 决策摘要 |
| `certificate` | object/null | 条件 | 仅 `ISSUED` 非空 |
| `failure` | object/null | 条件 | 仅 `FAILED` 非空 |

`decision`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `decision` | `APPROVE`/`DENY` | 是 | 人工决策 |
| `decided_at` | timestamp | 是 | 决策时间 |
| `approver_account` | string | 否 | 审批人账号 |
| `reason` | string | 否 | 理由 |

`failure`：`code`（`KMS_UNAVAILABLE`/`KMS_POLICY_DENIED`/`SIGNING_TIMEOUT`/`INVALID_PUBLIC_KEY`/`INTERNAL_ERROR`）、`message`、`retryable`。

### 5.1 `IssuedCertificate`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `certificate` | string | 是 | 单行 OpenSSH 证书 |
| `ca_key_id` | string | 是 | 签名 CA key |
| `serial` | string(decimal) | 是 | 证书序列号 |
| `key_id` | string | 是 | `sshca:<RequestID>` |
| `principals` | array<`Principal`> | 是 | 目标账号 |
| `valid_after` | timestamp | 是 | 生效时间（`now - 30s` 吸收偏移） |
| `valid_before` | timestamp | 是 | 失效时间 |
| `fingerprint_sha256` | fingerprint | 是 | 证书指纹 |
| `certificate_type` | const `user` | 是 | 用户证书 |
| `certificate_purpose` | enum | 否 | `STANDARD` / `BREAK_GLASS_CACHE` |
| `break_glass_entitlement_id` | string | 条件 | 1–128，pattern `^[A-Za-z0-9._:-]+$`；`certificate_purpose=BREAK_GLASS_CACHE` 时必填，`STANDARD` 或缺省时禁止出现 |
| `issued_at` | timestamp | 是 | 签发时间 |
| `extensions` | object | 否 | 策略收紧后的最终扩展 |

---

## 6. 待审批 `PendingApproval`

`GET /v1/approvals/pending` 列表项。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `request_id` | `Uuid` | 是 | 申请单 |
| `revision` | integer | 是 | 决策时必须回传 |
| `status` | const `PENDING` | 是 | 仅待审批 |
| `created_at` | timestamp | 是 | 创建时间 |
| `expires_at` | timestamp | 是 | 审批截止 |
| `requested_ttl_seconds` | integer | 是 | 请求 TTL |
| `certificate_purpose` | enum | 是 | `STANDARD` / `BREAK_GLASS_CACHE` |
| `effective_ttl_seconds` | integer | 否 | 策略裁剪后 TTL（60–604800；缓存证书可到 7 天） |
| `connection_mode` | enum | 是 | 直连/跳板 |
| `initiator` | `DeviceRef` | 是 | 发起方 |
| `target` | `DeviceRef` | 是 | 目标 |
| `transport_hop` | `DeviceRef`/null | 条件 | 跳板场景必须为对象 |
| `initiator_account` | string | 否 | 发起方账号 |
| `app_context` | string | 是 | 应用上下文 |
| `app_context_source` | enum | 是 | 来源 |
| `principals` | array<`Principal`> | 是 | 目标账号 |
| `public_key` | object | 是 | `algorithm`、`fingerprint_sha256`、可选 `comment`；**不含完整公钥** |
| `risk` | object | 是 | `level` + `flags[]` |
| `attestation_verified` | boolean | 是 | 断言验证结果 |
| `policy_id` | string | 否 | 策略 ID |
| `policy_reasons` | array<string> | 否 | 策略原因 |
| `remembered_authorization` | object | 否 | `matched` + 可选 `scope`；本地提示，不改变 TTL |

`risk.flags` 取值：`APP_CONTEXT_UNAVAILABLE`、`UNKNOWN_APP_CONTEXT`、`FIRST_SEEN_TARGET`、`SOURCE_IP_MISMATCH`、`IP_AMBIGUOUS`、`TTL_ABOVE_POLICY_DEFAULT`、`ATTESTATION_MISSING`、`PUBLIC_KEY_REUSED`、`UNUSUAL_TIME_OF_DAY`。

列表包装：`items[]`、`next_cursor`（null 表示结束）、`server_time`、`poll_after_seconds`。

---

## 7. 审批决策 `ApprovalDecisionRequest`

| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `decision` | `APPROVE`/`DENY` | 是 | — | 人工决策 |
| `expected_revision` | integer | 是 | ≥0 | 乐观锁；不匹配返回 409 |
| `reason` | string | 条件 | `DENY` 必填，≤1024 | 审批理由 |
| `approver` | `ApproverIdentity` | 是 | 见下 | 审批人身份与认证证据 |
| `remembered_authorization` | object | 否 | `enabled` 必填；`scope`、`ttl_seconds` | **仅审计**，CA 不得据此绕过审批或延长证书 |

`ApproverIdentity`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `account` | string | 是 | 域/本地账号 |
| `device_uuid` | `Uuid` | 是 | 审批端设备 UUID |
| `hostname` | `Hostname` | 是 | 审批端主机名 |
| `ip` | `IpAddress` | 是 | 审批端 IP |
| `auth_method` | enum | 是 | `WINDOWS_HELLO`/`FIDO2`/`TPM`/`PASSWORD`/`SSO`；`LOCAL_GRANT` 仅用于 CA auto-sign 审计，客户端不得在审批决策中发送 |
| `authenticated_at` | timestamp | 是 | 认证时间 |
| `assertion` | string(base64) | 否 | 设备对 canonical payload 的分离签名，绑定 request_id、revision 与 decision；服务端在策略 `require_approval_assertion=true`（默认）时必填 |

断言 canonical payload（UTF-8，无结尾换行）：

```text
request_id + "\n" + decimal(expected_revision) + "\n" + decision
```

`decision` 取 `APPROVE` / `DENY`。客户端对上述字节串做设备密钥签名，`assertion` 为签名值的标准 base64；CA 用审批设备登记公钥验签。缺少断言时默认 `403 FORBIDDEN` + `ASSERTION_REQUIRED`；策略显式关闭后允许缺失，但已提供的断言仍必须验签通过。

决策响应：`request_id`、`status`（`APPROVED`/`DENIED`/`ISSUED`）、`revision`、`decided_at`、`decided_by`、`certificate_ready`、可选 `poll_after_seconds`。

---

## 8. CA 公钥 bundle

`GET /v1/ca/public-keys`。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `schema_version` | const `"1.0"` | 是 | schema 版本 |
| `bundle_version` | integer | 是 | 单调递增；作为 ETag |
| `generated_at` | timestamp | 是 | 生成时间 |
| `refresh_after_seconds` | integer | 是 | 30–3600；客户端加 ±20% 抖动 |
| `keys` | array<`CAPublicKey`> | 是 | 至少 1 个，且至少一个 `ACTIVE` |
| `revocation` | object/null | 否 | KRL 指针 |

`CAPublicKey`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `key_id` | string | 是 | 稳定标识 |
| `algorithm` | enum | 是 | `ssh-ed25519`/`ecdsa-sha2-nistp256`/`sk-ssh-ed25519@openssh.com` |
| `public_key` | `PublicKey` | 是 | 单行 OpenSSH 公钥 |
| `fingerprint_sha256` | fingerprint | 是 | 去重键 |
| `status` | enum | 是 | `ACTIVE`/`DEPRECATED`/`REVOKED` |
| `not_before` | timestamp | 是 | 信任起始 |
| `not_after` | timestamp/null | 是（可 null） | 密钥计划到期 |
| `grace_period_ends_at` | timestamp/null | 条件 | `DEPRECATED` 必填；宽限期结束即移除 |
| `deprecated_at` | timestamp/null | 条件 | `DEPRECATED` 必填 |
| `revoked_at` | timestamp/null | 条件 | `REVOKED` 必填 |
| `revocation_reason` | string/null | 条件 | `REVOKED` 必填 |
| `replaced_by_key_id` | string/null | 条件 | `DEPRECATED` 必填 |

状态动作：

| status | 验签 | 新签发 | CLI 动作 |
|---|---|---|---|
| `ACTIVE` | 是 | 是 | 保留 |
| `DEPRECATED` | 是（至宽限期） | 否 | 保留至 `grace_period_ends_at` |
| `REVOKED` | 否 | 否 | 立即移除 + 拉取 KRL |

`revocation` 字段：`krl_available`、`krl_url`（固定 `/v1/revocations/krl`）、`krl_version`、`krl_generated_at`、`krl_refresh_after_seconds`。

KRL 响应为 `application/octet-stream`，头：`ETag`、`X-KRL-Version`、`X-KRL-Generated-At`；`304` 表示无需更新。

---

## 9. 错误 `Problem`

RFC 9457 `application/problem+json`。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `type` | uri-reference | 是 | 错误类型 URI，默认 `about:blank` |
| `title` | string | 是 | 简短标题 |
| `status` | integer | 是 | HTTP 状态码 |
| `detail` | string | 否 | 人类可读说明 |
| `instance` | uri-reference | 否 | 本次错误实例 |
| `code` | enum | 是 | 稳定机器码 |
| `request_id` | string | 是 | 关联 ID |
| `retry_after_seconds` | integer | 否 | 建议重试 |
| `errors` | array | 否 | `field`/`code`/`message` |

`code` 取值：`UNAUTHENTICATED`、`FORBIDDEN`、`DEVICE_MISMATCH`、`VALIDATION_FAILED`、`PRINCIPAL_INVALID`、`PUBLIC_KEY_INVALID`、`TTL_OUT_OF_POLICY`、`IDEMPOTENCY_CONFLICT`、`REQUEST_NOT_FOUND`、`REQUEST_EXPIRED`、`REVISION_CONFLICT`、`APPROVAL_ALREADY_DECIDED`、`SIGNING_FAILED`、`BREAK_GLASS_ENTITLEMENT_NOT_FOUND`、`BREAK_GLASS_ENTITLEMENT_ALREADY_REVOKED`、`BREAK_GLASS_ENTITLEMENT_INVALID`、`BREAK_GLASS_ENTITLEMENT_EXPIRED`、`BREAK_GLASS_ENTITLEMENT_REVOKED`、`BREAK_GLASS_TARGET_NOT_ALLOWED`、`RATE_LIMITED`、`SERVICE_UNAVAILABLE`、`INTERNAL_ERROR`。

BreakGlass 错误码映射（v1.5.0）：

| code | HTTP | 场景 |
|---|---|---|
| `BREAK_GLASS_ENTITLEMENT_NOT_FOUND` | 404 | GET/revoke 未知 `entitlement_id`，或 GET 设备 Subject 不匹配（不泄漏存在性） |
| `BREAK_GLASS_ENTITLEMENT_ALREADY_REVOKED` | 409 | 已撤销后使用新 `Idempotency-Key` 再次撤销；同 key+同体仍优先回放已存 200 |
| `BREAK_GLASS_ENTITLEMENT_INVALID` | 422 | entitlement 未知/格式错误/`SCHEDULED` 未生效/请求引用无效 |
| `BREAK_GLASS_ENTITLEMENT_EXPIRED` | 422 | 缓存证书请求引用的 entitlement 已过期 |
| `BREAK_GLASS_ENTITLEMENT_REVOKED` | 422 | 缓存证书请求引用的 entitlement 已撤销 |
| `BREAK_GLASS_TARGET_NOT_ALLOWED` | 422 | 请求 Target 不在 entitlement `target_uuids` 中 |

创建 entitlement 的字段/窗口/target 数量/TTL 校验使用 400 `VALIDATION_FAILED`；同 `Idempotency-Key` 不同请求体使用 409 `IDEMPOTENCY_CONFLICT`；未知/不匹配 GET/revoke 一律 404；非管理员 revoke 返回 401/403。

---

## 10. 跨字段校验规则（服务端）

| # | 规则 | 失败错误 |
|---|---|---|
| 1 | `Initiator_UUID`、`Target_UUID`、`TransportHop_UUID`（若存在）两两不同 | `VALIDATION_FAILED` |
| 2 | `DIRECT` 禁止任何 `TransportHop_*` | `VALIDATION_FAILED` |
| 3 | `VIA_TRANSPORT_HOP` 必须提供 `TransportHop_UUID/Hostname/IP` | `VALIDATION_FAILED` |
| 4 | `App_Context_Source=UNAVAILABLE` 时 `App_Context=unknown` | `VALIDATION_FAILED` |
| 5 | `principals` 不得为 UUID，不得含逗号/空白/换行 | `PRINCIPAL_INVALID` |
| 6 | 公钥必须单行合法 OpenSSH 公钥，禁止私钥/PEM | `PUBLIC_KEY_INVALID` |
| 7 | `ttl_seconds` 超出策略上限时裁剪，低于 60 拒绝 | `TTL_OUT_OF_POLICY` |
| 8 | `public_key_fingerprint_sha256` 若提供，必须与重算值一致 | `PUBLIC_KEY_INVALID` |
| 9 | v1 设备令牌 `device_uuid` 必须匹配 `Initiator_UUID`；`VIA_TRANSPORT_HOP` 的 `TransportHop_UUID` 必须解析到已登记设备且 hostname 一致；`TransportHop_IP` 走 §3.5 校准，不要求与注册表相等；v1 不支持 hop 作为认证主体 | `DEVICE_MISMATCH` |
| 10 | 按 §3.5 保留声明/观测/有效公网三值；私网+公网、VPN 公网冲突等按规则判定；无法判定标记 `SOURCE_IP_MISMATCH` + `IP_AMBIGUOUS` | 审计 `IP_Resolution` |
| 11 | `expected_revision` 必须等于当前 revision | `REVISION_CONFLICT` |
| 12 | `DENY` 必须提供非空 `reason` | `VALIDATION_FAILED` |
| 13 | 已决策/已过期的申请不可再次决策 | `APPROVAL_ALREADY_DECIDED` |
| 14 | 证书 `key_id` 必须为 `sshca:<RequestID>`；禁止设备 UUID | `INTERNAL_ERROR` |
| 15 | bundle 必须至少包含一个 `ACTIVE` key；`DEPRECATED` 必须有宽限期 | `SERVICE_UNAVAILABLE` |
| 16 | 相同 `Idempotency-Key` 携带不同请求体 | `IDEMPOTENCY_CONFLICT` |
| 17 | `Subject_Type=SERVICE` 必须提供 `Subject_Owner_UUID`；HUMAN 禁止该字段 | `VALIDATION_FAILED` |
| 18a | 每次审批的 Approver Device 必须属于该次审批的认证 Subject，且 `approval_capable=true` | `DEVICE_MISMATCH` |
| 18b | 请求的 `Approver_Device_UUID` 是主审批路由目标，默认属于 Initiator Subject/owner；跨 Subject 指派需策略允许 | `FORBIDDEN` |
| 19 | 只有 `WINDOWS_GUI` / `LINUX_GUI` / `ANDROID_GUI` 可列待审批和决策；`LINUX_HEADLESS` 返回 403 | `FORBIDDEN` |
| 20 | `required_approvals=2` 需要两个不同 `Subject_UUID`，且至少一个非发起人；`SINGLE_DEVICE` 模式仅允许 1 | `VALIDATION_FAILED` |
| 21 | 审批设备 60 天无审批或 30 天无心跳，`approval_capable` 自动置 false 并记审计 | 设备状态变更 |
| 22 | `LocalGrant` 不跨重启；锁屏/退出/撤销后必须失效 | 客户端状态 |
| 23 | BreakGlass 缓存证书 `ttl_seconds` 300–604800s（客户端/策略默认 86400、policy cap 默认 86400 最大 604800）、最多 5 个 Target；超出需策略显式放宽；证书 `not_after <= entitlement.not_after` | `TTL_OUT_OF_POLICY` / `BREAK_GLASS_TARGET_NOT_ALLOWED` |
| 24 | 离线且无有效缓存证书时禁止签发；不得用本地 grant 绕过 CA 在线要求 | `SERVICE_UNAVAILABLE` |
| 25 | `AuditEvent` LocalGrant 条件规则：`Grant_ID` → `Grant_Type`+`Local_Grant_Status`；`Auto_Sign=true` → `APPROVAL_GRANTED`+`Grant_ID`+`Grant_Type=LOCAL_GRANT`+`Local_Grant_Status=VERIFIED`+`Approval_Method=LOCAL_GRANT`；`REJECTED:*` → `Grant_ID`+`Grant_Type=LOCAL_GRANT`+`ISSUANCE_FAILED` 且 `Auto_Sign` 非 true | `VALIDATION_FAILED` |
| 26 | `GET /v1/devices/{device_uuid}` 与 `/events`：设备令牌只能访问自身设备，非自身返回 404；管理令牌可访问任意设备；事件 `limit` 1–200、非法 `limit`/游标返回 400 | `FORBIDDEN` / `REQUEST_NOT_FOUND` / `VALIDATION_FAILED` |
| 27 | LocalGrant 有效期 `0 < expires_at - issued_at <= 24h`；客户端 1–1440 分钟、默认 15、最大 24h，锁屏/退出/重启清除 | `VALIDATION_FAILED`（CA 跟进） |
| 28 | BreakGlass entitlement 窗口 `not_before < not_after` 且 `not_after - not_before <= 1296000s`（15d）；`target_uuids` 1–5 唯一；`ttl_seconds` 300–604800；`approved_by` 1–256、`reason` 1–1024 禁 NUL/CR/LF | `VALIDATION_FAILED`（400） |
| 29 | Entitlement 状态在每次读取/创建响应/幂等回放时按当前时间重算：`revoked_at != null ⇒ REVOKED`（优先于过期）；否则 `now < not_before ⇒ SCHEDULED`、`not_before <= now < not_after ⇒ ACTIVE`、`now >= not_after ⇒ EXPIRED`；未撤销 `revoked_at`/`revocation_reason` 必须为 null，`REVOKED` 时两者非 null | 服务端状态推导 |
| 30 | `BREAK_GLASS_CACHE` 请求必须引用有效 `ACTIVE` entitlement，且 Subject/Target/TTL/窗口匹配策略 `break_glass_allowed`；`required_approvals` 不阻塞缓存证书；错误码 `BREAK_GLASS_ENTITLEMENT_INVALID/EXPIRED/REVOKED`、`BREAK_GLASS_TARGET_NOT_ALLOWED`；entitlement 撤销将未过期缓存证书序列号加入 KRL | 422 / KRL |
| 31 | `BREAK_GLASS_ACTIVATION` 事件条件必填与互斥（见 §4）；`SUCCEEDED` 需 `Reauthenticated=true`、`Explicit_Confirmed=true`、`Reauth_Method` 非 `LOCAL_GRANT` 且无 `Failure_Reason`；`FAILED` 需 `Failure_Reason`；`Certificate_Serial` 禁止；非激活事件禁止 BreakGlass 字段与 `Request_Origin=BREAK_GLASS` | `VALIDATION_FAILED` |
| 32 | `BREAK_GLASS_ACTIVATION` 时间语义 `EventTime <= RecordedAt <= batch.sent_at`（严格 UTC RFC3339Nano，`EventTime` 可历史）；违规按事件拒绝，202 receipt `rejected[].code=VALIDATION_FAILED` 且 message 指明 `EventTime/RecordedAt/sent_at` | `VALIDATION_FAILED`（事件级） |
| 33 | `IssuedCertificate.break_glass_entitlement_id`：`certificate_purpose=BREAK_GLASS_CACHE` 必填，`STANDARD`/缺省禁止 | `VALIDATION_FAILED` |

---

## 11. 状态机

### 11.1 申请单

```text
PENDING ──approve──▶ APPROVED ──sign ok──▶ ISSUED
   │                     └────sign fail──▶ FAILED
   ├──deny──────────────▶ DENIED
   ├──approval deadline─▶ EXPIRED
   └──cancel────────────▶ CANCELLED
```

- 终态：`ISSUED`、`DENIED`、`EXPIRED`、`CANCELLED`、`FAILED`。
- 只有 `ISSUED` 携带证书。
- `revision` 每次状态变更 +1；作为 ETag 与审批乐观锁。

### 11.2 CA key

```text
ACTIVE ──rotate──▶ DEPRECATED ──grace end / emergency──▶ REVOKED
   └──────────────emergency────────────────────────────▶ REVOKED
```

- `DEPRECATED` 仍验签，但停止新签发。
- `REVOKED` 立即停止验签，并进入 KRL。
- 轮换四阶段与时间线见 [architecture.md](architecture.md) §7。

### 11.3 连接场景判定

```text
ConnectionMode == DIRECT?
  ├── 是：Initiator = 发起 Linux 主机，TransportHop = 无
  └── 否：TransportHop 必填；Initiator = Windows；
           App_Context_Source = DECLARED/PROCESS_TREE
           或 UNAVAILABLE（App_Context=unknown，风险标记）
```

---

## 12. 需求字段映射

| 需求字段 | API 位置 | 审计事件字段 | 说明 |
|---|---|---|---|
| `RequestID` | 响应 `request_id` / 路径参数 | `RequestID` | 服务端生成 |
| `Initiator_UUID` | `audit.Initiator_UUID` | `Initiator_UUID` | 设备 UUID |
| `Initiator_Hostname` | `audit.Initiator_Hostname` | `Initiator_Hostname` | — |
| `Initiator_IP` | `audit.Initiator_IP` | `Initiator_IP` | 服务端校准 |
| `Target_UUID` | `audit.Target_UUID` | `Target_UUID` | — |
| `Target_IP` | `audit.Target_IP` | `Target_IP` | — |
| `App_Context` | `audit.App_Context` | `App_Context` | 如 `vscode`/`cmd` |
| `TransportHop_IP` | `audit.TransportHop_IP` | `TransportHop_IP` | 仅跳板场景 |
| 场景区分 | `audit.ConnectionMode` | `ConnectionMode` | `DIRECT` / `VIA_TRANSPORT_HOP` |
| 设备 UUID 不入证书 | `principals[]` 校验 | `Principals` | Schema `not` UUID + 服务端复检 |

---

## 13. 设备注册与撤销

### 13.1 `DeviceEnrollmentRequest`

`POST /v1/devices/enroll`，HTTPS + 一次性 enrollment token，不需要已有的设备证书；若部署预置客户端证书可同时要求 mTLS。这是已注册客户端接口 mTLS 规则的唯一首次注册例外，token 单次使用、过期/重放/绑定不匹配均拒绝（见 [`security-baseline.md`](security-baseline.md)）。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `device_uuid` | `Uuid` | 是 | MDM/CMDB 预置的设备 UUID |
| `hostname` | `Hostname` | 是 | 设备主机名 |
| `platform` | enum | 是 | `LINUX`/`WINDOWS`/`MACOS`/`OTHER` |
| `client_type` | enum | 是 | `WINDOWS_GUI`/`LINUX_GUI`/`LINUX_HEADLESS`/`ANDROID_GUI` |
| `subject_uuid` | `Uuid` | 是 | 绑定的人/工作负载，必须与 token claim 一致 |
| `subject_account` | string | 是 | UPN/服务账号名 |
| `csr_pem` | string(PEM) | 是 | PKCS#10 CSR；私钥不离开设备 |
| `os_version` | string | 否 | 遥测 |
| `attestation` | `Attestation` | 否 | TPM/设备证明 |

### 13.2 `DeviceEnrollmentResponse`

| 字段 | 类型 | 说明 |
|---|---|---|
| `device_uuid` | `Uuid` | 设备 UUID |
| `client_type` | enum | 注册类型 |
| `approval_capable` | boolean | 由 CA 根据类型与策略决定，客户端不能自封 |
| `mtls_certificate_pem` | string | 设备 mTLS 证书 |
| `mtls_ca_chain_pem` | array<string> | CA 链 |
| `device_token` | string | 短时设备令牌，与 mTLS 绑定；作为 `Authorization: Bearer` 传输时客户端限制为可打印 ASCII（`0x21`–`0x7E`）且长度为 32–8192 个 Unicode 码点，不符合者无法在请求头中表示 |
| `token_expires_at` | timestamp | 令牌过期 |
| `registered_at` | timestamp | 注册时间 |

### 13.3 撤销联动

`POST /v1/devices/{device_uuid}/revoke` 同时执行：

- `approval_capable=false`，撤销设备令牌/mTLS；
- 将该设备未过期证书序列号加入下一版 KRL；
- 清理 BreakGlass 缓存证书；
- 通知该 Subject 的其他 GUI 设备和管理员；
- 写管理审计事件，记录 reason、操作者和受影响证书数量。

### 13.4 设备状态 `DeviceStatus`

`GET /v1/devices/{device_uuid}` 返回裸 `DeviceStatus` 对象（无包装）。设备令牌只能查询自身设备，非自身返回 404；管理令牌可查询任意设备。v1 不提供心跳写入接口。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `device_uuid` | `Uuid` | 是 | 设备 UUID |
| `subject_uuid` | `Uuid` | 是 | 绑定 Subject |
| `subject_account` | string/null | 否 | 账号；可空或省略 |
| `client_type` | enum | 是 | 客户端类型 |
| `platform` | enum | 是 | 平台 |
| `hostname` | `Hostname` | 是 | 主机名 |
| `approval_capable` | boolean | 是 | 当前审批能力 |
| `approval_revoked_at` | timestamp/null | 否 | 审批能力撤销时间；未撤销为 `null` 或缺省 |
| `last_seen_at` | timestamp/null | 否 | 最近心跳/活跃时间 |
| `last_approval_at` | timestamp/null | 否 | 最近审批动作时间 |
| `revoked_at` | timestamp/null | 否 | 设备撤销时间 |
| `revocation_reason` | string/null | 否 | 撤销原因；≤1024 |
| `revision` | integer | 是 | ≥0，单调递增，供 UI 乐观刷新 |
| `created_at` | timestamp | 是 | 注册时间 |
| `updated_at` | timestamp | 是 | 最近更新时间 |
| `approval_idle_revoke_after_seconds` | integer | 是 | ≥0，默认 `5184000`（60 天） |
| `heartbeat_idle_revoke_after_seconds` | integer | 是 | ≥0，默认 `2592000`（30 天） |

### 13.5 设备生命周期事件流 `DeviceLifecycleEvent`

独立于证书 `AuditEvent` 的设备生命周期事件流，由 `GET /v1/devices/{device_uuid}/events` 返回，按时间倒序（newest first）；`limit` 1–200 默认 50，`cursor` 游标分页，非法 `limit`/游标返回 400。设备令牌只能查询自身设备，非自身返回 404；管理令牌可查询任意设备。

事件字段（`SchemaVersion=1.0`）：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `SchemaVersion` | const `"1.0"` | 是 | 事件 schema 版本 |
| `EventID` | `Uuid` | 是 | 事件 ID |
| `DeviceUUID` | `Uuid` | 是 | 设备 UUID |
| `SubjectUUID` | `Uuid` | 是 | 绑定 Subject |
| `EventType` | enum | 是 | `DEVICE_ENROLLED` / `DEVICE_REVOKED` / `APPROVAL_CAPABILITY_REVOKED` |
| `Actor` | string | 是 | 1–256 字符，禁止 NUL/CR/LF |
| `Reason` | string | 是 | 1–1024 字符，禁止 NUL/CR/LF |
| `EventTime` | timestamp | 是 | 事件发生时间 |
| `RecordedAt` | timestamp | 是 | 落盘时间 |
| `RequestID` | `Uuid` | 否 | 关联的证书申请 ID |
| `Details` | object | 否 | 严格对象，可省略或为空；全部字段可选 |

`Details` 可选字段：`client_type`、`platform`、`hostname`、`approval_capable`、`approver_token_ttl_seconds`（整数 0–604800）、`last_seen_at`、`last_approval_at`、`approval_revoked_at`、`revocation_reason`（≤1024）、`revoked_by`（≤256）。未知字段被拒绝。

列表响应 `DeviceLifecycleEventList`：`items[]`（最多 200 条）、`next_cursor`（必填，可为 `null`）、`server_time`（必填）。

---

## 14. 审计批次 `AuditEventBatch`

`POST /v1/audit/events`。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `batch_id` | `Uuid` | 是 | 幂等批次 ID |
| `device_uuid` | `Uuid` | 是 | 上传设备 |
| `sent_at` | timestamp | 是 | 发送时间 |
| `events` | array<`AuditEvent`> | 是 | 1–500 条 |
| `signature` | object | 是 | `algorithm`、`key_id`、`signature`、`signed_at`、`batch_hash` |

响应 `AuditBatchReceipt`：`batch_id`、`accepted`、`duplicates`、`rejected[]`（`event_id`/`code`/`message`）。

重放语义：

- 完全相同的 `batch_id` + canonical bytes 重放：返回存储的 receipt（202），不重复写入。
- 同一 batch 内重复 `event_id`，或跨 batch_id 复用已存储的 `event_id`：整体 422，不写入任何事件或 batch 记录。
- `duplicates` / `rejected` 字段保留用于 receipt 兼容；跨 batch 旧事件不会作为 duplicate 接受。

批次 canonicalization 与签名覆盖：

- canonical payload 仅包含 `{batch_id, device_uuid, sent_at, events}`，`signature` 完全排除。
- `events` 保持 wire order，不排序；每个时间戳归一化为 UTC `RFC3339Nano`（`Z`，去除尾随零）。
- canonical JSON 使用 RFC 8785 JCS 等价规则：UTF-8、key 排序、无空白、no HTML escaping、整数保持整数。
- `batch_hash = lowercase_hex(SHA256(canonical_bytes))`。
- `signature.signature` 是设备密钥对 **canonical_bytes** 的签名，不是对 hex `batch_hash` 的签名；CA 用认证设备的登记公钥验签。
- 同一 `batch_id` 不同 canonical bytes/hash 是冲突；同一 `event_id` 不同 payload/device 也是冲突。

---

## 15. 离线缓存证书

- `certificate_purpose=BREAK_GLASS_CACHE` 时 `ttl_seconds` 必填 300–604800 秒，必须提供 `break_glass_entitlement_id`；推荐客户端默认 `86400`，CA policy `break_glass_ttl_cap_seconds` 默认 `86400`（最大 `604800`），并受 entitlement `ttl_seconds` / 剩余窗口收紧；不声称服务端省略默认，Schema 不新增默认值。
- 有效 entitlement + 在线 CA + 策略 `break_glass_allowed=true` 时，首次签发与 6h 续期不再逐次人工审批，`required_approvals` 不阻塞缓存证书；entitlement 批准覆盖续期审批的权衡见 ADR 0001。
- 专用应急密钥存 OS Keystore/TPM；日常临时密钥不复用。
- 最多 5 个 Target；禁止端口/agent/X11 转发。
- 在线每 6h 自动续期（复用 `POST /v1/certificates`），但每 24h 要求一次再认证；CA 可随时按序列号吊销。
- entitlement 撤销使其未过期缓存证书序列号进入 KRL；entitlement 过期停止续期（证书按 `not_after` 自然失效）；设备撤销沿用 `clear_break_glass_cache`。
- 离线激活必须本地再认证 + reason + 显式确认，并产生单个 `BREAK_GLASS_ACTIVATION` 审计事件（成功/失败用 `Activation_Result` 区分）；恢复联网后补审计。
- Emergency CA 不进入 v1.5/v1，无端点；仅作为产品 v1.1 里程碑（非契约版本号）的可选后续，未来启用需单独契约/tag，仅在缓存过期/未覆盖目标时启用：离线 HSM/智能卡、Shamir k-of-n、双人物理授权、TTL ≤ 15 分钟。

## 16. BreakGlass entitlement

`schemas/break-glass-entitlement.schema.json` 顶层为 `BreakGlassEntitlementCreateRequest`（`POST /v1/break-glass/entitlements` 请求体），`$defs` 定义 `BreakGlassEntitlement`、`BreakGlassEntitlementRevokeRequest`、`BreakGlassEntitlementRevocationResponse`。

### 16.1 `BreakGlassEntitlementCreateRequest`

| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `subject_uuid` | `Uuid` | 是 | — | 授权的 Subject |
| `target_uuids` | array<`Uuid`> | 是 | 1–5，唯一 | 覆盖的 Target 设备 |
| `ttl_seconds` | integer | 是 | 300–604800 | 单张缓存证书 TTL 上限（客户端/策略默认 86400） |
| `not_before` | timestamp | 是 | 严格早于 `not_after` | 窗口开始；窗口 ≤1296000s（15d） |
| `not_after` | timestamp | 是 | 窗口 ≤15d | 窗口结束；缓存证书 `not_after <= entitlement.not_after` |
| `approved_by` | string | 是 | 1–256，禁 NUL/CR/LF | 批准人/批准主体 |
| `reason` | string | 是 | 1–1024，禁 NUL/CR/LF | 业务理由 |

`additionalProperties: false`。字段/窗口/target 数量/TTL 校验失败返回 400 `VALIDATION_FAILED`（语义窗口校验同时在 `scripts/validate_contract.py` 显式执行）。

### 16.2 `BreakGlassEntitlement`

| 字段 | 类型 | 必填 | 约束 | 说明 |
|---|---|---|---|---|
| `entitlement_id` | string | 是 | 1–128，pattern `^[A-Za-z0-9._:-]+$` | 服务端生成 |
| `subject_uuid` | `Uuid` | 是 | — | 同创建请求 |
| `target_uuids` | array<`Uuid`> | 是 | 1–5，唯一 | 同创建请求 |
| `ttl_seconds` | integer | 是 | 300–604800 | 同创建请求 |
| `not_before` / `not_after` | timestamp | 是 | 窗口 ≤1296000s | 同创建请求 |
| `approved_by` | string | 是 | 1–256，禁 NUL/CR/LF | 同创建请求 |
| `reason` | string | 是 | 1–1024，禁 NUL/CR/LF | 同创建请求 |
| `status` | enum | 是 | `SCHEDULED`/`ACTIVE`/`EXPIRED`/`REVOKED` | 每次读/创建响应/幂等回放按当前时间重算 |
| `created_at` | timestamp | 是 | — | 创建时间 |
| `revoked_at` | timestamp\|null | 是（可空） | 未撤销必须 null；`REVOKED` 时非 null | 撤销时间 |
| `revocation_reason` | string\|null | 是（可空） | 1–1024，禁 NUL/CR/LF；未撤销必须 null；`REVOKED` 时非 null | 撤销理由 |

状态优先级/边界：`revoked_at != null ⇒ REVOKED`（即使已过 `not_after`）；否则 `now < not_before ⇒ SCHEDULED`；`not_before <= now < not_after ⇒ ACTIVE`；`now >= not_after ⇒ EXPIRED`。

### 16.3 撤销请求与响应

- `BreakGlassEntitlementRevokeRequest`：`{reason}` 必填，string 1–1024，禁 NUL/CR/LF，`additionalProperties: false`。
- `BreakGlassEntitlementRevocationResponse`：`{entitlement, revoked_cache_certificates}`，`revoked_cache_certificates` 为必填 integer ≥0（未过期并加入 KRL 的缓存证书数）。

### 16.4 API 与幂等

- `POST /v1/break-glass/entitlements`：`mtls+adminToken`，`Idempotency-Key` 必填；201 返回 `BreakGlassEntitlement`。
- `GET /v1/break-glass/entitlements/{entitlement_id}`：`mtls+deviceToken`（已认证设备注册的 `subject_uuid == entitlement.subject_uuid`，不要求 target 命中）或 `mtls+adminToken`（任意）；返回裸 `BreakGlassEntitlement`；未知/不匹配一律 404 `BREAK_GLASS_ENTITLEMENT_NOT_FOUND`。
- `POST /v1/break-glass/entitlements/{entitlement_id}/revoke`：`mtls+adminToken`，`Idempotency-Key` 必填；200/400/401/403/404/409/422/429/503。
- 幂等：同 `Idempotency-Key` + 同请求体回放已存储结果（创建重放 201、撤销重放 200，含已撤销后，优先已存结果而非 409）；同 key 不同体 409 `IDEMPOTENCY_CONFLICT`；已撤销后新 key 再撤销 409 `BREAK_GLASS_ENTITLEMENT_ALREADY_REVOKED`。
- 创建/撤销不新增 v1.5 `AuditEvent` 类型；`approved_by`/`reason`/时间戳/撤销信息存于 entitlement 对象，CA 内部管理审计不写入 v1.5 `AuditEvent`。

### 3.5 IP 校准与有效公网 IP

客户端声明的 IP、CA 观测的传输源 IP 不能互相覆盖后只留一个。审计应保留：

| 字段 | 类型 | 说明 |
|---|---|---|
| `Declared_Initiator_IP` | `IpAddress` | 客户端声明的 Initiator IP |
| `Declared_TransportHop_IP` | `IpAddress` | 客户端声明的 TransportHop IP（仅跳板） |
| `Observed_Source_IP` | `IpAddress` | CA/可信代理实际看到的传输源 IP |
| `Effective_Public_IP` | `IpAddress` | 审计最终采用的公网 IP |
| `IP_Resolution` | enum | `MATCH` / `OBSERVED_PUBLIC_OVER_PRIVATE` / `DECLARED_PUBLIC_OVER_OBSERVED_PRIVATE` / `VPN_EGRESS_RESOLVED` / `AMBIGUOUS` / `DECLARED_ONLY` |
| `Declared_IP_Class` | enum | `PRIVATE` / `PUBLIC` / `VPN` / `UNKNOWN` |
| `Observed_IP_Class` | enum | `PRIVATE` / `PUBLIC` / `VPN` / `UNKNOWN` |

判定顺序（对同一个端点）：

1. 声明私网、观测公网 → `Effective_Public_IP = Observed_Source_IP`，`OBSERVED_PUBLIC_OVER_PRIVATE`。
2. 声明公网、观测私网 → `Effective_Public_IP = Declared_IP`，`DECLARED_PUBLIC_OVER_OBSERVED_PRIVATE`。
3. 两者都是公网且相同 → `MATCH`。
4. 两者都是公网但不同：
   - 按已知 VPN 出口网段、ASN、代理元数据进行 VPN 分类；
   - 若一方是 VPN 出口，另一方是真公网，采用真公网，`VPN_EGRESS_RESOLVED`；
   - 若无法判断，保留两个值，`AMBIGUOUS`，标记 `SOURCE_IP_MISMATCH` + `IP_AMBIGUOUS`，提高风险等级；
   - 默认倾向：若服务器观测值被识别为 VPN，则采用客户端声明的公网 IP。
5. `VIA_TRANSPORT_HOP` 只对 TransportHop 端点应用该规则；服务器观测源 IP 校准 `TransportHop_IP`，不要把它与 Windows 的 `Initiator_IP` 直接比较。
6. 审计同时保留声明值、观测值、有效值和判定原因；`Effective_Public_IP` 不得覆盖原始字段。
