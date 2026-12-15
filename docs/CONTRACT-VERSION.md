# 契约版本与下游接入

本文件记录 SSH CA 契约仓库的冻结版本、兼容规则、类型生成命令和下游同步方式。**契约事实源是 `api/openapi.yaml` 与 `schemas/*.schema.json`**；本文与样例不能覆盖它们的定义。

## 1. 当前冻结版本

| 项目 | 值 |
|---|---|
| 契约 tag | `contract-v1.4.0` |
| OpenAPI `info.version` | `1.4.0` |
| 审计事件 `SchemaVersion` | `1.0` |
| 设备生命周期事件 `SchemaVersion` | `1.0` |
| CA 公钥 bundle `schema_version` | `1.0` |
| 冻结日期 | 2026-12-15 |
| 路径版本 | `/v1` |

冻结后，任何字段、枚举、必填性或语义变更都必须按 §3 的兼容规则升级版本并重新打 tag。

## 2. 事实源与校验

优先级从高到低：

1. `api/openapi.yaml`：HTTP 方法、路径、认证、响应、错误码。
2. `schemas/*.schema.json`：请求/响应/审计事件的机器可校验定义。
3. `models/go/contracts.go`：Go 语言映射；必须与上述契约逐字段一致。
4. `docs/data-dictionary.md`、`docs/architecture.md`、`GLOSSARY.md`：业务语义与设计说明。
5. `schemas/examples/`：合法/反例，用于回归校验。

本地校验：

```bash
python3 scripts/validate_contract.py
python3 scripts/check_links.py
cd models/go && gofmt -l . && go vet ./... && go test ./...
```

CI 入口：`.github/workflows/contract-ci.yml`。

## 3. 兼容规则

- **向后兼容（minor）**：新增可选字段、新增响应字段、新增枚举值（客户端必须能处理未知枚举并渲染为 `UNKNOWN`）、新增可选接口。升级 `contract-v1.x.y`。
- **破坏性变更（major）**：删除或重命名字段、改变必填性/类型/含义、删除枚举值、改变认证或错误语义、改变设备 UUID 与证书边界。必须升 `/v2` 或新的 major 契约 tag。
- **路径版本**：`/v1` 内不得删除或改义字段；`schema_version` / `SchemaVersion` / `schema_version` 独立于 tag，用于离线数据校验。
- **审计字段命名**：HTTP 字段为 `snake_case`；`audit` 对象及审计事件保留规范 PascalCase/下划线拼写，这是唯一例外。
- **不可变安全约束**：
  - 设备 UUID 不得写入证书 Principal、KeyID 或 Comment。
  - 只有 GUI 客户端可审批；`LINUX_HEADLESS` 不得拉取待审批或决策。
  - 离线不得签发新证书；BreakGlass 只能使用预签发缓存证书。

契约变更必须同步完成：

1. 修改 `api/openapi.yaml`、受影响的 `schemas/*.schema.json`、`models/go/contracts.go` 与 `schemas/examples/`。
2. 更新 `docs/data-dictionary.md`、必要时更新 `docs/architecture.md` / `GLOSSARY.md`。
3. 运行 §2 的全部校验。
4. 更新本文件的版本表与下游接入说明。
5. 打新 tag，再通知 CA/Windows/Linux/Android 仓库升级。

## 4. 类型生成命令

下游仓库不得手写与契约不一致的 DTO。优先从 OpenAPI 生成；生成结果进入下游仓库的 `generated/` 或等价目录，并纳入下游 CI 的“重新生成无差异”检查。

以下命令固定 OpenAPI Generator 版本，避免不同机器生成结果漂移。需要 Docker；在契约仓库根目录执行。输出目录按下游仓库自行调整，不要提交到本契约仓库。

### 4.1 Go（CA 与 Linux daemon/CLI）

```bash
docker run --rm \
  -u "$(id -u):$(id -g)" \
  -v "$PWD:/local" \
  openapitools/openapi-generator-cli:v7.10.0 generate \
  -i /local/api/openapi.yaml \
  -g go \
  -o /local/.generated/go-contract \
  --global-property=models,modelDocs=false,modelTests=false \
  --additional-properties=packageName=contract
```

将 `.generated/go-contract` 中的模型复制/提交到下游仓库（例如 `internal/contract/`），并保留生成器版本与命令。

### 4.2 C#（Windows GUI / 后续 Linux GUI）

```bash
docker run --rm \
  -u "$(id -u):$(id -g)" \
  -v "$PWD:/local" \
  openapitools/openapi-generator-cli:v7.10.0 generate \
  -i /local/api/openapi.yaml \
  -g csharp \
  -o /local/.generated/csharp-contract \
  --global-property=models,modelDocs=false,modelTests=false \
  --additional-properties=packageName=SshCa.Contract
```

生成模型放入 `bwssh`（及后续 Linux GUI）的契约项目；不要修改生成文件。字段映射以生成的 `JsonPropertyName` 为准。

### 4.3 Kotlin（Android，待办）

Android 客户端在 S14 前不启动，Kotlin 生成方式留待 SSH 库选型与 Android 工程确定后补齐。候选命令为同一生成器的 `-g kotlin`，但在确定包名、序列化库（kotlinx.serialization / Moshi）与 Android Keystore 边界前，不得手写一套“临时 Kotlin DTO”。见 `TODO.md`。

### 4.4 生成结果校验

下游 CI 应执行：

```bash
# 重新生成到临时目录后与已提交文件比较；无差异才通过。
# 具体路径按下游仓库约定替换。
diff -ru generated/ .generated/...
```

## 5. 下游接入步骤

1. 从本契约仓库检出 `contract-v1.4.0` tag。
2. 运行 `python3 scripts/validate_contract.py`，确认基线全绿。
3. 按 §4 生成 Go/C# 类型，提交到下游仓库。
4. 下游只依赖契约字段；不得自行增加未写入 `schemas/` 的 DTO 字段。
5. 下游 CI 固定同一生成器版本，并加入“重新生成无差异”门禁。
6. 契约升级时先合入本仓库并打 tag，再升级下游依赖；禁止下游先行改字段。

## 6. v1.4.0 变更摘要

- **Additive only**：所有既有字段、必填性、枚举值与 `SchemaVersion=1.0` 保持不变；v1.3.0 客户端仍可通过校验。
- **AuditEvent 新增可选字段**：`Grant_ID`（Uuid）、`Grant_Type`（enum `LOCAL_GRANT`）、`Local_Grant_Status`（`^(VERIFIED|REJECTED:[A-Z0-9_]+)$`）、`Auto_Sign`（boolean）、`Approval_Assertion_Verified`（boolean）、`Approval_Authenticated_At`（Timestamp）。`EventType` 不新增 `LOCAL_GRANT` / `AUTO_SIGN` 值。
- **审计条件规则（仅向前规则）**：
  - `Grant_ID` 存在 → `Grant_Type` 与 `Local_Grant_Status` 必填。
  - `Auto_Sign=true` → `EventType=APPROVAL_GRANTED`、`Grant_ID`、`Grant_Type=LOCAL_GRANT`、`Local_Grant_Status=VERIFIED`、`Approval_Method=LOCAL_GRANT`。
  - `Local_Grant_Status=REJECTED:<REASON>` → `Grant_ID`、`Grant_Type=LOCAL_GRANT`、`EventType=ISSUANCE_FAILED`，且 `Auto_Sign` 不能为 `true`。
  - 不新增 `Approval_Method=LOCAL_GRANT → Auto_Sign=true` 反向规则，保证 v1.3.0 遗留 `LOCAL_GRANT` 审计事件仍可校验。
  - `Approval_Assertion_Verified` / `Approval_Authenticated_At` 仅用于人类审批方法；`LOCAL_GRANT` 省略。
- **审计事实源**：CA 是 LocalGrant / auto-sign 审批审计的唯一事实源；客户端不再产生 approval/grant 审计事件。
- **设备生命周期事件流**：新增 `schemas/device-lifecycle-event.schema.json`（`SchemaVersion=1.0`，`DEVICE_ENROLLED` / `DEVICE_REVOKED` / `APPROVAL_CAPABILITY_REVOKED`，严格可选 `Details`）与 `$defs.DeviceLifecycleEventList`；新增 `GET /v1/devices/{device_uuid}/events`（`limit` 1–200 默认 50、`cursor`、newest first，非法 `limit`/游标返回 400）。独立于证书 `AuditEvent`。
- **设备状态接口**：新增 `schemas/device-status.schema.json` 与 `GET /v1/devices/{device_uuid}`（裸 `DeviceStatus` 对象，`revision` 供乐观 UI，时间字段可空，阈值默认 60 天/30 天；不提供心跳写入接口）。
- **设备接口认证**：两个 GET 接口均为 `{mtls+deviceToken}` 或 `{mtls+adminToken}`；设备令牌只能查自身（非自身返回 404），管理令牌可查任意设备；标准 `400/401/403/404/429/503`。
- **LocalGrant 限制说明**：1–1440 分钟、默认 15、最大 24h；锁屏/退出/重启清除；启用 auto-sign 需二次确认 + 再认证，解锁/恢复再认证（不要求每次签发再认证）；CA 验签器需强制 `0 < expires_at - issued_at <= 24h`（CA 实现跟进）。
- **下游同步**：CA 与 Windows/Linux/Android 需重新生成 Go/C# 类型（Android 后置），CA 实现新审计字段/条件校验、设备状态与事件接口、LocalGrant 24h 上限校验；客户端停止产生 approval/grant 审计事件，接入设备状态/事件接口，并实现 LocalGrant 清除与再认证行为。

### v1.3.0

- 规范性澄清 `AuditEventBatch` 的 canonicalization：payload 仅 `{batch_id,device_uuid,sent_at,events}`，签名排除，events 保持 wire order，时间戳 UTC `RFC3339Nano`，canonical JSON 采用 RFC 8785 JCS 等价规则。
- `batch_hash = SHA256(canonical_bytes)`；设备签名覆盖 canonical bytes，不是 hex hash。同一 batch/event 的不同内容按冲突处理。
- 下游同步：CA 与 Windows/Linux/Android 审计上传端必须按同一 canonicalization 实现。

### v1.2.1

- `AuthMethod` 新增向后兼容枚举 `LOCAL_GRANT`：仅用于零审批 auto-sign 的 `APPROVAL_GRANTED` 审计，使用请求 Subject/设备、`LOCAL_GRANT` 与 `ApprovedAt`；客户端不得在 `ApprovalDecisionRequest.approver.auth_method` 中发送该值。
- 下游同步：CA/Windows/Linux/Android 更新枚举映射；未知枚举仍渲染为 `UNKNOWN`。
- `AuditEvent.SchemaVersion` 保持 `1.0`。

### v1.2.0

- `AuditEvent.EventType` 新增向后兼容枚举值 `APPROVAL_ROUTING_DENIED`：记录 decide-time 审批路由/eligibility 拒绝，不改变申请状态，不复用 `APPROVAL_DENIED`。
- 新增全局 optional 字段 `AttemptedAt`（timestamp）与 `Routing_Denial_Reason`（string ≤64，pattern `^[A-Z][A-Z0-9_]{1,63}$`，稳定机器码）。`APPROVAL_ROUTING_DENIED` 事件要求 `Approver_UUID`、`Approver_Account`、`Approver_Device_UUID`、`Approval_Method`、`AttemptedAt`、`Routing_Denial_Reason`；不使用 `ApprovedAt`/`Decision_Reason`。
- 仅 decide-time 每次 attempt 发一条事件；pending list 静默过滤，不发事件、不写 routing-denial 日志；单条 detail 只写日志。
- 兼容性：既有字段的必填性/类型不变，未删除枚举值；`AuditEvent.SchemaVersion` 仍为 `1.0`。下游必须把未知枚举渲染为 `UNKNOWN`。

### v1.1.3

- 文档澄清（对已强制执行行为的说明，不是新行为）：LocalGrant canonical payload 的 `issued_at` / `expires_at` 使用 UTC `time.RFC3339Nano`；`+00:00` 与固定 3/6/9 位小数不是 canonical。
- 文档澄清：v1 设备令牌必须匹配 `Initiator_UUID`；`VIA_TRANSPORT_HOP` 的 `TransportHop_UUID` 必须解析到已登记设备且 hostname 一致，`TransportHop_IP` 走 §3.5 校准（不要求与注册表相等）；v1 不支持 hop-auth。

### v1.1.2

- `RiskFlag` 新增向后兼容枚举值 `IP_AMBIGUOUS`：与 `SOURCE_IP_MISMATCH` 一起标记无法判定的公网/私网/VPN 冲突，并提高风险等级。下游必须把未知枚举渲染为 `UNKNOWN`。
- 补全审批断言 canonical payload 文档：`request_id + "\n" + decimal(expected_revision) + "\n" + decision`（UTF-8，无结尾换行）。`approver.assertion` 仍为可选；CA 是否强制由策略 `require_approval_assertion`（默认 `true`）决定。

### v1.1.1

- 修正 OpenAPI TTL prose：STANDARD 默认 300s、最大 3600s（Schema 已是该值）。

### v1.1.0


- 新增可选 `local_grant` 对象：绑定设备、进程、Target、Principal、公钥指纹、有效期和设备签名。
- 新增审计 IP 校准字段：`Declared_Initiator_IP`、`Declared_TransportHop_IP`、`Observed_Source_IP`、`Effective_Public_IP`、`IP_Resolution`、`Declared_IP_Class`、`Observed_IP_Class`。
- 标准证书 TTL 明确为默认 300s、最大 3600s（以 Schema 为准）。

## 7. 已知边界

- 本仓库不实现 CA 服务或任何客户端；只提供契约、文档、样例和 Go 模型。
- 冻结前已移除旧 `Forwarder` 命名：`Attestation.signer` 使用 `TRANSPORT_HOP_AGENT`，契约中不得再出现 `FORWARDER_AGENT`。
- OpenAPI Generator 对 OpenAPI 3.1 / JSON Schema 2020-12 的支持以固定版本为准；若下游工具链暂不支持条件 Schema，条件规则仍由独立 JSON Schema 与服务端校验执行，不得删除约束语义。
- OpenAPI Generator `v7.10.0` 尚未识别 OpenAPI 3.1 的 `type: mutualTLS`，生成模型时会打印 `Unknown type 'mutualTLS'` 日志，但命令退出码为 0 且模型文件正常生成。这是生成器限制，不代表契约错误；不得为了消除该日志而把 mTLS 安全方案改成语义错误的 `http`/`oauth2`。
- 当前 Go 模型为契约映射与文档用途；下游若使用生成类型，以生成结果为准，但仍须通过同一契约校验。
