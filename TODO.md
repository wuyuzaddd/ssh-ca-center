# TODO

本文件记录已确认但不在当前里程碑落地的能力，以及后续需要补齐的工程事项。完成一项后勾选并注明版本/日期。

## v1 平台范围

- [ ] Windows GUI：在 `wuyuzaddd/bwssh` fork 上增加 CA provider，保留 Bitwarden 非 CA 模式。
- [ ] Linux GUI：Go daemon 的薄 UI（Avalonia 或其他薄客户端），共享证书/审批/信任同步状态。
- [ ] Linux headless CLI：申请、轮询、CA 公钥/KRL 收敛、systemd 双服务。
- [x] 旧 `/cert/requests` 与旧 CLI：**不保留兼容层**，仅复用 signer/证书编码代码。（2026-12-09 S0 确认）
- [x] `Forwarder` → `TransportHop` 重命名：文档/Schema/模型已完成最终检索；`Attestation.signer` 使用 `TRANSPORT_HOP_AGENT`，不再使用 `FORWARDER_AGENT`。（2026-12-09 S0）

## 后续版本

- [ ] **Android 完整 SSH 客户端**（v1.x 后置）
  - 需要评估 SSH 库对 OpenSSH 证书、终端、Android Keystore、生物识别的支持。
  - 不是仅审批端；同时是 GUI 审批端。
- [ ] **审批推送**
  - v1 只做短轮询 + 25s 长轮询。
  - 后续增加桌面端主动出站 WebSocket/SSE，避免 Windows 入站。
  - 本地 relay 作为可选模式，仅在企业网络策略要求时实现。
- [ ] **高保障审批**
  - v1 采用“本地 Windows Hello/系统生物识别门禁 + 设备密钥签名审批决策”。
  - 后续增加 WebAuthn/Passkey 审批，由 CA 校验 assertion，供高保障场景选择。
- [ ] **A 侧转发取证 agent**
  - v1 由 GUI 声明 `TransportHop_*`，CA 标记未验证，依赖 A 的 sshd 日志后关联。
  - 后续在 TransportHop 部署轻量 agent，签名转发事件，CA 用 `TransportHop_Session_ID` 关联。
- [ ] **Emergency CA（v1.1 可选）**
  - 离线 HSM/智能卡私钥，可选举 Shamir k-of-n。
  - 仅在 BreakGlass 缓存过期/未覆盖目标时启用；双人物理授权；TTL ≤ 15 分钟。
- [ ] **多租户**
  - v1 单租户部署；如开源用户有托管需求，再评估 tenant_id 与数据隔离。
- [ ] **SIEM / WORM 连接器**
  - v1 审计事件写入 CA 存储并支持批量导出。
  - 后续补 S3 Object Lock、Splunk/Elastic/ClickHouse 连接器。
- [ ] **负载与混沌测试**
  - 按 20 万设备、1,000 req/s 峰值、5,000 audit events/s 做压测。
  - 补 Postgres 故障切换、KMS 超时、bundle 刷新风暴测试。

## 待确认/待设计

- [x] 设备注册 API：已锁定为 `POST /v1/devices/enroll`，MDM/CMDB 一次性 token + CSR，CA 决定 `client_type`/`approval_capable`；撤销为 `POST /v1/devices/{device_uuid}/revoke`，详见 architecture 与 S2。（2026-12-09 S0）
- [ ] `Approver_Device_UUID` 的默认解析规则与审批兜底策略如何写入 `PolicyProvider`。
- [ ] 预签发 BreakGlass 证书的**签发审批**规则：是否每次续期都要人工批准，还是绑定一个有时限的 emergency entitlement。
- [ ] `LocalGrant` 审计契约：v1.0.0 未定义 `grant_id`、进程身份与 `LOCAL_GRANT` / `AUTO_SIGN` 事件字段；需在 S10 前决定是扩展 `AuditEvent` 还是由客户端审计批次承载，并同步 Schema/OpenAPI/模型/样例。
- [ ] KRL 自动生成与分发 SLA、CA key 轮换自动化的触发条件。
- [ ] CA 公钥 bundle 是否需要离线根签名，还是只依赖 mTLS。
- [ ] 服务账号 workload identity 的具体凭证（mTLS/SPIFFE/CMDB token）。
- [ ] Linux GUI 的最终框架（Avalonia/GTK/Wails）与 daemon 本地协议。
- [ ] Android SSH 库选型与 OpenSSH 证书支持验证。
- [ ] 设备注册/撤销后的审批路由与缓存证书清理。
- [ ] **设备管理审计事件契约**：`AuditEvent.EventType` 目前只有证书申请/审批/签发/吊销事件，没有 `DEVICE_ENROLLED` / `DEVICE_REVOKED` / `APPROVAL_CAPABILITY_REVOKED`。S2 暂存于 CA 内部 `device_events` 表，并在撤销时逐序列号写 `CERTIFICATE_REVOKED`。S7 前需决定是扩展 `AuditEvent`（同步 Schema/OpenAPI/Go/C#/Kotlin/样例/文档并升契约版本）还是由独立管理审计流承载。
- [ ] 审计事件哈希链、离线验签与 WORM 验真工具。

## 工程化事项

- [x] 用 OpenAPI 生成 Go/C#/Kotlin 客户端类型，禁止手写多套字段：Go/C# 固定版本生成命令已写入 `docs/CONTRACT-VERSION.md`；本仓库仍保留契约映射模型用于文档。（2026-12-09 S0）
- [ ] Kotlin/Android 契约类型生成：待 S14 选定 SSH/序列化库与 Android 工程后补齐，禁止提前手写临时 DTO。
- [ ] 下游仓库接入生成类型，并在 CI 增加“重新生成无差异”门禁（CA、Windows、Linux；Android 后置）。
- [ ] 为 `docs/architecture.md` 与 `docs/data-dictionary.md` 增加契约变更检查。
- [ ] 增加审计事件哈希链与离线验签工具。
- [ ] 增加“证书申请 → 审批 → 签发 → 安装 agent → SSH 连接”的端到端测试。
- [ ] 增加“直连 / 跳板 / 降级 App_Context”三条审计场景的集成测试。
- [ ] 增加 CA 公钥轮换四阶段的演练脚本与回滚测试。
- [ ] 增加 Windows/Linux/Android 三端审计字段一致性测试。
