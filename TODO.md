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
- [ ] **Emergency CA（产品 v1.1 里程碑可选，不在 v1.5/v1；非契约版本号）**
  - 可选后续，不进入 v1.5/v1，不提供任何端点；需单独契约/tag。
  - 离线 HSM/智能卡私钥，可选举 Shamir k-of-n。
  - 仅在 BreakGlass 缓存过期/未覆盖目标时启用；双人物理授权；TTL ≤ 15 分钟。
- [ ] **多租户**
  - v1 单租户部署；如开源用户有托管需求，再评估 tenant_id 与数据隔离。
- [ ] **SIEM / WORM 连接器**
  - v1 审计事件写入 CA 存储并支持批量导出。
  - 后续补 S3 Object Lock、Splunk/Elastic/ClickHouse 连接器。
- [ ] **负载与混沌测试**
  - 按分阶段阶梯 S0 5k（250 req/s、1,250 audit events/s）→ S1 20k（500/2,500）→ **S2 50k 当前目标（1,000/5,000，3 轮均须通过）** → S3 100k（仅 S2 顺利且用户确认后）→ S4 200k legacy（非阻断 stretch）做压测；固定基线/阶段报告规则/VMware VM 参考环境/预算/阈值见 [`docs/performance-baseline.md`](docs/performance-baseline.md)（contract-v1.5.3 docs-only），CA harness 与阶段报告由 S13 T154/T156 跟进。
  - 补 Postgres 故障切换、KMS 超时、bundle 刷新风暴测试。

## 待确认/待设计

- [x] 设备注册 API：已锁定为 `POST /v1/devices/enroll`，MDM/CMDB 一次性 token + CSR，CA 决定 `client_type`/`approval_capable`；撤销为 `POST /v1/devices/{device_uuid}/revoke`，详见 architecture 与 S2。（2026-12-09 S0）
- [ ] `Approver_Device_UUID` 的默认解析规则与审批兜底策略如何写入 `PolicyProvider`。
- [x] **预签发 BreakGlass 证书的签发审批规则**：已定（契约 v1.5.0，wuyuzaddd/ssh-ca-center#145）——采用管理员人工批准的限时 `BreakGlassEntitlement`（窗口 ≤15d、1–5 个唯一 Target、`ttl_seconds` 300–604800s）；有效 entitlement + 在线 CA + 策略 `break_glass_allowed` 下首次签发与 6h 续期不再逐次人工审批，`required_approvals` 不阻塞缓存证书；管理 API 为创建/查询/撤销，状态按时间/`revoked_at` 推导；撤销进 KRL、过期停续期。权衡见 `docs/adr/0001-break-glass-entitlement-approval.md`。（2026-12-16 S12）
- [x] `LocalGrant` 审计契约：已在契约 v1.4.0（wuyuzaddd/ssh-ca-center#113）解决。CA 是 approval/grant 审计唯一事实源，客户端不写 approval/grant 事件；`AuditEvent` 新增可选 `Grant_ID` / `Grant_Type=LOCAL_GRANT` / `Local_Grant_Status` / `Auto_Sign` / `Approval_Assertion_Verified` / `Approval_Authenticated_At` 及向前条件规则；`LocalGrant` 限制为 1–1440 分钟、默认 15、最大 24h，锁屏/退出/重启清除。（2026-12-15 S10）
- [ ] **CA 跟进（LocalGrant 审计与设备接口）**：实现 `AuditEvent` 新字段与条件校验（含 `REJECTED:<REASON>` → `ISSUANCE_FAILED`）；在 LocalGrant 验签器强制 `0 < expires_at - issued_at <= 24h`；实现 `GET /v1/devices/{device_uuid}` 与 `GET /v1/devices/{device_uuid}/events`（自查询/管理查询、非自身 404、分页与 400）及独立 `DeviceLifecycleEvent` 存储。
- [x] **客户端跟进（LocalGrant 与设备状态/事件）**：停止产生 approval/grant 审计事件；实现 LocalGrant 1–1440 分钟默认 15 最大 24h、锁屏/退出/重启清除、auto-sign 二次确认+再认证、解锁/恢复再认证；接入 `GET /v1/devices/{device_uuid}` 与 `/events`（乐观刷新/生命周期展示）。（2026-12-15 S11，Linux 侧已完成；Windows/Android 侧随后续客户端里程碑落地）
- [x] **CA 跟进（BreakGlass entitlement 与激活审计）**：已实现 `POST/GET/POST revoke /v1/break-glass/entitlements`（adminToken+`Idempotency-Key`、设备 Subject 自读或 admin 查询、未知/不匹配 404）、entitlement 持久化/幂等回放/`SCHEDULED|ACTIVE|EXPIRED|REVOKED` 状态推导、窗口≤15d 与字段校验；实现新错误码 `BREAK_GLASS_ENTITLEMENT_*` / `BREAK_GLASS_TARGET_NOT_ALLOWED`；实现 `BREAK_GLASS_CACHE` 签发/6h 续期（复用 `POST /v1/certificates`，`required_approvals` 不阻塞、受 policy `break_glass_allowed` 与 entitlement 约束、`not_after <= entitlement.not_after`）、entitlement 撤销未过期缓存证书进 KRL、过期停续期；接收并校验单个 `BREAK_GLASS_ACTIVATION` 审计事件（条件字段、`EventTime <= RecordedAt <= batch.sent_at` 事件级 `VALIDATION_FAILED`）；记录内部管理审计但不新增 v1.5 AuditEvent。（2026-12-16 S12，T133/T134/T135）
- [x] **客户端跟进（BreakGlass 缓存与离线激活）**：Linux daemon/CLI、Windows Core/App、Linux Avalonia GUI 均实现专用应急密钥受保护存储、加密缓存、`IssuedCertificate.break_glass_entitlement_id` 处理、在线首次签发与 6h 续期、24h 本地再认证、离线激活 UI/CLI（本地再认证 + reason + 显式确认）并仅产生本地 `BREAK_GLASS_ACTIVATION` 成功/失败单事件及联网补传、设备撤销 `clear_break_glass_cache`；客户端不产生 approval/grant 审计。Android 后置；真实 CA/客户端人工验收门禁见各端文档与 S12 handoff。（2026-12-16 S12，T136/T137/T138/T139）
- [ ] **Emergency CA 产品 v1.1 里程碑可选后续（非契约版本号）**：明确不在 v1.5/v1 启用、无端点；若未来启用需单独契约/tag（离线 HSM/智能卡、Shamir k-of-n、双人物理授权、仅缓存过期/未覆盖目标时启用、TTL ≤ 15 分钟）。独立后续票，不属于 S12 交付。
- [ ] **macOS 客户端**：S11 不修改 macOS app，macOS CI 仍为手动触发（`run_macos=true`），不要求默认 CI 绿。
- [ ] **真实目标机 sshd 人工验收**：CI 已显式执行本地临时 sshd 的真实 ssh/agent/`CertificateFile` 用例并在 SKIP 时失败；仍需在真实目标机上完成一次人工端到端验收。
- [ ] KRL 自动生成与分发 SLA、CA key 轮换自动化的触发条件。
- [ ] CA 公钥 bundle 是否需要离线根签名，还是只依赖 mTLS。
- [ ] 服务账号 workload identity 的具体凭证（mTLS/SPIFFE/CMDB token）。
- [ ] Linux GUI 的最终框架（Avalonia/GTK/Wails）与 daemon 本地协议。
- [ ] Android SSH 库选型与 OpenSSH 证书支持验证。
- [ ] 设备注册/撤销后的审批路由与缓存证书清理。
- [x] **设备管理审计事件契约**：已在契约 v1.4.0（wuyuzaddd/ssh-ca-center#113）解决为独立设备生命周期事件流（`DeviceLifecycleEvent`：`DEVICE_ENROLLED` / `DEVICE_REVOKED` / `APPROVAL_CAPABILITY_REVOKED` + `DeviceLifecycleEventList`），不并入证书 `AuditEvent`；配套设备状态单查接口 `DeviceStatus`。（2026-12-15 S10）
- [ ] 审计事件哈希链、离线验签与 WORM 验真工具。

## 工程化事项

- [x] S13 契约 v1.5.1 docs-only 基线：统一版本术语（唯一规范表见 `docs/CONTRACT-VERSION.md` §1）；发布 `docs/audit-chain-and-export.md`、`docs/security-baseline.md`、`docs/performance-baseline.md`、`docs/release-and-deployment.md`、`docs/README.md` 与顶层 `README.md`；新增 `scripts/check_docs_baseline.py`/`scripts/test_check_docs_baseline.py` 与合并后在合并提交上创建的 annotated tag `contract-v1.5.1`；wire 文件保持不变。（2026-12-16 S13 T146）
- [x] S13 契约 v1.5.2 docs-only 分阶段性能基线修订（T158 / wuyuzaddd/ssh-ca-center#178，2026-12-19 用户批准）：`docs/performance-baseline.md` 定义 S0 5k → S1 20k → S2 50k（当前目标，1,000 req/s/5,000 events/s，3 轮）→ S3 100k（S2 顺利且用户确认）→ S4 200k legacy 非阻断 stretch，显式混合负载算术、CI 50k profile、本地 ZFS `/data` 无 NAS 环境规则、阶段报告/调整规则；阈值不变；更新版本表/索引/校验脚本与负例测试；wire 与 `contract-v1.5.0` 字节一致；合并后在合并提交上创建 annotated tag `contract-v1.5.2`；下游同步由 T159（wuyuzaddd/ssh-ca-center#179）完成。
- [x] S13 契约 v1.5.3 docs-only VMware VM 参考环境与存储/RSS 预算修订（T167 / wuyuzaddd/ssh-ca-center#187，2026-12-20 用户批准）：`docs/performance-baseline.md` 参考环境更新为 VMware Workstation Linux VM（16 逻辑 x86_64 vCPU / 16 GiB RAM / 无 swap / 本地 ext4 单文件 VMDK 可用 ≥20 GiB / 桥接低延迟网络），记录实测 VM/磁盘/IO 探测事实；组件预算 Postgres 4 CPU/3.5 GiB RSS、CA 4/1.5 GiB、mocks 1/0.5 GiB、harness 2/1.5 GiB、OS/余量 5 CPU/9.0 GiB、合计 16 vCPU/16 GiB；staged S0–S4 与 legacy full 存储预算 Postgres 数据+WAL ≤6 GiB、temp ≤1 GiB、总峰值 ≤7 GiB、余量 ≥2 GiB；CI 保持 ≤2 GiB/temp ≤0.5 GiB（派生合计 ≤2.5 GiB），PR smoke ≤0.5 GiB；本地路径可配置（如 `/home/...`），legacy `/data` 本地 ZFS 兼容，禁止 `/var/tmp`/NAS/SMB/网络文件系统，证据本地记录 SHA-256 及解析路径/文件系统/可用空间/IO 探测/VM 偏差；S0–S4 参数/轮次、延迟/吞吐/成功率/审计完整性/ETag/耐久性/阶段报告规则不变；更新版本表/索引/校验脚本与正负测试；wire 与 `contract-v1.5.0` 字节一致；合并后在合并提交上创建 annotated tag `contract-v1.5.3`；下游同步由 T168（wuyuzaddd/ssh-ca-center#188）完成。
- [x] 用 OpenAPI 生成 Go/C#/Kotlin 客户端类型，禁止手写多套字段：Go/C# 固定版本生成命令已写入 `docs/CONTRACT-VERSION.md`；本仓库仍保留契约映射模型用于文档。（2026-12-09 S0）
- [ ] Kotlin/Android 契约类型生成：待 S14 选定 SSH/序列化库与 Android 工程后补齐，禁止提前手写临时 DTO。
- [ ] 下游仓库接入生成类型，并在 CI 增加“重新生成无差异”门禁（CA、Windows、Linux；Android 后置）。
- [ ] 为 `docs/architecture.md` 与 `docs/data-dictionary.md` 增加契约变更检查。
- [ ] 增加审计事件哈希链与离线验签工具。
- [x] 增加“证书申请 → 审批 → 签发 → 安装 agent → SSH 连接”的端到端测试。（2026-12-15 S11：`internal/e2e`/`internal/daemon/s11_9_test.go` 覆盖审批→签发→agent，真实 ssh/sshd 用例在 CI 显式执行；真实目标机人工验收仍见上）
- [x] 增加 Windows/Linux/Android 三端审计字段一致性测试（Linux/Windows 以 v1.4.0 schema + golden fixtures + 共享 `client-audit-fields.json` 全量列表校验，含 `request_cancelled`/`request_expired`；Android 随后续里程碑）。（2026-12-15 S11）
- [ ] 增加“直连 / 跳板 / 降级 App_Context”三条审计场景的集成测试。
- [ ] 增加 CA 公钥轮换四阶段的演练脚本与回滚测试。
