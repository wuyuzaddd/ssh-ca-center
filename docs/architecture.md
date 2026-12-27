# 企业级 SSH 短时效证书与审计架构

> 以独立 KMS/HSM 为信任根，实现“私钥不出硬件、审批面向人工、公钥自动收敛”的零信任 SSH 访问控制。
>
> 本文既是架构说明，也是接口契约的入口。接口定义、JSON Schema、数据字典与数据模型代码见文末[文件地图](#10-文件地图)。

---

## 0. v1 已锁定决策

| 主题 | 决策 |
|---|---|
| 跳板模型 | Windows/GUI 持有临时私钥，跳板 A 只做 OpenSSH `ProxyJump`/TCP 转发，正名为 `TransportHop`；证书申请由 GUI 发起 |
| CA 代码路线 | 在 `ssh-cert-authority` 仓库新增 `/v1` 服务，复用 signer/证书编码；**不保留旧 `/cert/requests` 兼容层**（项目无旧用户） |
| 桌面客户端 | 在 `wuyuzaddd/bwssh` fork 上开发；Windows C# WinUI3，Linux C# Avalonia 薄 UI + Go daemon；保留 Bitwarden 非 CA 模式，CA 访问使用临时密钥 |
| 平台范围 | v1：Windows GUI、Linux GUI、Linux headless；Android 完整 SSH 客户端后置 |
| 身份模型 | `Subject`（人/工作负载）与 `Initiator`（设备）分离；Subject 来自 IdP，服务账号绑定 owner；Windows Hello 只是本地认证器 |
| 审批能力 | 只有 GUI 客户端可审批；默认自己批自己；headless 通过 `Approver_Device_UUID` 路由到 GUI；15s 无响应可按策略向同 Subject 其他 GUI 开放 |
| 审批人数 | `required_approvals` 可配 0/1/2，默认 1；双人要求两个不同的人且至少一人非发起人；单设备模式只允许 1 人审批 |
| 审批设备生命周期 | 默认审批设备可永久；变更需再认证；60 天无审批或 30 天无心跳自动撤销审批能力 |
| 本地免审批 | `LocalGrant` 作用域为设备+进程+目标+Principal+公钥指纹，1–1440 分钟，默认 15，最大 24h，锁屏/退出/重启清除；启用 auto-sign 需二次确认 + 再认证，解锁/恢复再认证（不要求每次签发再认证） |
| 离线能力 | 离线不得签发新证书；仅可使用未过期证书；BreakGlass 使用预签发缓存证书（专用密钥，推荐客户端/策略默认 24h、policy cap 默认 24h 最大 7d、最多 5 目标） |
| BreakGlass 授权 | 管理员人工批准的限时 `BreakGlassEntitlement`（窗口 ≤15d）；有效 entitlement + 在线 CA + `break_glass_allowed` 下首次签发与 6h 续期不再逐次人工审批；`required_approvals` 不阻塞缓存证书；撤销进 KRL，过期停续期（ADR 0001） |
| Emergency CA | 不进入 v1.5/v1，无端点；产品 v1.1 里程碑（非契约版本号）可选后续，未来启用需单独契约/tag：仅在缓存过期/未覆盖时启用；离线 HSM/智能卡 + Shamir k-of-n + 双人物理授权，TTL ≤ 15 分钟 |
| 时间参数 | 证书默认 5 分钟、最大 1 小时（以 Schema 为准）；审批窗口 2 分钟；可策略覆盖 |
| 策略 | `PolicyProvider` 接口；内置 YAML 默认，OPA 可选运行时，IdP/CMDB 提供属性；失败 fail-closed |
| 签名后端 | 开发用文件/ssh-agent；生产首选 OpenBao Transit；保留 GCP KMS；PKCS#11 后续 |
| 审计 | CA 为授权/签发及 LocalGrant/auto-sign 审批审计的唯一事实源，客户端不写 approval/grant 事件；目标机 sshd 记录真实连接；桌面审计批量上传；默认本地 30 天、CA 热存 1 年、WORM 7 年 |
| 推送 | v1 轮询 + 25s 长轮询；WebSocket/SSE 和本地 relay 后续（见 TODO） |
| 设备注册 | `POST /v1/devices/enroll`：MDM/CMDB 一次性 token + CSR；CA 决定 `approval_capable`；`POST /v1/devices/{uuid}/revoke` 联动审批权、证书、KRL、缓存 |
| 审计上传 | `POST /v1/audit/events`：设备签名、批量 ≤500、幂等、本地缓冲 7 天；CA 只写 WORM，不提供查询 |
| KRL/轮换 | 吊销由管理 CLI/API 或签名 MDM webhook 触发；KRL 每 5 分钟刷新；CA key 轮换由管理员 CLI 按四阶段执行；bundle v1 仅依赖 mTLS，根签名后续 |
| 撤销联动 | 设备撤销同时撤审批能力、令牌/mTLS、KRL 序列号、BreakGlass 缓存并通知 GUI |
| 缓存续期 | 预签发缓存证书由人工批准的限时 BreakGlass entitlement 覆盖审批（非逐次续期审批）；在线每 6h 续期，每 24h 再认证；entitlement 撤销进 KRL，过期停续期 |
| 应急/高保障 | 设备密钥签名审批为默认；WebAuthn 作为高保障可选；A 侧转发取证 agent 后续 |

### 0.1 连接与密钥归属（Q1=A）

```text
Windows/Linux GUI (Subject=alice, Initiator=Windows)
  │ 生成临时密钥，向 CA 申请 Target=B 的证书
  │ 私钥/证书只在本机 agent
  │ ssh -J A B（ProxyJump）
  ▼
TransportHop A（只转发 TCP，不持有 B 的证书）
  ▼
Target B sshd（只信任 CA 公钥）
```

`TransportHop_*` 是 Windows 侧声明值，v1 由 A 的 sshd 日志后关联，`attestation_verified=false`；后续可部署 A 侧 agent 升级为签名转发事件。

---

## 1. 总体架构与组件职责

系统由五个核心组件构成，职责严格分离。

```text
                     ┌──────────────────────────────┐
                     │      独立 KMS / HSM          │
                     │  CA 私钥不可导出，仅暴露受控  │
                     │  签名接口                    │
                     └──────────────▲───────────────┘
                                    │ 签名请求（gcpkms:// / OpenBao Transit / Cosmian…）
┌───────────────────────────────────┴───────────────────────────────────┐
│                    CA 签发编排服务（ssh-cert-authority）               │
│  接收请求 → 校验策略 → 记录审计事件 → 调用 KMS 签名 → 下发证书          │
│  不持有 CA 私钥；不做 UI 交互；required_approvals 可配 0/1/2             │
└───────▲───────────────────────▲───────────────────────▲───────────────┘
        │ 1. 提交公钥/元数据     │ 2. 轮询证书            │ 3. 拉取受信 CA 公钥
        │                       │                       │ 4. 更新本机信任链
┌───────┴──────────────┐  ┌─────┴────────────────┐  ┌───┴──────────────────┐
│ Linux 无头 CLI       │  │ 全量 Linux CLI       │  │ Windows/Linux GUI    │
│ (DIRECT/systemd)     │  │ (systemd timer)      │  │ (bwssh fork)         │
│ 生成临时密钥、打包   │  │ 定期拉取公钥、校验   │  │ 临时密钥 + Agent     │
│ 审计元数据并提交     │  │ 并安全重载 sshd      │  │ Toast 审批 + Hello   │
└───────┬──────────────┘  └──────────────────────┘  └──────────────────────┘
        │ 发起 SSH（携带短时效证书）
        ▼
┌───────────────────────────────────────────────────────────────────────┐
│                           目标主机 sshd                              │
│  仅信任本机收敛的 CA 公钥；校验签名、有效期、Principal 与 KRL         │
└───────────────────────────────────────────────────────────────────────┘
```

| 组件 | 语言/形态 | 职责 | 明确不做 |
|---|---|---|---|
| KMS/HSM | 外部服务 | 持有 CA 私钥、执行签名 | 不暴露私钥；不做审批 |
| `ssh-cert-authority` | Go 服务 | 状态机、策略校验、审计落盘、调用 KMS、证书下发、公钥目录 | 不持有 CA 私钥；不做 UI；不直接改目标机 |
| Linux 无头 CLI | Go + systemd | 处理 DIRECT 申请、轮询、信任同步；无审批 UI | 不持久化私钥；不代替人审批 |
| 全量无头 CLI | Go/Bash + systemd timer | 拉取 CA 公钥与 KRL、原子更新 trust 文件、校验并 reload sshd | 不以 root 身份处理网络请求 |
| 桌面 GUI（bwssh fork） | C#/.NET 10（Windows）、C# Avalonia（Linux GUI，薄 UI） | 生成临时密钥、申请/轮询、Toast 审批、Windows Hello、本地授权记忆、审计上传 | 不接触 CA 私钥；不改变证书 TTL |
| 目标主机 sshd | OpenSSH | 验证 CA 签名、短时效、Principal、KRL | 不存储任何客户端公钥 |

---

## 2. 密钥归属与威胁模型边界

| 资产 | 存放位置 | 生命周期 | 被攻破的影响 |
|---|---|---|---|
| CA 私钥 | 仅 KMS/HSM，不可导出 | 长期，按轮换周期 | 攻击者也只能在 KMS 策略允许范围内请求签名 |
| 发起方临时私钥 | 无头 CLI 内存/`tmpfs`；Windows 本地内存/临时目录 | 单次连接，连接结束即销毁 | 仅影响该次会话；私钥从不上网 |
| CA 公钥 | 每台目标机 `/etc/ssh/trusted_user_ca_keys` | 跟随轮换状态机 | 可导致信任链错误，需原子更新与回滚 |
| 设备 UUID | CA 设备注册表 / 审计流水 | 设备生命周期 | 用于设备认证、审批路由与审计；不影响证书密码学主体 |
| 审批端凭据 | Windows Hello / TPM / 企业 IdP | 短会话 | 可触发审批请求，但无法伪造 CA 签名 |

关键边界：

- **`ssh-cert-authority` 被攻破 ≠ CA 沦陷。** 服务只能调用受限的 KMS 签名接口，无法导出私钥。
- **`bwssh` 被攻破 ≠ CA 沦陷。** 攻击者最多触发审批请求；没有人工批准与 KMS 签名，拿不到证书。
- **目标机不信任客户端公钥。** 只信任 CA 公钥，客户端身份由证书中的 Principal 与 CA 签名共同证明。
- **设备 UUID 不进入证书主体。** 证书 `principals` 只允许目标账号名；UUID、Hostname、IP 作为设备认证、审批路由与审计元数据使用（见 §6.2），但绝不写入 Principal/KeyID/Comment。

---

## 3. 身份、审计与两种连接场景

### 3.1 设备身份

所有节点在 CMDB/MDM 中预置全局唯一 `device_uuid`（UUIDv4），并绑定主机名。设备身份通过注册流程下发到本机配置；设备 UUID：

- **只用于 API 元数据与审计关联**；
- **绝不写入** 证书 Principal、证书 KeyID、证书 Comment 或 authorized_keys 条目；
- 在服务端与 mTLS 客户端证书 / 设备令牌 claim 绑定，防止客户端随意伪造。

### 3.2 审计字段（规范名）

审计事件必须包含以下字段（大小写即规范名，API 的 `audit` 对象直接使用这些键）：

| 字段 | 说明 |
|---|---|
| `RequestID` | CA 生成的申请单 ID，同时作为证书 KeyID 的来源 |
| `Subject_UUID` | 人/工作负载的稳定身份，不是设备 UUID |
| `Subject_Account` | UPN、sAMAccountName 或服务账号名 |
| `Subject_Type` | `HUMAN` / `SERVICE` |
| `Approver_Device_UUID` | 指定/实际接收审批的 GUI 设备 |
| `Initiator_UUID` | 实际提交申请的设备 UUID |
| `Initiator_Hostname` | 发起方主机名 |
| `Initiator_IP` | 发起方 IP |
| `Target_UUID` | 目标设备 UUID |
| `Target_Hostname` | 目标主机名 |
| `Target_IP` | 目标 IP |
| `App_Context` | 应用上下文，如 `vscode` / `cmd` / `powershell` / `wsl` / `ssh` |
| `TransportHop_UUID` | 跳板/转发主机 UUID（仅跳板场景） |
| `TransportHop_Hostname` | 跳板主机名（仅跳板场景） |
| `TransportHop_IP` | 跳板 IP（仅跳板场景） |

扩展字段包括 `ConnectionMode`、`App_Context_Source`、`TransportHop_Session_ID`、`Initiator_Platform` 等，详见[数据字典](data-dictionary.md#3-审计上下文-auditcontext)。

审批路由（routing/eligibility）拒绝使用独立审计事件 `APPROVAL_ROUTING_DENIED`，记录已经认证的审批人尝试决策但设备/Subject、fallback 或第二审批人路由不被允许的情况。该事件**不是**一次审批决策：它不改变申请状态（仍为 `PENDING`），不复用 `APPROVAL_DENIED`，也不使用 `ApprovedAt`/`Decision_Reason`；尝试时间写入 `AttemptedAt`，拒绝原因写入稳定机器码 `Routing_Denial_Reason`，prose 仅进服务日志。发射范围仅限 decide-time 每次 attempt 一条；pending list 静默过滤，不发事件、不写 routing-denial 日志，避免逐行 hash-chain 增长与请求枚举；单条 detail 只写日志。字段见[数据字典 §4](data-dictionary.md#4-审计事件-auditevent)。

**CA 是 LocalGrant / auto-sign 审批审计的唯一事实源**：客户端不再产生 approval/grant 审计事件，只提交签名后的 `LocalGrant`；CA 在 `AuditEvent` 中使用 `Grant_ID`、`Grant_Type=LOCAL_GRANT`、`Local_Grant_Status`、`Auto_Sign` 等扁平可选字段记录验证结果（`VERIFIED` 或 `REJECTED:<REASON>`）。设备注册/撤销/审批能力撤销属于独立的 `DeviceLifecycleEvent` 事件流，不写入证书 `AuditEvent`。

### 3.3 两种连接场景

| 场景 | ConnectionMode | Initiator | TransportHop | Target | App_Context |
|---|---|---|---|---|---|
| 无头 A 直连 B | `DIRECT` | A（UUID/主机名/IP） | 无 | B | `ssh` 或调用工具名 |
| Windows 经无头 A 跳板到 B | `VIA_TRANSPORT_HOP` | Windows 设备 | A（UUID/主机名/IP） | B | `vscode` / `cmd` / … |
| 跳板场景降级（拿不到应用名） | `VIA_TRANSPORT_HOP` | Windows 设备 | A | B | `unknown`，`App_Context_Source=UNAVAILABLE` |

- **v1 方案**：Windows GUI 自己生成临时密钥、提交申请并声明 `Initiator=Windows`、`TransportHop=A`；A 只做 TCP 转发，不生成证书。GUI 通过进程链确定 `App_Context`。
- **降级方案**：若 GUI 无法确定应用名，`App_Context=unknown`、`App_Context_Source=UNAVAILABLE`，并打上 `APP_CONTEXT_UNAVAILABLE` 风险标记，审计仍可定位到“Windows IP(经 A IP) → B”。
- `TransportHop_*` 在 v1 是声明值，需与 A 的 sshd 日志后关联；A 侧 agent 作为后续增强。
- 任何场景都要求 `Initiator_UUID`、`TransportHop_UUID`、`Target_UUID` 两两不同；`DIRECT` 模式禁止出现 `TransportHop_*` 字段。

---

## 4. 核心流程

### 4.1 证书签发与连接

```text
GUI/CLI                  CA Service                    Approver GUI          KMS
 │  生成临时密钥            │                             │                    │
 │──POST /certificates───▶│  校验策略/绑定设备             │                    │
 │◀─202 Pending───────────│  RequestID + 审计事件         │                    │
 │                        │──待审批路由──────────────────▶│ Toast + Hello      │
 │                        │◀─POST decision(APPROVE)──────│                    │
 │                        │  校验 revision/审批签名         │                    │
 │                        │──签名请求───────────────────────────────────────▶│
 │                        │◀─────────────────────────── 签名 ───────────────│
 │                        │  证书落库 + ISSUED            │                    │
 │──GET /certificates/id─▶│                             │                    │
 │◀─200 certificate───────│                             │                    │
 │  使用证书连接目标 B     │                             │                    │
 ▼                                                                          ▼
```

状态机（申请单）：

```text
PENDING ──approve──▶ APPROVED ──sign ok──▶ ISSUED
   │                     │
   │                     └──sign fail──▶ FAILED
   ├──deny──────────────▶ DENIED
   ├──deadline───────────▶ EXPIRED
   └──cancel─────────────▶ CANCELLED
```

- 轮询是**短轮询/可选长轮询**：`wait_seconds` 可减少请求频率；服务端返回 `retry_after_seconds`。
- 审批端使用 `revision` 做乐观并发控制，避免过期页面重复决策。
- 审批接口只负责“记录人类决策并触签发”，证书实际可用状态以轮询结果为准。

### 4.2 CA 公钥同步收敛（Systemd 双服务）

1. `ssh-ca-sync.timer` 周期唤醒全量 CLI（带抖动）。
2. **普通权限服务**：拉取 `/v1/ca/public-keys` 与 KRL，计算差异，把候选文件写入临时目录。
3. **高权限 helper（独立 root systemd 单元）**：校验 OpenSSH 公钥格式与指纹 → 原子替换 `/etc/ssh/trusted_user_ca_keys` → 执行 `sshd -t` → `systemctl reload sshd`；失败自动回滚。
4. 任何时刻不得移除最后一个 `ACTIVE` CA 公钥；`REVOKED` 必须立即移除；`DEPRECATED` 保留至宽限期结束。
5. 请求与签名走普通权限；root 只处理“文件替换 + 校验 + reload”，避免网络面提权。

### 4.3 吊销（KRL）

短时效证书不能替代吊销。设备失窃、私钥泄露等场景由 CA 生成 OpenSSH KRL，全量 CLI 同步并通过同一高权限 helper 更新 `/etc/ssh/revoked_keys`，`sshd` 重载后立即拒绝已吊销序列号。KRL 接口见 §5。

### 4.4 审批路由、本地授权与单设备模式

- **Subject vs Initiator**：`Subject_UUID` 是人/工作负载；`Initiator_UUID` 是实际提交申请的设备。Windows Hello 不是 Subject 来源，只作为本地认证器。
- **审批能力**：只有 `WINDOWS_GUI` / `LINUX_GUI` / `ANDROID_GUI` 且 `approval_capable=true` 的设备能审批；Linux headless 只能发起和轮询。
- **路由**：GUI 默认自己批自己；headless 必须带 `Approver_Device_UUID`，或由策略解析默认 GUI。指定设备 15 秒未处理，可按策略向同 Subject 的其他 GUI 开放。
- **设备生命周期**：默认审批设备可永久，但变更需再认证；60 天无审批或 30 天无心跳自动撤销审批能力，需 CA 管理员或另一台 GUI 重新指定。
- **本地授权**：`LocalGrant` 作用域为设备+进程实例+Target+Principal+公钥指纹，1–1440 分钟可配，默认 15，最大 24h；锁屏/退出/重启即失效。启用 auto-sign 需显式二次确认并再认证，解锁/恢复再认证，不要求每次签发再认证。v1 的进程实例由 GUI 本地强制，CA 只验签、不比较请求侧进程；强进程绑定（OS/TPM attestation）列入 v2。自动签发模式是它的预设，不改变证书 TTL。零审批 auto-sign 由 CA 写入 `APPROVAL_GRANTED` 审计：`Approval_Method=LOCAL_GRANT`、请求 Subject/设备、`ApprovedAt`、`Auto_Sign=true`、`Grant_ID`、`Grant_Type=LOCAL_GRANT`、`Local_Grant_Status=VERIFIED`；拒绝的 grant 写 `ISSUANCE_FAILED` + `REJECTED:<REASON>`。客户端是审批/授权审计的消费者而非产生者，也不得发送 `LOCAL_GRANT` 审批枚举值。CA 验签器强制 `0 < expires_at - issued_at <= 24h`（CA 实现跟进）。
- **审批人数**：`required_approvals` 0/1/2，默认 1；双人要求两个不同 Subject 且至少一人非发起人。`SINGLE_DEVICE` 模式只允许 1 人审批，并在审计中标记例外。

### 4.5 离线与 BreakGlass

- 离线只允许使用**已签发且未过期**的证书；不得签发新证书，也不得用本地 grant 绕过 CA 在线要求。
- 桌面端可缓存 IdP 密码的 Argon2id 验证器最多 8 小时，仅用于本地解锁/激活，不用于签发。
- **Entitlement 批准模型**：`BreakGlassEntitlement` 即管理员人工批准的限时应急授权，绑定 `subject_uuid`、1–5 个 `target_uuids`、单证书 `ttl_seconds`（300–604800）、有效期窗口（`not_before < not_after` 且 ≤15d/1296000s）、`approved_by`、`reason`。状态 `SCHEDULED/ACTIVE/EXPIRED/REVOKED` 由当前时间与 `revoked_at` 推导（撤销优先）。有效 entitlement + 在线 CA + 策略 `break_glass_allowed=true` 时，缓存证书首次签发与 6h 续期不再逐次人工审批，`required_approvals` 不阻塞缓存证书；权衡见 [ADR 0001](adr/0001-break-glass-entitlement-approval.md)。
- **管理 API**：`POST /v1/break-glass/entitlements`（创建）、`GET /v1/break-glass/entitlements/{entitlement_id}`（设备 Subject 自读或管理员读）、`POST /v1/break-glass/entitlements/{entitlement_id}/revoke`（撤销）。创建/撤销为 `mtls+adminToken` + `Idempotency-Key`；撤销不新增 `AuditEvent` 类型，`approved_by`/`reason`/撤销信息保存在 entitlement 对象，CA 内部管理审计不写入 v1.5 `AuditEvent`。幂等：同 key+同体回放已存结果（含撤销后），同 key 不同体 409，已撤销后新 key 再撤销 409。
- **缓存证书生命周期**：专用应急密钥存 OS Keystore/TPM/Keychain；`ttl_seconds` 必填，推荐客户端默认 `86400`，CA policy `break_glass_ttl_cap_seconds` 默认 `86400`（最大 604800），且证书 `not_after <= entitlement.not_after`；最多 5 个 Target；禁端口/agent/X11 转发；`IssuedCertificate` 在 `BREAK_GLASS_CACHE` 时必须携带 `break_glass_entitlement_id`（`STANDARD`/缺省禁止）。续期复用 `POST /v1/certificates`，无独立续期端点/`replaces_request_id`；entitlement 撤销把未过期缓存证书序列号加入 KRL；entitlement 过期停止续期（证书按 `not_after` 自然失效）；设备撤销沿用 `clear_break_glass_cache`。
- **离线激活审计**：本地再认证 + reason + 显式确认后使用缓存证书，并在本地产生**单个** `EventType=BREAK_GLASS_ACTIVATION` 审计事件（`Activation_Result=SUCCEEDED|FAILED`、`Activation_Mode=OFFLINE`、`Request_Origin=BREAK_GLASS`、`Cached_Certificate_Serial`、`Reauth_Method` 非 `LOCAL_GRANT` 等）；失败事件必填 `Failure_Reason`；禁止 `Certificate_Serial`。批次由设备签名覆盖，不要求逐事件签名；`EventTime` 可历史，CA 校验 `EventTime <= RecordedAt <= batch.sent_at`，违规按事件 `VALIDATION_FAILED` 拒绝。恢复联网后补传审计；客户端不产生 approval/grant 审计。
- **Emergency CA 延后**：不进入 v1.5/v1，不提供任何端点；仅在 `TODO.md` 记录为产品 v1.1 里程碑（非契约版本号）可选后续，未来启用需单独契约/tag（离线 HSM/智能卡、Shamir k-of-n、双人物理授权、仅缓存过期/未覆盖目标时启用、TTL ≤ 15 分钟）。

---

## 5. 接口契约总览

完整定义：[`api/openapi.yaml`](../api/openapi.yaml)（OpenAPI 3.1.0，Schema 与 JSON Schema 2020-12 对齐）。

| # | Method | Path | 用途 | 认证 |
|---|---|---|---|---|
| 1 | `POST` | `/v1/certificates` | 提交证书申请（公钥、TTL、Principal、审计元数据） | `deviceToken` + mTLS |
| 2 | `GET` | `/v1/certificates/{request_id}` | CLI 轮询审批/签发状态并取回证书 | `deviceToken` + mTLS |
| 3 | `GET` | `/v1/approvals/pending` | Windows 拉取待审批列表 | `approverToken` + mTLS |
| 3a | `GET` | `/v1/approvals/{request_id}` | Windows 查看单条申请详情 | `approverToken` + mTLS |
| 3b | `POST` | `/v1/approvals/{request_id}/decision` | 下发批准/拒绝（含 Windows Hello 断言） | `approverToken` + mTLS |
| 4 | `GET` | `/v1/ca/public-keys` | 全量拉取受信 CA 公钥及状态 | `deviceToken` + mTLS |
| 5 | `GET` | `/v1/revocations/krl` | 拉取 OpenSSH KRL（支撑吊销闭环） | `deviceToken` + mTLS |
| 6 | `POST` | `/v1/devices/enroll` | 一次性 token 注册设备、签发 mTLS 证书与 device token | `enrollmentToken` |
| 6a | `GET` | `/v1/devices/{device_uuid}` | 查询设备状态（自查询或管理查询） | `deviceToken` 或 `adminToken` + mTLS |
| 6b | `GET` | `/v1/devices/{device_uuid}/events` | 查询设备生命周期事件流（游标分页） | `deviceToken` 或 `adminToken` + mTLS |
| 7 | `POST` | `/v1/devices/{device_uuid}/revoke` | 撤销设备、审批能力、未过期证书与 BreakGlass 缓存 | `adminToken` + mTLS |
| 8 | `POST` | `/v1/audit/events` | 设备批量上传审计事件，CA 落 WORM | `deviceToken` + mTLS |
| 9 | `POST` | `/v1/break-glass/entitlements` | 创建人工批准的限时 BreakGlass entitlement | `adminToken` + mTLS |
| 9a | `GET` | `/v1/break-glass/entitlements/{entitlement_id}` | 查询 entitlement（设备 Subject 自读或管理员读） | `deviceToken` 或 `adminToken` + mTLS |
| 9b | `POST` | `/v1/break-glass/entitlements/{entitlement_id}/revoke` | 撤销 entitlement 并将其未过期缓存证书加入 KRL | `adminToken` + mTLS |

通用约定：

- **基础路径** `/v1`，仅 HTTPS；生产环境通过反向代理暴露。
- **认证**：所有已注册客户端接口运行在 HTTPS + mTLS 之上；唯一首次注册例外是 `POST /v1/devices/enroll`（HTTPS + 一次性 enrollment token，预置证书时可同时要求 mTLS）。CLI 使用设备令牌（`device_uuid` 与 mTLS 证书指纹绑定），Windows 使用短时审批令牌（`amr` 含 Windows Hello、`auth_time`）；`adminToken` 强制同时通过 mTLS；服务端将令牌主体与请求中的审计 UUID 交叉校验。token 最少 claims/过期/重放、非浏览器无 CSRF、私钥不落盘、日志脱敏与 fail-closed 见 [`security-baseline.md`](security-baseline.md)。
- **幂等**：写操作 `POST` 接口（含 BreakGlass entitlement 创建/撤销）要求 `Idempotency-Key`；同 key 同体重放返回首次结果，同 key 不同体返回 409。
- **错误**：RFC 9457 `application/problem+json`，附带稳定 `code` 与 `request_id`。
- **时间**：全部 RFC 3339 UTC；所有节点强制 NTP。
- **轮询**：支持 `ETag` / `If-None-Match`，以及 `wait_seconds` 长轮询（上限 25s）。
- **分页**：游标分页，`limit` + `cursor`，响应含 `next_cursor`。

### 5.1 证书申请：`POST /v1/certificates`

请求体核心：

```json
{
  "public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... alice@host",
  "public_key_fingerprint_sha256": "SHA256:...",
  "certificate_purpose": "STANDARD",
  "ttl_seconds": 300,
  "principals": ["alice"],
  "audit": {
    "ConnectionMode": "VIA_TRANSPORT_HOP",
    "Subject_UUID": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
    "Subject_Account": "alice@corp.example.com",
    "Subject_Type": "HUMAN",
    "Approver_Device_UUID": "0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b",
    "Initiator_UUID": "0f1e2d3c-...",
    "Initiator_Hostname": "WIN-ALICE-01",
    "Initiator_IP": "10.10.20.15",
    "Initiator_Platform": "WINDOWS",
    "Target_UUID": "9a8b7c6d-...",
    "Target_Hostname": "prod-db-01",
    "Target_IP": "10.0.30.8",
    "App_Context": "vscode",
    "App_Context_Source": "DECLARED",
    "TransportHop_UUID": "1a2b3c4d-...",
    "TransportHop_Hostname": "bastion-a",
    "TransportHop_IP": "10.0.40.5",
    "TransportHop_Session_ID": "bw-7f3a..."
  },
  "certificate_options": {
    "permit_pty": true,
    "permit_port_forwarding": false,
    "permit_agent_forwarding": false,
    "source_address": ["10.0.0.0/8"]
  },
  "attestation": {
    "signer": "WINDOWS_AGENT",
    "signature": "base64...",
    "signed_at": "2026-12-09T08:00:00Z",
    "nonce": "b64...",
    "payload_sha256": "..."
  }
}
```

响应 `202 Accepted`：

```json
{
  "request_id": "6f9619ff-8b86-4c8f-a3f5-2b7c1e9d0123",
  "status": "PENDING",
  "revision": 0,
  "created_at": "2026-12-09T08:00:01Z",
  "expires_at": "2026-12-09T08:02:01Z",
  "poll_after_seconds": 1,
  "poll_url": "/v1/certificates/6f9619ff-8b86-4c8f-a3f5-2b7c1e9d0123"
}
```

服务端规则（非路由实现）：

- `ttl_seconds` 由策略裁剪，标准证书最大 3600s（以 Schema 为准），默认 300s；证书 `not_before = now - 30s` 以吸收时钟偏移。
- `certificate_purpose=BREAK_GLASS_CACHE` 时 `ttl_seconds` 300–604800s（推荐客户端默认 86400，CA policy `break_glass_ttl_cap_seconds` 默认 86400、最大 604800），必须提供有效 `ACTIVE` entitlement 且匹配 Subject/Target/TTL/窗口与策略 `break_glass_allowed`；`required_approvals` 不阻塞缓存证书，证书 `not_after <= entitlement.not_after`。
- `principals` 只接受账号名，**禁止 UUID**；服务端额外做“非 UUID / 非空 / 无逗号换行”校验。
- `RequestID` 由服务端生成，作为证书 KeyID 的命名空间，例如 `sshca:<request_id>`。
- 审计批次签名覆盖 RFC 8785 canonical bytes（`batch_id/device_uuid/sent_at/events`，排除 `signature`），不是 hex `batch_hash`；设备密钥由认证设备记录提供。
- `audit` 为不可信输入：`Initiator_IP`/`TransportHop_IP` 在直连/跳板场景分别以服务端观测源 IP 校准；跨主机字段依赖 `attestation` 与设备令牌。
- 私钥永不进入请求体；schema 明确拒绝多行与私钥标记。

### 5.2 轮询：`GET /v1/certificates/{request_id}`

状态为 `PENDING` / `APPROVED` 时返回 `certificate: null` 与 `retry_after_seconds`；`ISSUED` 时返回 OpenSSH 用户证书：

```json
{
  "request_id": "6f9619ff-8b86-4c8f-a3f5-2b7c1e9d0123",
  "status": "ISSUED",
  "revision": 3,
  "created_at": "2026-12-09T08:00:01Z",
  "updated_at": "2026-12-09T08:00:14Z",
  "expires_at": "2026-12-09T08:02:01Z",
  "certificate": {
    "certificate": "ssh-ed25519-cert-v01@openssh.com AAAAI...",
    "ca_key_id": "ca-2026-01",
    "serial": "1844674407370955161",
    "key_id": "sshca:6f9619ff-8b86-4c8f-a3f5-2b7c1e9d0123",
    "principals": ["alice"],
    "valid_after": "2026-12-09T07:59:44Z",
    "valid_before": "2026-12-09T08:05:14Z",
    "fingerprint_sha256": "SHA256:...",
    "certificate_type": "user",
    "issued_at": "2026-12-09T08:00:14Z"
  }
}
```

- 只有 `ISSUED` 才携带证书；终态 `DENIED` / `EXPIRED` / `CANCELLED` / `FAILED` 不再变化。
- 轮询方应在 `expires_at` 后停止；服务端可返回 `410 Gone`（已被清理）。

### 5.3 审批：列表 / 详情 / 决策

`GET /v1/approvals/pending` 支持按 `target_uuid`、`app_context`、`connection_mode`、`risk_level` 过滤，返回给 Windows UI 所需的只读快照（不包含私钥，不包含完整公钥，仅指纹）：

```json
{
  "items": [
    {
      "request_id": "6f9619ff-8b86-4c8f-a3f5-2b7c1e9d0123",
      "revision": 1,
      "status": "PENDING",
      "created_at": "2026-12-09T08:00:01Z",
      "expires_at": "2026-12-09T08:02:01Z",
      "requested_ttl_seconds": 300,
      "certificate_purpose": "STANDARD",
      "connection_mode": "VIA_TRANSPORT_HOP",
      "subject": {
        "subject_uuid": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
        "subject_account": "alice@corp.example.com",
        "subject_type": "HUMAN",
        "display_name": "Alice",
        "owner_subject_uuid": null
      },
      "approver_device_uuid": "0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b",
      "approval_fallback_at": "2026-12-09T08:00:16Z",
      "initiator": {
        "device_uuid": "0f1e2d3c-...",
        "hostname": "WIN-ALICE-01",
        "ip": "10.10.20.15",
        "platform": "WINDOWS"
      },
      "target": {
        "device_uuid": "9a8b7c6d-...",
        "hostname": "prod-db-01",
        "ip": "10.0.30.8"
      },
      "transport_hop": {
        "device_uuid": "1a2b3c4d-...",
        "hostname": "bastion-a",
        "ip": "10.0.40.5"
      },
      "app_context": "vscode",
      "app_context_source": "DECLARED",
      "principals": ["alice"],
      "public_key": {
        "algorithm": "ssh-ed25519",
        "fingerprint_sha256": "SHA256:..."
      },
      "risk": {
        "level": "LOW",
        "flags": []
      },
      "attestation_verified": true
    }
  ],
  "next_cursor": null,
  "server_time": "2026-12-09T08:00:05Z",
  "poll_after_seconds": 2
}
```

`POST /v1/approvals/{request_id}/decision`：

```json
{
  "decision": "APPROVE",
  "expected_revision": 1,
  "reason": "变更单 CHG-20261209-001",
  "approver": {
    "account": "CORP\\alice",
    "device_uuid": "0f1e2d3c-...",
    "hostname": "WIN-ALICE-01",
    "ip": "10.10.20.15",
    "auth_method": "WINDOWS_HELLO",
    "authenticated_at": "2026-12-09T08:00:09Z",
    "assertion": "base64-signed-assertion..."
  },
  "remembered_authorization": {
    "enabled": true,
    "scope": "APP_AND_TARGET",
    "ttl_seconds": 3600
  }
}
```

- `expected_revision` 不匹配返回 `409`，防止重复/过期审批。
- `approver.assertion` 的 canonical payload 为 `request_id + "\n" + decimal(expected_revision) + "\n" + decision`（UTF-8，无结尾换行）；`assertion` 是设备密钥对 payload 的分离签名（标准 base64）。策略 `require_approval_assertion` 默认 `true`；关闭后允许省略断言，但已提供的断言仍必须验签通过。
- `remembered_authorization` **仅供审计记录**；“永久批准”只是 `bwssh` 本地授权记忆，绝不改变 CA 签发的证书 TTL，也不允许 CA 据此跳过策略。
- 批准后服务端触发签发；响应中的 `certificate_ready` 仅表示是否已同步完成。

### 5.4 CA 公钥收敛：`GET /v1/ca/public-keys`

```json
{
  "schema_version": "1.0",
  "bundle_version": 42,
  "generated_at": "2026-12-09T08:00:00Z",
  "refresh_after_seconds": 300,
  "keys": [
    {
      "key_id": "ca-2026-01",
      "algorithm": "ssh-ed25519",
      "public_key": "ssh-ed25519 AAAAC3Nza... ca-2026-01",
      "fingerprint_sha256": "SHA256:...",
      "status": "ACTIVE",
      "not_before": "2026-01-01T00:00:00Z",
      "not_after": null,
      "grace_period_ends_at": null,
      "deprecated_at": null,
      "revoked_at": null,
      "revocation_reason": null,
      "replaced_by_key_id": null
    },
    {
      "key_id": "ca-2025-12",
      "algorithm": "ssh-ed25519",
      "public_key": "ssh-ed25519 AAAAC3Nza... ca-2025-12",
      "fingerprint_sha256": "SHA256:...",
      "status": "DEPRECATED",
      "not_before": "2025-12-01T00:00:00Z",
      "not_after": null,
      "grace_period_ends_at": "2026-12-09T09:00:00Z",
      "deprecated_at": "2026-12-09T08:00:00Z",
      "revoked_at": null,
      "revocation_reason": null,
      "replaced_by_key_id": "ca-2026-01"
    }
  ],
  "revocation": {
    "krl_available": true,
    "krl_url": "/v1/revocations/krl",
    "krl_version": 7,
    "krl_generated_at": "2026-12-09T07:55:00Z",
    "krl_refresh_after_seconds": 300
  }
}
```

状态语义：

| status | 是否接受其签发的证书 | 是否允许新签发 | CLI 动作 |
|---|---|---|---|
| `ACTIVE` | 是 | 是 | 保留 |
| `DEPRECATED` | 是，直到 `grace_period_ends_at` | 否 | 保留至宽限期结束 |
| `REVOKED` | 否 | 否 | 立即移除并 reload，同时拉取 KRL |

CLI 收敛要求：按 `fingerprint_sha256` 去重；原子写入；保留至少一个 `ACTIVE`；`sshd -t` 通过后才 reload；失败回滚；响应支持 `ETag`/`304`，刷新带随机抖动。

### 5.5 KRL：`GET /v1/revocations/krl`

返回 `application/octet-stream`（OpenSSH KRL 二进制），响应头包含 `ETag`、`X-KRL-Version`、`X-KRL-Generated-At`；`304` 表示无需更新。KRL 用于紧急吊销，不能因“证书只有 5~60 分钟”而省略。

### 5.6 设备状态与生命周期事件：`GET /v1/devices/{device_uuid}` / `GET /v1/devices/{device_uuid}/events`

- 两个接口认证均为 `{mtls+deviceToken}` 或 `{mtls+adminToken}`；设备令牌只能查询自身设备（非自身返回 404），管理令牌可查询任意设备。
- 状态接口返回裸 `DeviceStatus`（`revision` 供乐观 UI；时间字段可空；审批空闲阈值默认 60 天、心跳阈值默认 30 天）；v1 不提供心跳写入接口。
- 事件接口返回独立于证书 `AuditEvent` 的 `DeviceLifecycleEventList`（`DEVICE_ENROLLED` / `DEVICE_REVOKED` / `APPROVAL_CAPABILITY_REVOKED`，严格可选 `Details`），newest first，`limit` 1–200 默认 50，`cursor` 分页；非法 `limit`/游标返回 400。
- 标准错误响应：`400/401/403/404/429/503`。字段定义见[数据字典 §13.4–§13.5](data-dictionary.md#134-设备状态-devicestatus)。

### 5.7 BreakGlass entitlement 与激活审计：`/v1/break-glass/entitlements`

- 三个端点：`POST /v1/break-glass/entitlements`（`adminToken`+mTLS，必填 `Idempotency-Key`，201 返回 `BreakGlassEntitlement`）、`GET /v1/break-glass/entitlements/{entitlement_id}`（`deviceToken` 且设备 Subject 匹配，或 `adminToken`，返回裸对象；未知/不匹配 404）、`POST .../revoke`（`adminToken`+mTLS，必填 `Idempotency-Key`，200 返回 `{entitlement, revoked_cache_certificates}`）。
- 路径参数 `entitlement_id` 为 1–128 字符、pattern `^[A-Za-z0-9._:-]+$`；标准错误 `400/401/403/404/409/422/429/503`。
- 新错误码：`BREAK_GLASS_ENTITLEMENT_NOT_FOUND`（404）、`BREAK_GLASS_ENTITLEMENT_ALREADY_REVOKED`（409）、`BREAK_GLASS_ENTITLEMENT_INVALID/EXPIRED/REVOKED`（422）、`BREAK_GLASS_TARGET_NOT_ALLOWED`（422）。创建字段/窗口/target/TTL 校验 400 `VALIDATION_FAILED`。
- 激活审计为单个 `EventType=BREAK_GLASS_ACTIVATION`（`Request_Origin=BREAK_GLASS`），不拆成功/失败两个事件；Schema 条件见[数据字典 §4](data-dictionary.md#4-审计事件-auditevent)，语义时间窗口 `EventTime <= RecordedAt <= batch.sent_at`。
- 字段定义见[数据字典 §16](data-dictionary.md#16-breakglass-entitlement)；新增该 schema 为 v1.5.0 additive 变更，参见 [CONTRACT-VERSION.md](CONTRACT-VERSION.md)。

---

## 6. 契约设计决策

### 6.1 命名

- HTTP 字段、查询参数、响应包装使用 `snake_case`。
- `audit` 对象内部保留需求指定的规范名（`RequestID`、`Initiator_UUID` 等），便于审计落库、SIEM 对接和跨语言映射；这是唯一有意保留 PascalCase 的区域。
- Go 结构体字段名按 Go 规范，JSON tag 与契约逐字一致；枚举使用 `string` 常量。

### 6.2 为什么设备 UUID 不进入证书

SSH 证书的 Principal 是**授权主体**（目标账号），不是设备身份。把 UUID 塞进 Principal 会：

1. 破坏 `sshd` 的账号映射语义；
2. 让证书内容随 CMDB 变化而变化，破坏不可变审计；
3. 把“设备身份”与“人类/服务账号”混为一谈。

因此：设备 UUID 只作为 API 元数据与审计字段传输；证书 `principals` 仅允许账号名，JSON Schema 用 `not: {pattern: uuid}` 明确拒绝 UUID，服务端再做一次校验。

### 6.3 审计可信度

审计元数据由客户端上报，天然不可全信，契约分三层处理：

1. **传输身份**：mTLS + 设备令牌绑定 `device_uuid`；
2. **网络事实**：CA 保留声明 IP、观测源 IP、`Effective_Public_IP` 与 `IP_Resolution`，按私网/公网/VPN 规则校准；不能只覆盖后丢弃原始值；
3. **跨主机声明**：Windows → 无头 CLI 的应用上下文通过 `Attestation`（签名 + nonce + payload hash）携带；无法验证时降级为 `UNAVAILABLE` 并打风险标记，而不是伪造一个应用名。

### 6.4 状态、幂等与并发

- 申请单状态机见 §4.1；终态不可逆。
- `POST /certificates`、`POST /decision` 使用 `Idempotency-Key`，避免网络重试造成重复申请/重复决策。
- 审批使用 `expected_revision` 乐观锁；CLI 轮询使用 `ETag`。
- 所有时间戳为 UTC，服务端以自身时钟计算有效期；客户端时间不参与判定。

### 6.5 版本与兼容

- 路径版本 `/v1`；新增可选字段向后兼容；删除/改义字段必须升 `/v2`。
- 枚举新增值视为兼容变更，客户端必须能处理未知枚举（渲染为 `UNKNOWN`）。
- `schema_version` 出现在审计事件与公钥 bundle 中，便于离线校验。

### 6.6 为什么用 OpenAPI 3.1 而不是 3.0.3

本契约包含“直连禁止 `TransportHop_*`、跳板强制 `TransportHop_*`”等跨字段条件约束，3.1.0 原生支持 JSON Schema 2020-12 的 `if/then/else`、`const`、`contains`，可与 `schemas/*.schema.json` 共用同一套定义。若企业工具链暂时只支持 3.0.3，可删除 OpenAPI 中的条件 schema 引用，条件规则仍由独立 JSON Schema 与服务端校验执行；不要为了降级而删除约束语义。

---

## 7. CA 公钥轮换时间线

遵循“先并行、再切换、后收缩”：

| 阶段 | CA 状态 | 目标机信任集 | 签发源 | 持续条件 |
|---|---|---|---|---|
| 1. 并行信任 | 新 key `ACTIVE`，旧 key `ACTIVE` | 同时包含新旧 | 旧 key | 全量节点已拉取并 reload |
| 2. 切换签发 | 新 `ACTIVE`，旧 `DEPRECATED` | 同时包含新旧 | 新 key | 旧证书自然过期（5~60 min） |
| 3. 自然过期 | 新 `ACTIVE`，旧 `DEPRECATED` | 同时包含新旧 | 新 key | 超过旧证书最大 TTL + 时钟偏移 |
| 4. 收缩信任 | 新 `ACTIVE`，旧 `REVOKED` | 仅新 key | 新 key | CLI 拉取后立即移除旧 key 并 reload |

硬性规则：

- 收缩前必须确认所有节点已应用阶段 1 的 bundle（`bundle_version` 水位）。
- 任一时刻信任集中至少有一个 `ACTIVE` key。
- 旧 key 的 `grace_period_ends_at` 必须 ≥ 阶段 2 开始时间 + 最大证书 TTL + 时钟偏移余量。
- `REVOKED` 与 KRL 双保险：即使某节点未及时移除公钥，KRL 仍可拒绝已吊销序列号。

---

## 8. 安全基线

- **KMS**：私钥不可导出；签名策略按 key、用途、速率限制；审计 KMS 调用。
- **网络暴露面**：CA 默认绑定 `127.0.0.1`；生产经反向代理暴露，仅在确有可信代理时开启 `reverse-proxy` 标志并严格解析 `Forwarded`/`X-Forwarded-For`，防止来源 IP 伪造。
- **审批**：`bwssh` 保持自动锁定/空闲锁定/锁屏锁定；仅在解锁态接受证书请求转发；Windows Hello/TPM 断言绑定 nonce 与 payload hash。
- **本地授权记忆**：只影响 `bwssh` 是否静默放行后续同类请求，不影响证书有效期与 CA 策略。
- **时钟**：CA、目标机、跳板机、Windows 端全部强制 NTP；证书 `not_before` 预留 30s 偏移。
- **主机密钥**：目标机 host key 由单独机制校验，CA 不承担 host key 信任。
- **日志**：审计事件落盘后进入不可变存储（WORM/对象锁），哈希链 `Prev_Record_Hash`/`Record_Hash`、导出与离线验签遵循 [`audit-chain-and-export.md`](audit-chain-and-export.md)（服务端生成字段）；禁止在日志/响应/审计记录中写入私钥、Bearer/enrollment token、KMS 凭据或其他敏感材料。
- **最小权限**：网络请求处理与 root 信任链更新分离为两个 systemd 单元；helper 只接受已签名/已校验的候选文件。
- **速率限制**：按设备、账号、目标三维限流；异常 TTL、频繁目标切换触发风险标记。
- **基线文档**：认证/CSRF/私钥/日志/fail-closed/内部 `/healthz`·`/readyz`·`/metrics` 见 [`security-baseline.md`](security-baseline.md)；分阶段性能验收阶梯 S0–S4（当前目标 S2 50,000 设备/1,000 req/s/5,000 audit events/s，S4 200,000 legacy 非阻断 stretch）、VMware Linux VM 参考环境（16 vCPU/16 GiB/无 swap/本地 ext4）与存储/RSS 预算、legacy `/data` ZFS 兼容及 ETag/304 见 [`performance-baseline.md`](performance-baseline.md)；跨组件发布/部署职责见 [`release-and-deployment.md`](release-and-deployment.md) 与 [`README.md`](README.md)。

---

## 9. 交付物与验收

契约先行，建议 CI 门禁：

```bash
# 一键校验：JSON Schema 样例 + 反例 + OpenAPI 3.1（需 python3-jsonschema / pyyaml / openapi-spec-validator）
python3 scripts/validate_contract.py

# 可选：OpenAPI lint（Node 环境）
npx @redocly/cli lint api/openapi.yaml

# 可选：单独校验某个样例
check-jsonschema --schemafile schemas/certificate-request.schema.json schemas/examples/certificate-request.transport-hop.json
check-jsonschema --schemafile schemas/audit-event.schema.json schemas/examples/audit-event.issued.json
```

验收要点：

- [x] 申请接口覆盖公钥、TTL、Principal、审计元数据。
- [x] 审批列表、审批决策、CLI 轮询形成闭环。
- [x] 审计模型包含全部指定字段，且能区分直连/跳板。
- [x] 公钥收敛接口给出 `ACTIVE`/`DEPRECATED`/`REVOKED` 与宽限期。
- [x] 设备 UUID 仅存在于 API 元数据/审计，不在证书 Principal。
- [x] 仅接口文档、Schema、数据模型，无路由实现代码。

---

## 10. 文件地图

| 路径 | 内容 |
|---|---|
| [`../README.md`](../README.md) | 仓库入口与文档导航（版本基线唯一规范表见 [`CONTRACT-VERSION.md`](CONTRACT-VERSION.md) §1） |
| [`README.md`](README.md) | 跨组件文档索引与仓库资产职责 |
| [`architecture.md`](architecture.md) | 架构说明、接口总览、设计决策、轮换与安全基线 |
| [`api/openapi.yaml`](../api/openapi.yaml) | OpenAPI 3.1.0 接口契约（证书/审批/信任/设备/审计 + BreakGlass 管理接口） |
| [`docs/data-dictionary.md`](data-dictionary.md) | 字段级数据字典、枚举、校验规则、状态机 |
| [`docs/CONTRACT-VERSION.md`](CONTRACT-VERSION.md) | 冻结版本、兼容规则、下游生成/同步命令、变更摘要 |
| [`docs/audit-chain-and-export.md`](audit-chain-and-export.md) | 审计哈希链预像、投影版本、WORM 导出、批成员完整性与离线验签规范 |
| [`docs/security-baseline.md`](security-baseline.md) | mTLS/enrollment 例外、token claims/过期/重放、CSRF、私钥/日志、fail-closed 与安全核对项 |
| [`docs/performance-baseline.md`](performance-baseline.md) | 分阶段 S0–S4 性能/容量验收阶梯（当前目标 S2 50k）、混合负载算术、VMware Linux VM 参考环境（16 vCPU/16 GiB/本地 ext4）与存储/RSS 预算（legacy `/data` ZFS 兼容）、硬断言与阶段报告规则 |
| [`docs/release-and-deployment.md`](release-and-deployment.md) | 跨组件发布、部署拓扑、运维边界、CI 与人工验收门禁 |
| [`schemas/common.schema.json`](../schemas/common.schema.json) | 公共类型（UUID、IP、设备、应用上下文、断言） |
| [`schemas/audit-context.schema.json`](../schemas/audit-context.schema.json) | 请求内审计上下文（含直连/跳板条件约束） |
| [`schemas/audit-event.schema.json`](../schemas/audit-event.schema.json) | 审计事件（落库/SIEM） |
| [`schemas/certificate-request.schema.json`](../schemas/certificate-request.schema.json) | 证书申请请求体 |
| [`schemas/certificate-status.schema.json`](../schemas/certificate-status.schema.json) | 申请状态与证书响应 |
| [`schemas/pending-approval.schema.json`](../schemas/pending-approval.schema.json) | 待审批列表项 |
| [`schemas/approval-decision.schema.json`](../schemas/approval-decision.schema.json) | 审批决策请求/响应 |
| [`schemas/ca-public-key.schema.json`](../schemas/ca-public-key.schema.json) | CA 公钥 bundle |
| [`schemas/problem.schema.json`](../schemas/problem.schema.json) | RFC 9457 错误响应 |
| [`schemas/device-enrollment.schema.json`](../schemas/device-enrollment.schema.json) | 设备注册、mTLS 签发、设备撤销 |
| [`schemas/device-status.schema.json`](../schemas/device-status.schema.json) | 设备状态单查接口响应 |
| [`schemas/device-lifecycle-event.schema.json`](../schemas/device-lifecycle-event.schema.json) | 设备生命周期事件流与列表包装 |
| [`schemas/break-glass-entitlement.schema.json`](../schemas/break-glass-entitlement.schema.json) | BreakGlass entitlement 创建/查询/撤销 schema |
| [`docs/adr/0001-break-glass-entitlement-approval.md`](adr/0001-break-glass-entitlement-approval.md) | BreakGlass entitlement 批准覆盖续期审批的 ADR |
| [`schemas/audit-batch.schema.json`](../schemas/audit-batch.schema.json) | 设备审计事件批量上传 |
| [`models/go/contracts.go`](../models/go/contracts.go) | Go 数据模型定义（无路由实现） |
| [`schemas/examples/`](../schemas/examples/) | 合法/非法样例，用于 CI 校验 |
| [`scripts/validate_contract.py`](../scripts/validate_contract.py) | 契约 CI：Schema 样例、反例、OpenAPI 校验 |
| [`scripts/check_links.py`](../scripts/check_links.py) | 文档相对链接检查 |
| [`scripts/check_docs_baseline.py`](../scripts/check_docs_baseline.py) | docs-only 版本表/规范文档结构化校验（含 S0–S4 阶段阶梯、阶段报告规则、VMware Linux VM 参考环境/预算与 legacy `/data` ZFS 兼容规则）与 wire 文件 `contract-v1.5.0` SHA-256 基线校验 |
| [`.github/workflows/contract-ci.yml`](../.github/workflows/contract-ci.yml) | 契约仓库 CI：契约校验、gofmt、go vet/test、链接检查 |
| [`GLOSSARY.md`](../GLOSSARY.md) | 领域术语：Subject / Initiator / Approver / TransportHop / LocalGrant |
| [`TODO.md`](../TODO.md) | 后续版本能力、待确认设计与工程化事项 |
| [`specs/README.md`](../specs/README.md) | 项目总 spec 与 S1–S5 修复会话 spec 索引 |
