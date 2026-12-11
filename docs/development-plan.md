# 开发会话计划

本文件把 v1 拆成可独立启动的开发会话。每个会话都应该在**新会话/新上下文**中运行，只带本文件、契约和对应仓库。

## 1. 仓库布局

建议的本地目录：

```text
/workspace/sshCA-center        # 当前仓库：契约、Schema、文档、Go 模型
/workspace/ssh-cert-authority  # CA 服务 fork（wuyuzaddd/ssh-cert-authority）
/workspace/bwssh               # Windows GUI fork（wuyuzaddd/bwssh）
/workspace/ssh-ca-linux        # Linux headless CLI + Linux GUI/daemon（新建）
/workspace/ssh-ca-android      # Android 客户端（后置，新建）
```

契约仓库是唯一事实源。CA 和客户端仓库不得手写与 `api/openapi.yaml` / `schemas/` 不一致的类型；应生成或从契约仓库同步。

契约版本从 `contract-v1.0.0` 开始。版本、兼容规则与 Go/C# 类型生成命令见 [`docs/CONTRACT-VERSION.md`](CONTRACT-VERSION.md)。任何跨仓库破坏性变更必须：

1. 先改 `api/openapi.yaml`、`schemas/`、`models/go/` 和样例；
2. 运行 `python3 scripts/validate_contract.py`；
3. 更新 `docs/data-dictionary.md` 与 `GLOSSARY.md`；
4. 打新的契约 tag，再让下游仓库升级。

---

## 2. 会话依赖与开始时机

```text
S0 契约冻结/脚手架
 │
 └─ S1 CA 基础域/DB/状态机
     ├─ S2 设备身份与注册
     ├─ S3 策略引擎
     └─ S4 签名/KMS/证书编码
         ├─ S5 证书/审批/轮询 API
         │   ├─ S6 CA 公钥 bundle/KRL/轮换
         │   ├─ S7 审计管道
         │   ├─ S8 Linux headless CLI/systemd
         │   ├─ S9 Windows GUI CA 核心
         │   │   └─ S10 Windows 审批 UX/LocalGrant/审计
         │   └─ S11 Linux GUI + Go daemon
         └─ S12 BreakGlass/Emergency CA
             └─ S13 集成/压测/发布
                 └─ S14 Android（后置）
```

| 会话 | 何时开始 | 可并行 |
|---|---|---|
| S0 | 现在 | 无 |
| S1 | S0 验收通过后 | 无 |
| S2 | S1 的 DB schema、device 接口冻结后 | 与 S3/S4 并行 |
| S3 | S1 的 `PolicyProvider` 接口冻结后 | 与 S2/S4 并行 |
| S4 | S1 的 `Signer` 接口冻结后 | 与 S2/S3 并行 |
| S5 | S1+S2+S3 完成；S4 可先用 fake signer | 不依赖 S4 最终完成 |
| S6 | S4 完成、S5 已能签发证书 | 与 S7 并行 |
| S7 | S5 的审计 hook 与状态机稳定 | 与 S6 并行 |
| S8 | S5+S6 完成，契约 tag 可用 | 与 S9/S11 并行 |
| S9 | S5 完成，S7 的审计接口可用 | 与 S8/S11 并行 |
| S10 | S9 完成 | 可与 S11/S12 并行 |
| S11 | S8 完成，S5/S6 稳定 | 与 S10/S12 并行 |
| S12 | S7+S9 完成 | 与 S10/S11 并行 |
| S13 | S9+S10+S11 完成；v1 范围不含 Android | 无 |
| S14 | S13 发布后，且 Android SSH 库 spike 通过 | 无 |

---

## 3. 通用前置提示词（每个会话都先粘贴）

```text
你正在开发“企业级 SSH 短时效证书与审计系统”。当前会话只做指定范围，不要顺手扩展。

先读：
- /workspace/sshCA-center/docs/architecture.md
- /workspace/sshCA-center/docs/data-dictionary.md
- /workspace/sshCA-center/GLOSSARY.md
- /workspace/sshCA-center/api/openapi.yaml
- /workspace/sshCA-center/schemas/
- /workspace/sshCA-center/models/go/contracts.go
- /workspace/sshCA-center/TODO.md
- /workspace/sshCA-center/docs/development-plan.md

硬性规则：
1. 契约是事实源。不得手写与 OpenAPI/Schema 不一致的 DTO；任何契约变更必须同步 Schema、OpenAPI、Go/C#/Kotlin 类型、样例和文档。
2. 变更后运行 python3 /workspace/sshCA-center/scripts/validate_contract.py；Go 代码运行 go test ./... 和 go vet ./...；C# 代码运行 dotnet test。
3. 严禁把设备 UUID 写入证书 Principal、KeyID 或 Comment。
4. 严禁让 Linux headless 客户端审批；只有 GUI 客户端可审批。
5. 离线不得签发新证书；BreakGlass 只能使用预签发缓存证书。
6. 不实现本会话范围外的功能；需要后续处理的写进 TODO.md，不要留隐式假设。
7. 完成后给出：改动文件、测试命令与结果、未完成项、给下一个会话的交接说明。
```

---

## 4. 各会话提示词

### S0 - 契约冻结与仓库脚手架

**开始时机：现在。**

```text
【S0：契约冻结与仓库脚手架】

目标：
把当前契约冻结为 contract-v1.0.0，并建立下游仓库可用的契约同步与 CI 基线。

范围：
1. 校验并修正 api/openapi.yaml、schemas/、models/go/、examples/ 的一致性。
2. 增加契约版本文件（例如 docs/CONTRACT-VERSION.md），记录版本、兼容规则、生成命令。
3. 为 CA/Windows/Linux 仓库准备契约同步方式：优先使用 OpenAPI 生成类型；至少给出 Go 与 C# 的生成命令，Kotlin 留 TODO。
4. 在契约仓库增加 CI：scripts/validate_contract.py、gofmt、go vet、链接检查。
5. 检查 docs/architecture.md 与 docs/data-dictionary.md 是否仍存在旧 Forwarder、Rust、旧 /cert/requests 兼容层等过时表述，修正。
6. 打 tag：contract-v1.0.0。

非目标：
- 不实现 CA 服务。
- 不实现客户端。
- 不改变已锁定的设计决策。

验收：
- python3 scripts/validate_contract.py 全绿。
- go build ./...、go vet ./... 通过。
- 所有文档相对链接有效。
- 生成类型命令在干净环境可复现。
- 输出版本文件与下游接入说明。
```

### S1 - CA 基础域、Postgres、状态机

**开始时机：S0 验收通过后。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S1：CA 基础域、Postgres、状态机】

目标：
在 ssh-cert-authority 仓库建立新的 /v1 服务骨架、领域模型、Postgres 持久化和申请/审批状态机。不要实现完整 HTTP 业务。

范围：
1. Go 模块结构：cmd/、internal/domain、internal/store、internal/api、internal/policy、internal/signer、internal/audit。
2. Postgres schema 与迁移：certificate_requests、approvals、devices、subjects、idempotency_keys、audit_events、ca_keys、bundles、krl_versions、break_glass_entitlements。
3. 申请状态机：PENDING → APPROVED → ISSUED；DENIED/EXPIRED/CANCELLED/FAILED。revision 单调递增。
4. 审批模型：required_approvals 0/1/2、单设备模式、不同 Subject 校验、至少一个非发起人（双人时）。
5. 幂等：POST /certificates 与 decision 的 Idempotency-Key 落库。
6. 过期清理任务：审批窗口 2 分钟默认，可配置。
7. 审计 hook 接口：状态变更时产生事件，但先落库/写 outbox，不接 WORM。
8. 配置：Postgres、监听地址、默认 TTL、审批窗口、时钟偏移。

非目标：
- 不接真实 KMS。
- 不实现客户端。
- 不实现 CA 公钥 bundle/KRL（S6）。

验收：
- 单元测试覆盖所有状态转换、并发 revision、重复决策、幂等冲突。
- 迁移可在空 Postgres 上重复执行。
- go test ./...、go vet ./... 通过。
```

### S2 - 设备身份、注册、mTLS 与撤销

**开始时机：S1 的 device/subject 表与接口冻结后。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S2：设备身份、注册、mTLS 与撤销】

目标：
实现设备注册、设备 mTLS、device token、client_type/approval_capable、Subject 绑定和设备撤销联动。

范围：
1. POST /v1/devices/enroll：一次性 enrollment token + CSR；CA 内部设备 CA 签发 mTLS 证书。
2. 设备表：device_uuid、hostname、platform、client_type、approval_capable、subject_uuid、last_seen_at、last_approval_at、approval_revoked_at。
3. device token：短时 JWT，绑定 device_uuid 与 mTLS 指纹。
4. 只有 WINDOWS_GUI/LINUX_GUI/ANDROID_GUI 可 approval_capable=true；服务端决定，客户端不能自封。
5. POST /v1/devices/{uuid}/revoke：撤审批能力、撤 token/mTLS、登记未过期证书序列号到待生成 KRL、清理 BreakGlass 缓存、通知审计。
6. 定时任务：60 天无审批或 30 天无心跳自动撤审批能力。
7. Subject 绑定：HUMAN/SERVICE；SERVICE 必须有 owner_subject_uuid。

非目标：
- 不实现证书申请/审批 API（S5）。
- 不实现 GUI。

验收：
- 一次性 token 重放被拒绝；CSR 非法被拒绝。
- approval_capable 不能由客户端伪造。
- 撤销设备后，审批 API 返回 403，未过期证书进入待 KRL 集合。
- 集成测试使用真实 TLS 握手。
```

### S3 - 策略引擎

**开始时机：S1 的 PolicyProvider 接口冻结后。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S3：策略引擎】

目标：
实现可插拔 PolicyProvider：内置 YAML 默认、可选 OPA/Rego、IdP/CMDB 属性输入；失败 fail-closed。

范围：
1. 决策输入：Subject、device、target、principal、app_context、certificate_purpose、ttl、connection_mode。
2. 决策输出：ALLOW/DENY、policy_id、reasons、ttl_cap、required_approvals、auto_sign_allowed、approver_device_uuid 解析规则。
3. 内置 YAML 策略：principal 白名单、target 分组、TTL 上限、双人审批、BreakGlass 允许、单设备模式。
4. OPA 可选：HTTP provider，超时/错误 fail-closed。
5. IdP/CMDB adapter 只提供属性，不直接决定签发。
6. 策略测试向量与 CI。

非目标：
- 不做 UI。
- 不直接签发证书。

验收：
- 策略单元测试覆盖 ALLOW/DENY、TTL 裁剪、审批人数、BreakGlass。
- provider 超时/错误时拒绝签发并产生审计原因。
- policy_id 与 reasons 写入申请与审计。
```

### S4 - Signer、KMS、OpenSSH 证书编码

**开始时机：S1 的 Signer 接口冻结后。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S4：Signer、KMS、OpenSSH 证书编码】

目标：
实现签名抽象和 OpenSSH 用户证书组装，支持 Ed25519 默认与 ECDSA P-256（FIPS 可选）。

范围：
1. Signer 接口：PublicKey、Sign、Algorithm、KeyID。
2. 后端：开发用文件/ssh-agent；OpenBao Transit（首选生产）；GCP KMS（保留）；PKCS#11 留接口。
3. 生产启动时拒绝文件/agent 后端，除非显式 dev 模式。
4. 证书组装：KeyID=sshca:<RequestID>、Serial、ValidAfter=now-30s、ValidBefore=now+TTL、Principals、Extensions、CriticalOptions。
5. TTL 策略裁剪；标准证书最大 15 分钟；BreakGlass 缓存最大 7 天。
6. KMS 超时、策略拒绝、签名格式错误映射为稳定错误码。
7. 用 ssh-keygen -L 验证生成的证书。

非目标：
- 不实现申请 API。
- 不实现 CA 公钥 bundle/KRL。

验收：
- 单元测试 + 本地 fake signer。
- 可选集成测试：OpenBao Transit 或 GCP KMS。
- 生成证书可被 ssh-keygen -L 正确解析，Principal/KeyID/TTL 与输入一致。
```

### S5 - 证书申请、审批、轮询 API

**开始时机：S1+S2+S3 完成；S4 可用 fake signer。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S5：证书申请、审批、轮询 API】

目标：
实现 /v1/certificates、/v1/approvals/pending、/v1/approvals/{id}、/v1/approvals/{id}/decision、轮询与长轮询。

范围：
1. POST /v1/certificates：策略评估、TTL 裁剪、Approver_Device_UUID 路由、幂等、审计 outbox。
2. GET /v1/certificates/{id}：ETag/If-None-Match、wait_seconds ≤25、终态处理、410。
3. GET /v1/approvals/pending：仅 GUI、按 Subject/设备过滤、15s 兜底、游标。
4. POST decision：expected_revision、Windows Hello 后的设备签名断言、APPROVE/DENY、多签、单设备模式。
5. 批准后调用 Signer 签发；失败进入 FAILED。
6. 自动签发：仅当客户端提交有效 LocalGrant 断言且策略允许；仍要求 CA 在线。
7. 所有错误用 RFC 9457。

非目标：
- 不实现设备注册（S2）。
- 不实现 CA 公钥/KRL（S6）。
- 不实现审计上传（S7）。

验收：
- OpenAPI 契约测试；错误码与 Schema 一致。
- 并发决策只有一次成功；revision 冲突 409。
- 非 GUI 设备调审批接口返回 403。
- 双人审批要求不同 Subject 且至少一个非发起人。
- 长轮询与 ETag 304 测试通过。
```

### S6 - CA 公钥 bundle、KRL 与轮换

**开始时机：S4 完成，S5 已能签发证书。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S6：CA 公钥 bundle、KRL 与轮换】

目标：
实现 GET /v1/ca/public-keys、GET /v1/revocations/krl、bundle 版本管理、KRL 生成和四阶段轮换管理。

范围：
1. CA key 表：ACTIVE/DEPRECATED/REVOKED、not_before、grace_period_ends_at、replaced_by。
2. bundle_version 单调递增；ETag/304；至少一个 ACTIVE 的硬约束。
3. KRL：OpenSSH KRL 二进制、版本、生成时间、ETag；吊销序列号来源包括设备撤销和手工吊销。
4. 管理 CLI：新增 CA key、进入 DEPRECATED、进入 REVOKED、生成 bundle、导出 KRL。
5. 四阶段轮换状态检查；禁止移除最后一个 ACTIVE。
6. 审计每次 bundle/KRL 变更。

非目标：
- 不实现客户端 trust 更新（S8/S11）。
- 不做离线根签名（TODO）。

验收：
- bundle 不变量测试；KRL 可被 ssh-keygen -Q 解析。
- 轮换 dry-run 与回滚测试。
- ETag 304 正常。
```

### S7 - 审计管道与 WORM

**开始时机：S5 的审计 hook 稳定，S4 已能签发。工作目录：`/workspace/ssh-cert-authority`。**

```text
【S7：审计管道与 WORM】

目标：
实现审计事件完整落库、哈希链、POST /v1/audit/events 批量上传、WORM/导出和保留期。

范围：
1. 状态机每个转换产生 AuditEvent；字段与 Schema 一致，包含 Subject、Initiator、Target、Approver_Device_UUID、Policy、Certificate_Purpose。
2. 哈希链 Prev_Record_Hash/Record_Hash；离线验签工具。
3. POST /v1/audit/events：批量 ≤500、批次签名校验、幂等、逐事件接收/去重/拒绝。
4. WORM 适配：本地 Postgres + 对象存储（S3 Object Lock 可选）；默认热存 1 年、WORM 7 年可配置。
5. 失败重试与本地缓冲协议（客户端只负责重试）。
6. 不提供用户查询 API；只提供导出/管理 CLI。

非目标：
- 不实现 GUI。
- 不实现会话录制。

验收：
- 事件覆盖所有状态转换；哈希链断裂可检测。
- 重复 batch/event 不重复写入。
- 超过 500 条返回 413。
- WORM 写入失败时批次进入可重试状态。
```

### S8 - Linux headless CLI 与 systemd 信任同步

**开始时机：S5+S6 完成，契约 tag 可用。工作目录：`/workspace/ssh-ca-linux`（新建）。**

```text
【S8：Linux headless CLI 与 systemd 信任同步】

目标：
实现 Linux 无头 CLI：设备注册、证书申请/轮询、DIRECT 连接用证书、CA 公钥/KRL 收敛、systemd 双服务。

范围：
1. 一次 enrollment token 注册，保存 mTLS 证书/device token。
2. 申请证书：生成临时密钥、提交 Subject/Initiator/Target/App_Context、轮询、写入临时文件并退出。
3. DIRECT 场景：调用系统 ssh，证书与临时密钥只在 tmpfs/内存，结束清理。
4. trust sync：拉 bundle/KRL，计算差异，普通权限写候选文件；root helper 原子替换 /etc/ssh/trusted_user_ca_keys 与 revoked_keys，ssh -t/systemctl reload，失败回滚。
5. 任何时刻保留至少一个 ACTIVE；REVOKED 立即移除；DEPRECATED 保留至宽限期。
6. 审计本地缓冲与上传（S7 接口）。
7. systemd timer/service 模板、配置示例、日志。

非目标：
- 不做审批 UI。
- 不做 GUI。
- 不实现 BreakGlass（S12）。

验收：
- 对 mock CA 完成注册→申请→签发→SSH 的 E2E。
- trust sync 失败回滚测试；sshd -t 失败不 reload。
- 普通服务不监听网络；root helper 不接受任意文件路径。
```

### S9 - Windows GUI：CA 核心与证书生命周期

**开始时机：S5 完成，S7 审计接口可用。工作目录：`/workspace/bwssh`。**

```text
【S9：Windows GUI CA 核心与证书生命周期】

目标：
在 bwssh fork 上增加 CA 模式，保留 Bitwarden 非 CA 模式；实现设备注册、临时密钥、申请/轮询、证书安装到 agent。

范围：
1. 抽象 ICredentialProvider：Bitwarden 现有模式 + CA 模式。
2. CA 模式：生成临时 Ed25519 密钥（仅内存/DPAPI 临时保护），提交请求，轮询，证书加入本地 agent；过期/锁定销毁。
3. 设备注册：一次性 token + CSR，保存 mTLS 证书与 device token。
4. App_Context 采集：进程链 + destination；填写 Subject/Initiator/Target/TransportHop。
5. 审计本地缓冲并上传 /v1/audit/events。
6. 现有 Bitwarden 功能不回归；锁定/空闲/锁屏逻辑保持。
7. 只做基础审批 UI 接线，复杂 UX 留给 S10。

非目标：
- 不改 CA 服务。
- 不做 Linux/Android。
- 不做 BreakGlass。

验收：
- 现有 bwssh 测试全绿。
- CA 模式对 mock CA 完成注册→申请→签发→SSH。
- 非 CA 模式行为不变。
- 私钥不落盘、不进入日志。
```

### S10 - Windows 审批 UX、LocalGrant、设备生命周期

**开始时机：S9 完成。工作目录：`/workspace/bwssh`。**

```text
【S10：Windows 审批 UX、LocalGrant、设备生命周期】

目标：
完善 GUI 审批体验：Toast/窗口、Subject/Approver 路由、自己批自己、15s 兜底、LocalGrant、自动签发再认证、60/30 天设备状态。

范围：
1. 待审批列表/详情：Subject、Target、TransportHop、App_Context、风险标记、revision。
2. 审批动作：APPROVE/DENY、Windows Hello 本地门禁 + 设备密钥签名、reason。
3. LocalGrant：1–1440 分钟、默认 15、锁屏/退出/重启清除；自动签发模式需二次确认 + 再认证。
4. 审批设备路由：默认自己；headless 指定设备；15s 后按策略兜底；只 GUI 可审批。
5. 设备状态：last_seen_at/last_approval_at、60/30 天撤权提示与重新指定。
6. 审计上传与本地 JSONL 保留。
7. UI 明确“永久批准 ≠ 永久证书”。

非目标：
- 不改 CA 状态机。
- 不做 Linux/Android。

验收：
- 审批路由、兜底、单设备模式、双人审批测试。
- LocalGrant 锁屏/重启失效测试。
- 非 GUI 设备无法审批。
```

### S11 - Linux GUI + Go daemon

**开始时机：S8 完成，S5/S6 稳定。工作目录：`/workspace/ssh-ca-linux`。**

```text
【S11：Linux GUI + Go daemon】

目标：
Linux 统一一个 Go daemon（agent、证书生命周期、信任同步、审批状态），GUI 作为薄 UI 通过 Unix socket/JSON-RPC 控制。

范围：
1. daemon：设备注册、申请/轮询、证书安装、LocalGrant、审计缓冲、trust sync。
2. GUI：审批列表/详情、Toast/窗口、Subject/Approver、设备状态、LocalGrant 管理、CA 公钥/KRL 状态。
3. 与 headless CLI 共用 daemon；无 GUI 时 daemon 仍可运行。
4. systemd user/service 单元；锁屏/空闲锁定。
5. Windows/Linux 审计字段一致性测试。

非目标：
- 不做 Android。
- 不重复实现 CA 逻辑。

验收：
- 系统 ssh 可通过 daemon agent 使用证书。
- GUI 关闭时 headless 功能正常。
- 审批、LocalGrant、trust sync 与 Windows 行为一致。
```

### S12 - BreakGlass 缓存证书与 Emergency CA

**开始时机：S7+S9 完成。工作目录：CA + clients。**

```text
【S12：BreakGlass 缓存证书与 Emergency CA】

目标：
实现离线预签发缓存证书；Emergency CA 作为可选 v1.1 模块，不阻塞 v1。

范围：
1. CA：certificate_purpose=BREAK_GLASS_CACHE、entitlement、TTL 24h/最大 7d、最多 5 Target、禁止转发扩展。
2. 客户端：专用应急密钥存 OS Keystore/TPM；缓存证书加密保存；在线每 6h 续期，每 24h 再认证。
3. 离线激活：本地再认证 + reason + 显式确认；产生审计事件；联网补传。
4. CA 吊销缓存证书序列号并进入 KRL。
5. Emergency CA：接口与设计骨架，可选实现离线私钥/双人授权；v1 不启用。
6. 审计与 UI 明确“缓存证书”和“Emergency CA”的区别。

非目标：
- 不允许真正的设备自签证书。
- 不允许离线签发普通证书。

验收：
- 断网后可用缓存证书连接目标；TTL 到期后失败。
- 缓存证书被吊销后 KRL 生效。
- 激活需再认证，审计可对账。
```

### S13 - 集成、压测、安全与发布

**开始时机：S9+S10+S11 完成（v1 范围不含 Android；S12 可作为 v1.1）。**

```text
【S13：集成、压测、安全与发布】

目标：
把 CA、Windows GUI、Linux GUI/headless 串成可部署的 v1，完成 E2E、压测、安全检查和发布文档。

范围：
1. docker compose：Postgres、CA、mock KMS/OpenBao、mock IdP、Linux target sshd。
2. E2E：DIRECT、VIA_TRANSPORT_HOP、App_Context 降级、双人审批、单设备模式、设备撤销、KRL、轮换。
3. 压测：20 万设备、1k req/s 峰值、5k audit events/s；bundle 304 命中。
4. 安全：mTLS、token 重放、CSRF?（非浏览器）、私钥不落盘、日志脱敏、fail-closed。
5. 发布：README（项目介绍/部署）、systemd units、安装包、配置样例、升级/回滚。
6. 更新 TODO，把 v1.1 项列出。

非目标：
- 不启动 Android。
- 不实现未确认的新功能。

验收：
- 所有 E2E 通过；压测报告达标。
- 安全 checklist 无高危未关闭项。
- 文档可从零部署。
```

### S14 - Android 完整 SSH 客户端（后置）

**开始时机：S13 发布后，且完成 SSH 库 spike（OpenSSH 证书、终端、Keystore）。**

```text
【S14：Android 完整 SSH 客户端】

目标：
实现 Android GUI 客户端：完整 SSH 终端、CA 证书申请/轮询、审批、设备注册、审计上传。

范围：
1. Kotlin/Compose；SSH 库选型必须先验证 OpenSSH 证书与 Ed25519/ECDSA。
2. Android Keystore 保存设备 mTLS 与应急密钥；生物识别解锁。
3. 设备注册、申请/轮询、证书安装到应用内 SSH。
4. 审批 UI（作为 GUI 审批端）、LocalGrant、审计上传。
5. trust/host key 校验；与 CA bundle 的边界。
6. 与 Windows/Linux 审计字段一致性。

非目标：
- 不做 iOS。
- 不替代 Linux headless。

验收：
- 真实 Android 设备完成注册→申请→审批→SSH。
- 锁屏/生物识别/证书过期行为正确。
- 审计事件字段与桌面端一致。
```

---

## 5. 会话交接模板

每个会话结束时，要求代理输出：

```text
【交接】
- 契约版本：contract-vX.Y.Z
- 改动仓库与分支：
- 新增/修改的接口与字段：
- 数据库迁移：
- 测试命令与结果：
- 未完成项（已写入 TODO.md）：
- 下一个会话的前置条件：
- 需要人工确认的决策：
```

## 6. 并行开发规则

1. **S2/S3/S4 可以并行**，但都必须基于 S1 冻结的接口；不得自行修改接口。
2. **S5 是汇合点**：S2 的设备身份、S3 的策略、S4 的签发必须先在 S5 集成。
3. **S8/S9/S11 可以并行**，但客户端只能依赖 `contract-v1.0.0` 或更新的 tag。
4. 任何一个会话修改契约，必须暂停依赖该字段的会话，先合并契约变更并升级 tag。
5. 跨仓库改动不要放在同一个 PR；契约 PR 先合并，再更新下游。
