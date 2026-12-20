# 审计哈希链、WORM 导出与离线验签规范

> 版本基线：以 [`CONTRACT-VERSION.md` §1](CONTRACT-VERSION.md#1-当前冻结版本) 的规范表为准（本文随 docs-only `contract-v1.5.3` 发布，不修改 wire 契约；wire 仍为 `contract-v1.5.0`）。
> 本文是跨组件规范性说明，**不修改** `api/openapi.yaml`、`schemas/*.schema.json` 或 `models/go/contracts.go`。`schemas/audit-event.schema.json` 与 `schemas/audit-batch.schema.json` 仍是 wire 字段与条件规则的唯一事实源；本文规范 CA 的哈希链、导出文件布局、批成员完整性与离线 verifier 预期。

## 1. 事实源与不可变性

- `Prev_Record_Hash` 与 `Record_Hash` 是 **CA 服务端生成字段**。客户端上传的同名字段仅作为输入噪声，CA 必须忽略客户端值，使用服务端链状态写入/投影；客户端上传值绝不作为篡改证据或前驱哈希。
- `AuditEvent` 不可变。事件行一旦进入哈希链，`chain_seq`、`prev_record_hash`、`record_hash` 与投影后的契约事件不得原地改写。
- 链字段与业务字段分离：内部 outbox 可保留契约 schema 之外的运维字段，但 WORM/SIEM/离线导出必须经过投影，只输出 `schemas/audit-event.schema.json` 允许的字段。
- 所有哈希为小写十六进制 SHA-256；所有时间戳为 UTC；所有 UUID 比较按值进行（大小写拼写不产生两个身份）。

## 2. `Record_Hash` 预像与链规则

### 2.1 规范预像

对一条审计记录 `E`（其投影版本为 `v`，前驱哈希为 `prev`）：

1. 取投影后的契约 `AuditEvent` 对象 `P`（仅包含投影版本 `v` 允许的顶层字段；envelope 字段 `SchemaVersion`、`EventID`、`RequestID`、`EventType`、`EventTime`、`RecordedAt` 由服务端记录提供）。
2. 从 `P` 中**移除** `Record_Hash`；将 `Prev_Record_Hash` 设置为 `prev`（覆盖任何已有/客户端值）。
3. 按 RFC 8785 JCS 等价规则 canonicalize：UTF-8、无 BOM、无多余空白、对象键按 UTF-16 code unit 排序、最小字符串转义且不进行 HTML escaping、数字按 ECMAScript 规则、数组保持顺序、拒绝重复对象键与尾随数据。
4. 计算：

```text
record_hash = lowercase_hex(SHA256(canonical_bytes(P)))
```

`Record_Hash` 永不参与自身预像。`EventTime` / `RecordedAt` 在投影中归一化为 UTC、截断到微秒精度的 `RFC3339Nano`（与 Postgres `timestamptz` 可往返精度一致）。投影后存在的 `Prev_Record_Hash` 与 `Record_Hash` 必须等于对应链列值。

### 2.2 Genesis、连续性与链头

- Genesis 前驱哈希为 64 个小写十六进制零：

```text
0000000000000000000000000000000000000000000000000000000000000000
```

- 第一条记录 `chain_seq = 1`，`prev_record_hash = genesis`；之后 `chain_seq` 严格连续递增，每条记录 `prev_record_hash` 等于上一条的 `record_hash`。
- 并发追加必须串行化到单一链头（例如锁定单行链头/同样事务边界），不得分叉、跳号或重复使用 `chain_seq`。
- `chain_head = {last_seq, last_hash}` 表示当前链尾。仅校验文件内部的连续与哈希不足以发现“尾部被删”；发布/验收门禁必须将验证结果与独立保存的期望链头比较（`expect-head-seq` / `expect-head-hash`），不一致即 fail closed。

### 2.3 Purge anchor / head

清理（purge）只允许删除已发布且连续的**前缀**；存在未发布行或序列空洞时不得越过该位置。

- 持久化 anchor `{start_seq, start_hash}` 表示最早仍存活记录的 `chain_seq` 及其前驱哈希（即最后一条被清理记录的 `record_hash`）；未清理过时为 `{1, genesis}`。
- 清理后 anchor 前移到新的最早存活记录；`last_seq` / `last_hash` 永不重置。整链被清理后，期望头仍为持久化的 `last_seq` / `last_hash`，可由 `{start_seq, start_hash}` 推导（空链头为 `{start_seq - 1, start_hash}`），不得误判为尾部丢失。
- 导出文件头携带本文件的 `start_seq` / `prev_record_hash` 锚点与 `end_seq` / `head_hash` 目标；跨文件验证必须从 anchor 或显式 `--start-seq` / `--start-hash` 开始连续衔接，不能从任意文件“看起来自洽”就通过。
- 不得删除链中间记录后继续导出；中间删除必须被验证器报告为链断裂。

## 3. 投影版本行为

CA 内部 outbox `payload` 可能包含契约之外的运维字段（例如状态、revision、审批信任证据）；导出前必须按版本化 allowlist 投影。投影版本随 wire 契约演进冻结，历史记录永不重新投影：

| `projection_version` | 引入基线 | allowlist 行为 |
|---|---|---|
| `1` | v1.3.0 | 基础 `AuditEvent` 字段 allowlist；不含 v1.4.0 与 v1.5.0 新增字段 |
| `2` | v1.4.0 | 在 `1` 上增加 6 个审批/LocalGrant 字段：`Grant_ID`、`Grant_Type`、`Local_Grant_Status`、`Auto_Sign`、`Approval_Assertion_Verified`、`Approval_Authenticated_At` |
| `3` | v1.5.0（当前） | 在 `2` 上增加 9 个 BreakGlass 激活字段：`Break_Glass_Entitlement_ID`、`Cached_Certificate_Serial`、`Activation_Result`、`Activation_Mode`、`Activation_Reason`、`Failure_Reason`、`Reauthenticated`、`Explicit_Confirmed`、`Reauth_Method` |

规则：

- 新记录持久化当前版本（`3`）；历史记录保留其原始 `projection_version` 与原始 `record_hash`，升级不得重算旧哈希。
- 未知 `projection_version` 必须 fail closed，不得猜测或回退到当前 allowlist。
- 导出文件保存的是**已投影事件**；离线验证器基于导出事件重算 `Record_Hash`，不需要访问 CA 内部 outbox，也不能用新版 allowlist 重新投影历史事件。
- 投影白名单必须与冻结 `schemas/audit-event.schema.json` 保持漂移测试；新增字段只能通过新投影版本与新的契约发布引入。

## 4. WORM 导出目录与文件格式

### 4.1 目录与完整性文件

一个导出目录（WORM 目标）包含：

- `audit-v1-*.jsonl`：不可变导出分片，每个分片一个完整导出单元；
- `<file>.sha256`：每个 JSONL 分片旁路的分离 SHA-256 sidecar，内容首字段为分片文件字节的 64 位小写十六进制 SHA-256；
- `manifest.jsonl`：跨分片、按链位置排序的派生索引，每行一条 JSON（字段至少包含 `file_name`、`sha256`、`format_version`、`source`、`batch_id?`、`device_uuid?`、`start_seq`、`end_seq`、`prev_record_hash`、`head_hash`、`event_count`）。

导出单元：

- 一个设备批次（`POST /v1/audit/events` 的完整 signed batch）对应一个 JSONL 文件，**批次不可拆分**；`event_count` 为该批次实际写入链的事件数（排除 `rejected_event_ids`）。
- CA 自产事件（无设备批次来源）按连续区间写入 `source=CA` 的锚定文件。
- 文件与 sidecar 一旦发布不可修改；重试必须幂等；失败不得发布半批文件。`manifest.jsonl` 是索引，不是权威证据；存在时必须与各文件头及 sidecar 一致，缺失时可由自描述文件头重建，但任何重复批次、重叠区间、缺口或哈希不匹配都必须失败。

### 4.2 JSONL 行格式

第一行为头，`format_version` 固定为 `1`：

- 设备批次头：

```json
{"format_version":1,"record_type":"batch_header","source":"DEVICE",
 "batch_id":"...","device_uuid":"...","batch_hash":"...",
 "canonical_bytes":"<base64 RFC 8785 bytes>",
 "signature":{"algorithm":"ED25519","key_id":"...","signature":"<base64>","batch_hash":"..."},
 "received_at":"...","start_seq":1,"end_seq":500,
 "prev_record_hash":"...","head_hash":"...","event_count":500,
 "rejected_event_ids":["..."]}
```

`rejected_event_ids` 可省略/为空；仅列出按事件拒绝且不进入链的 signed batch 事件 ID。

- CA 锚定头：`record_type="anchor_header"`、`source="CA"`，无批次来源与签名，仅承载 `start_seq`/`end_seq`/`prev_record_hash`/`head_hash`/`event_count` 等锚定信息。
- 后续每行一个事件：

```json
{"record_type":"event","event":{...投影后的 AuditEvent，含 Prev_Record_Hash/Record_Hash...},
 "chain_seq":1,"prev_record_hash":"...","record_hash":"...","batch_id":"..."}
```

事件行不得重复批次 canonical payload；`chain_seq`、`prev_record_hash`、`record_hash` 必须与 `event` 内链字段及头锚点一致，`batch_id` 必须属于文件头批次（CA 事件省略）。

### 4.3 文件级完整性检查

验证器必须校验：

1. 分片原始字节 SHA-256 与 sidecar、`manifest.jsonl` 中 `sha256` 一致；
2. `format_version == 1`，`record_type`/`source` 合法，头必填字段齐全且 `start_seq <= end_seq`、`event_count` 与事件行数一致；
3. 分片内 `chain_seq` 连续、`prev_record_hash` 链接正确、每条 `record_hash` 重算正确、末条哈希等于头 `head_hash`；
4. 批次头 `batch_hash` 等于 `canonical_bytes` 的 SHA-256；`signature.batch_hash` 与 `batch_hash` 一致；`signature.key_id` 等于 `device_uuid`；使用受信任的设备公钥（支持密钥轮换的多候选键）验证分离签名；签名覆盖 **canonical bytes**，不是 hex `batch_hash`；
5. 跨分片顺序连续，`prev_record_hash` 与前一文件 `head_hash` 衔接，无缺口、重叠或重复 `batch_id`；首文件从显式 anchor 或 `{1, genesis}` 开始；
6. 若提供独立期望链头，导出的尾部 `{end_seq, head_hash}` 必须匹配；
7. 遇到旧 T57/T58 格式中带 `batch` 对象的 signed-batch envelope 必须判定为不可验证（`LEGACY_BATCH`），不得降级为“仅链通过”；只有不含 batch provenance 的旧链格式可在显式提供 anchor 时接受。不得自动修复历史不兼容数据。

## 5. 批次成员完整性与 `rejected_event_ids` 重算

`POST /v1/audit/events` 的 canonical payload 为 `{batch_id, device_uuid, sent_at, events}`（`events` 保持 wire order，时间戳归一化为 UTC `RFC3339Nano`，排除 `signature`），按 RFC 8785 JCS canonicalize：

```text
batch_hash = lowercase_hex(SHA256(canonical_bytes))
```

设备签名覆盖 canonical bytes；CA 用认证设备的登记公钥验签。批成员验证规则：

- 事件级 schema/解析失败是整批 `400`；批签名、身份或语义失败是整批 `422`；同一批内/跨批重复 `event_id` 或同 `batch_id` 不同 canonical bytes 是整批冲突（`422`），不写入任何批次或事件，因此不进入 `rejected_event_ids`。
- 已接受 signed batch 的 `events` 必须恰好划分为：**进入哈希链并导出的 accepted 事件** + **`rejected_event_ids` 列出的被拒绝 signed 事件**，两部分互斥且并集等于签名事件集合；每个 signed 事件按规范化身份恰好出现一次（移除服务端链字段并把 `EventTime`/`RecordedAt` 归一化到微秒 UTC 后比较内容）。
- 导出文件不得遗漏任何非 rejected 的 signed 事件，不得包含重复事件、额外事件、与签名内容不匹配的事件，或把 `rejected_event_ids` 中的事件同时写入链。
- `rejected_event_ids` 必须可从 signed canonical bytes 重算验证：
  - 每个 ID 唯一、非空、属于该 signed batch 且在该批中只出现一次；
  - 对应事件必须是 `EventType=BREAK_GLASS_ACTIVATION`；
  - 对应事件必须实际违反时间顺序 `EventTime <= RecordedAt <= batch.sent_at`（按解析后的时间点比较，违规才允许按事件拒绝 `VALIDATION_FAILED`）。
  - 若被列为 rejected 的事件是合法激活事件、非激活事件、未知/重复事件，或存在其他未列出的非法事件，验证必须失败。
- 事件级拒绝不能成为省略已接受 signed 事件的入口：验证器必须同时校验上述分区、数量（`event_count`）与签名覆盖的完整事件列表；仅校验签名或仅校验哈希链均不充分。

## 6. 离线验证器（offline verifier）预期

离线验证器（offline verifier；CA 仓库 `ca-audit-verify` / `ca-audit-export -action verify`）在无网络、无 Postgres、无在线 CA 的条件下运行，至少支持：

```text
ca-audit-verify -input <export.jsonl> -device-public-key <device.pub.pem>
ca-audit-verify -input <export.jsonl> -device-key-dir <dir> ...
ca-audit-verify -input <export.jsonl> -start-seq <n> -start-hash <hex> ...
ca-audit-verify -input <export.jsonl> -expect-head-seq <n> -expect-head-hash <hex> ...
```

- 多设备导出使用设备公钥目录；目录按设备 UUID 解析一个或多个候选公钥（支持轮换），`signature.key_id` 按设备 UUID 查找而非指纹；缺失/不匹配公钥必须显式失败。
- 验证范围必须包含：文件/sidecar 哈希、格式版本、头锚点与字段、事件 schema/规范化身份、`Record_Hash` 预像重算、链连续性与链头、批次 canonical bytes / `batch_hash` / 分离签名、完整批成员划分与 `rejected_event_ids` 合法性重算。
- 离线验证器不得信任 header 中的 `event_count`、`head_hash`、`rejected_event_ids` 等元数据本身，必须基于实际事件与受信任公钥重算；不得吞掉未知字段、重复键或尾随数据。
- 通过时退出码为 `0`；任何一项失败退出码非 `0` 并报告首个可定位错误（文件、行/序号、event_id、失败类别）。验证失败不得输出“verified with warning”。

## 7. 与下游集成的关系

- 契约仓库只规定规范、格式与验证预期；CA 仓库实现导出/验证器与 WORM 保留策略，E2E 验证由 S13 后续票覆盖。
- 下游客户端只产生并签名 `POST /v1/audit/events` 批次；不得自行写入 `Prev_Record_Hash`/`Record_Hash` 或依赖客户端值参与验证。
- 任何 wire 字段变更仍须按 `docs/CONTRACT-VERSION.md` §3 走契约版本升级；本文档的 docs-only 修订不改变既有 schema、样例或 `SchemaVersion=1.0`。
