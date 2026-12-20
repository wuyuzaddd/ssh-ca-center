# 契约版本与下游接入

本文件记录 SSH CA 契约仓库的冻结版本、兼容规则、类型生成命令和下游同步方式。**契约事实源是 `api/openapi.yaml` 与 `schemas/*.schema.json`**；本文与样例不能覆盖它们的定义。

## 1. 当前冻结版本

| 项目 | 值 |
|---|---|
| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |
| wire 契约基线 | `contract-v1.5.0`（OpenAPI/Schema/Go 模型无变化） |
| 产品发布基线 | `v1.0.0`（wire `contract-v1.5.0`，含 S12 BreakGlass） |
| OpenAPI `info.version` | `1.5.0` |
| 审计事件 `SchemaVersion` | `1.0` |
| 设备生命周期事件 `SchemaVersion` | `1.0` |
| CA 公钥 bundle `schema_version` | `1.0` |
| 冻结日期 | 2026-12-16 |
| 路径版本 | `/v1` |

> 本表是产品/wire/docs 版本基线的**唯一规范事实源**。`README.md`、`docs/README.md`、跨组件规范文档与 `specs/` 通过链接引用本表，避免重复维护版本号导致漂移；更新版本时只改本表并在变更摘要记录。

**版本术语统一**：产品 `v1.0.0` 的发布基线是 wire `contract-v1.5.0` 并包含 S12 BreakGlass；`v1.1` 仅指 Emergency CA 等后续产品里程碑，**不是契约版本号**（“S12 可作为 v1.1”为废弃表述）。

`contract-v1.5.3` 是 **docs-only** VMware Linux VM 参考环境与存储/RSS 预算修订 tag：与 `contract-v1.5.0` 相比，`api/openapi.yaml`、`schemas/*.schema.json`、`models/go/contracts.go` 与 `schemas/examples/` 字节完全相同，不新增端点/字段/枚举/错误码，不改变任何 wire 语义或既有样例/反例校验结果。下游沿用 `contract-v1.5.0` 生成的 DTO 即可，只需同步 pin/契约副本/golden 到 `contract-v1.5.3`（S13 T168 / wuyuzaddd/ssh-ca-center#188）。历史 docs-only 版本（`contract-v1.5.2` 分阶段性能基线与 `contract-v1.5.1`）的 wire 文件同样与 `contract-v1.5.0` 字节一致。

冻结后，任何字段、枚举、必填性或语义变更都必须按 §3 的兼容规则升级版本并重新打 tag；docs-only 修订只能通过新的 docs-only tag 发布，不得夹带 wire 变更。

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
python3 scripts/check_docs_baseline.py
python3 scripts/test_check_docs_baseline.py
python3 scripts/test_check_downstream_sync.py
cd models/go && gofmt -l . && go vet ./... && go test ./...
```

`check_docs_baseline.py` 校验本文件§1 规范版本表与跨组件规范文档的结构化关键内容（审计链、安全基线、性能分阶段阶梯/阶段报告规则、发布索引），并用内嵌的 `contract-v1.5.0` SHA-256 清单验证 wire 文件（`api/openapi.yaml`、`schemas/` 递归含 examples、`models/go/contracts.go`）字节一致、无增删改；`test_check_docs_baseline.py` 验证该门禁在 wire 文件被改动/增删或阶段/阈值/版本/环境规则缺失、错误时确实失败且纯文档改动通过。`check_downstream_sync.py` 校验下游契约副本/pin/golden；`test_check_downstream_sync.py` 回归验证版本表解析与 fail-closed 分支。

CI 入口：`.github/workflows/contract-ci.yml`。

## 3. 兼容规则

- **向后兼容（minor）**：新增可选字段、新增响应字段、新增枚举值（客户端必须能处理未知枚举并渲染为 `UNKNOWN`）、新增可选接口。升级 `contract-v1.x.y`。
- **破坏性变更（major）**：删除或重命名字段、改变必填性/类型/含义、删除枚举值、改变认证或错误语义、改变设备 UUID 与证书边界。必须升 `/v2` 或新的 major 契约 tag。
- **docs-only（patch 文档发布）**：仅文档澄清、索引、规范或校验脚本变更，wire 文件字节不变、无行为语义变化；可发布 `contract-v1.x.y` annotated tag，但必须在变更摘要明确标注 docs-only 并列出 wire 无差异证据（本仓库由 `check_docs_baseline.py` 的 SHA-256 清单强制）；tag 必须在 PR 合并后的合并提交上创建，不得指向未合并分支。`v1.0.0` 是产品发布基线，不是当前契约 tag。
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

1. 从本契约仓库检出 `contract-v1.5.3` tag（docs-only；wire 内容与 `contract-v1.5.0` 完全一致）。
2. 运行 `python3 scripts/validate_contract.py`、`python3 scripts/check_links.py`、`python3 scripts/check_docs_baseline.py`、`python3 scripts/test_check_docs_baseline.py` 与 `python3 scripts/test_check_downstream_sync.py`（本地与 CI 相同），确认基线全绿。
3. 按 §4 生成 Go/C# 类型，提交到下游仓库；docs-only 发布无需改变生成模型。
4. 下游只依赖契约字段；不得自行增加未写入 `schemas/` 的 DTO 字段。
5. 下游 CI 固定同一生成器版本，并加入“重新生成无差异”门禁；S13 下游 pin、契约副本与 golden 同步到 `contract-v1.5.3` 由 T168（wuyuzaddd/ssh-ca-center#188）完成，并用 `scripts/check_downstream_sync.py` 校验。
6. 契约升级时先合入本仓库并打 tag，再升级下游依赖；禁止下游先行改字段。docs-only tag 同样先合并后在合并提交上打 annotated tag，下游只同步版本 pin/副本，不得产生/手写新 DTO。

## 6. 变更摘要

### v1.5.3（docs-only）

- **无 wire 变化**：`api/openapi.yaml`（`info.version=1.5.0`）、`schemas/*.schema.json`、`models/go/contracts.go`、`schemas/examples/` 与 `contract-v1.5.0` 字节一致（`scripts/check_docs_baseline.py` 内嵌 `contract-v1.5.0` SHA-256 清单校验包含 examples/ 在内的全部 wire 文件）；既有合法/反例样例与 OpenAPI 校验结果不变；`AuditEvent.SchemaVersion` 保持 `1.0`；不新增端点/字段/枚举/错误码。
- **授权来源**：用户于 2026-12-20 批准 T167 / wuyuzaddd/ssh-ca-center#187 的 docs-only 性能基线修订（wire 不变；下游同步 T168 / wuyuzaddd/ssh-ca-center#188）。
- **参考环境改为 VMware Linux VM（旧 → 新）**：旧 `12 vCPU / 8 GiB RAM / 无 swap + 本地 ZFS /data` → 新单台 Linux x86_64 VM（VMware Workstation 已批准测试 VM `testVM`，VMware 25，**16 个逻辑 x86_64 vCPU / 16 GiB RAM / 无 swap**，本地 **ext4 单文件 VMware VMDK 可用空间 ≥20 GiB**，桥接/低延迟网络）；实测参考 VM 为 16 vCPU（i9-13900HX）/ 15,961 MiB RAM / swap 0 / 单文件 VMware Virtual S ext4 94.9 GiB 根盘（`/dev/sda1`，86–87 GiB 可用），记录 `prep/io-probe.txt`（4 KiB fsync p50 0.627 ms/p95 1.75 ms/max 2.853 ms；256 MiB fdatasync 703.7 MiB/s；4×64 MiB 834.4 MiB/s；8×64 MiB 1,033.3 MiB/s）。阶段报告必须记录 virtualization/storage 偏差与真实 VM/磁盘事实。
- **组件预算（旧 → 新）**：Postgres RSS **3.0 GiB（3,221,225,472 B）→ 3.5 GiB（3,758,096,384 B）**；CPU 预算不变（Postgres 4 / CA 4 / mocks 1 / harness 2 CPU）；OS 与余量 **1 CPU / 1.5 GiB → 5 CPU / 9.0 GiB**；组件合计 **16 vCPU / 16 GiB**；CA 4 CPU/1.5 GiB、mock 1 CPU/0.5 GiB、harness 2 CPU/1.5 GiB 不变。
- **存储预算（旧 → 新）**：staged `S0–S4` 与 legacy `full` profile：Postgres 数据+WAL **≤4 GiB → ≤6 GiB（6,442,450,944 B）**；临时文件保持 **≤1 GiB**；本地总峰值 **≤5 GiB → ≤7 GiB（7,516,192,768 B）**；结束余量保持 **≥2 GiB**。CI 规模 profile 保持 Postgres ≤2 GiB / 临时 ≤0.5 GiB（派生合计 ≤2.5 GiB）；PR smoke 本地峰值保持 ≤0.5 GiB。
- **参考/本地存储路径规则**：VM 本地 ext4 根盘为当前参考存储，本地路径可配置（如 `/home/...`）；legacy `/data` 本地 ZFS 卷继续作为兼容环境被接受；禁止 `/var/tmp`、NAS/SMB 或网络文件系统承载 Postgres 数据/WAL/测试工作/证据；证据保存在本地并记录 SHA-256；阶段报告记录解析后的路径、文件系统类型、实际可用空间、IO 探测与 VM 偏差；不得因虚拟化或存储偏差（包括 legacy ZFS）放宽阈值。
- **不变项**：S0、S1、S2、S3、S4 阶段梯子/设备规模/subject/target 下限、warmup/测量时长/轮次、混合负载显式算术、审计 batch 500/速率、统一硬断言（成功率 ≥99.9%、0 非预期 5xx、交互 p95≤250 ms/p99≤500 ms、审计 p95≤500 ms/p99≤1,000 ms、吞吐 ≥99% 目标、审计 0 丢失/重复/拒绝且导出链/签名验证通过、ETag/304 100% 正确、0 OOM/重启、清理）、耐久性（`synchronous_commit=on`、`full_page_writes=on`、`fsync=on`）、阶段报告/调整/复跑规则全部保持不变。
- **校验与治理**：更新 `scripts/check_docs_baseline.py` 与 `scripts/test_check_docs_baseline.py` 覆盖 `contract-v1.5.3`、VMware VM 参考环境/实测事实、精确字节预算、CI/smoke 存储保留、legacy `/data` ZFS 兼容、历史 v1.5.1/v1.5.2 摘要允许，并拒绝缺/错 VM 环境或预算、活动旧 12C/8G/3 GiB RSS/4 GiB/5 GiB 要求、活动 stale `contract-v1.5.2` 引用与 wire SHA 不匹配；同步更新 `AGENTS.md`、`README.md`、`docs/README.md`、`docs/security-baseline.md`、`docs/security-checklist-evidence.md`、`docs/audit-chain-and-export.md`、`docs/architecture.md`、`docs/release-and-deployment.md`、`docs/zero-to-deploy.md`、`specs/000-project-overall.md`、`TODO.md`；wire SHA-256 清单仍固定 `contract-v1.5.0`。合并后在合并提交上创建 annotated tag `contract-v1.5.3`（不得在功能分支打 tag）。
- **下游同步**：CA/Linux/Windows 仅需把 CI pin、契约 schema/example 副本与 golden 同步到 `contract-v1.5.3`（S13 T168 / wuyuzaddd/ssh-ca-center#188），无客户端 DTO 变化；实现侧按 `docs/performance-baseline.md` 新参考环境/预算补齐 harness 与阶段报告，并复跑 S2 验收。

### v1.5.2（docs-only）

- **无 wire 变化**：`api/openapi.yaml`（`info.version=1.5.0`）、`schemas/*.schema.json`、`models/go/contracts.go`、`schemas/examples/` 与 `contract-v1.5.0` 字节一致（`scripts/check_docs_baseline.py` 内嵌 `contract-v1.5.0` SHA-256 清单校验包含 examples/ 在内的全部 wire 文件）；既有合法/反例样例与 OpenAPI 校验结果不变；`AuditEvent.SchemaVersion` 保持 `1.0`；不新增端点/字段/枚举/错误码。
- **授权来源**：用户于 2026-12-19 批准 T158 / wuyuzaddd/ssh-ca-center#178 的 docs-only 性能基线修订（wire 不变）。
- **性能验收改为分阶段阶梯（S0–S4）**：`docs/performance-baseline.md` 定义 S0 5,000 设备（250 req/s、1,250 audit events/s、batch 500、warmup 30 s、measure 120 s、1 轮）→ S1 20,000 设备（500 req/s、2,500 events/s、30 s/120 s、1 轮）→ **S2 50,000 设备（当前验收目标；1,000 req/s、5,000 events/s、batch 500、60 s/300 s、3 轮均须通过）** → S3 100,000 设备（仅 S2 顺利通过且用户确认后；参数同 S2）→ S4 legacy full 200,000 设备（非阻断 stretch；参数同 S2）。明确混合负载算术（audit POST = audit_events_per_sec / batch_size；interactive = total HTTP − audit POST；六个非审计端点按相对权重 30:30:15:10:10:4 分配），并重定义 CI 规模 profile 为 50,000 设备/250 req/s/1,250 events/s/batch 500/30 s/120 s/1 轮（CI 存储预算 Postgres ≤2 GiB、temp ≤0.5 GiB），PR smoke 保持 1,000 设备/50 req/s/15 s。
- **统一硬断言与原阈值不变**：各阶段沿用同一组硬断言（合法成功率 ≥99.9%、0 非预期 5xx、交互 p95≤250 ms/p99≤500 ms、审计 p95≤500 ms/p99≤1,000 ms、吞吐 ≥ 阶段目标 99%（S0 247.5 req/s/1,237.5 events/s；S1 495/2,475；S2–S4 990/4,950）、审计 0 丢失/重复/拒绝且导出链/签名验证通过、ETag/304 100% 正确并覆盖一次变更、§1.2 组件资源与本地存储预算（PG data+WAL ≤4 GiB/temp ≤1 GiB/总峰值 ≤5 GiB/余量 ≥2 GiB；CI 沿用其存储预算）、0 OOM/重启、清理通过）；warmup 丢弃与测量方法沿用。
- **当前环境规则**：当前验收环境为 12 vCPU/8 GiB/no-swap + 本地 ZFS 卷 `/data`（用户确认无 ext4 SSD）；本地测试数据/证据写入 `/data/sshca-loadtest/{work,evidence}`，**不使用 NAS**，不得使用 `/var/tmp` 或 `/mnt/sshca-nas`；阶段报告记录存储类型/容量/可用空间/IO 探测作为环境偏差，不因 ZFS 放宽阈值；legacy ext4 参考仅为可选/未来、不阻断。
- **阶段报告与调整规则（规范性）**：触发条件为同阶段 ≥2 个针对性修复轮次仍 FAIL、连续 3 次阶段运行所有仍失败关键指标改善 <5%（或无改善）、或确认环境硬约束且无合理优化空间；报告必须包含阶段/commit/contract tag/环境、逐指标目标 vs 实测绝对与相对差距、逐轮证据路径+SHA-256、已尝试修复及每轮效果、根因归因、具体调整建议（指标/规模、旧值→建议新值、数据依据、替代方案）与结论。实现方不得自行下调阈值；任何修改须用户批准新的 docs-only 契约修订并记录旧值/新值/原因。
- **复跑与证据**：性能敏感变更至少重跑 CI 50,000 profile，发布/当前目标验收前运行 S2（3 轮均通过）；S3 需 S2 顺利通过且用户确认；S4 非阻断 stretch；阶段报告与证据归档到 `/data/sshca-loadtest/evidence`（不是 NAS）；未运行 S2/S3/S4 不得声称已通过对应阶段。
- **校验与治理**：更新 `scripts/check_docs_baseline.py` 与 `scripts/test_check_docs_baseline.py` 覆盖 `contract-v1.5.2`、S0–S4 阶段表/阈值/混合负载算术、CI 50k profile、ZFS `/data` 无 NAS 环境规则、阶段报告/调整规则及禁止旧 `contract-v1.5.1`/200k 阻断/NAS 要求；wire SHA-256 清单仍固定 `contract-v1.5.0`；`README.md`、`docs/README.md`、`docs/security-baseline.md`、`docs/security-checklist-evidence.md`、`docs/audit-chain-and-export.md`、`docs/architecture.md`、`docs/release-and-deployment.md`、`docs/zero-to-deploy.md`、`specs/000-project-overall.md`、`AGENTS.md`、`TODO.md` 同步当前版本/基线引用。合并后在合并提交上创建 annotated tag `contract-v1.5.2`（不得在功能分支打 tag）。
- **下游同步**：CA/Linux/Windows 仅需把 CI pin、契约 schema/example 副本与 golden 同步到 `contract-v1.5.2`（S13 T159 / wuyuzaddd/ssh-ca-center#179），无客户端 DTO 变化；实现侧按 `docs/performance-baseline.md` 的分阶段 profile 补齐 harness/阶段报告。

### v1.5.1（docs-only）

- **无 wire 变化**：`api/openapi.yaml`（`info.version=1.5.0`）、`schemas/*.schema.json`、`models/go/contracts.go`、`schemas/examples/` 与 `contract-v1.5.0` 字节一致（`scripts/check_docs_baseline.py` 内嵌 SHA-256 清单校验包含 examples/ 在内的全部 wire 文件）；既有合法/反例样例与 OpenAPI 校验结果不变；`AuditEvent.SchemaVersion` 保持 `1.0`。
- **版本术语统一**：产品 v1.0.0 发布基线 = wire `contract-v1.5.0` 且包含 S12 BreakGlass；`v1.1` 仅指 Emergency CA 等后续产品里程碑，不是契约版本号；移除旧歧义表述。
- **新增跨组件规范性文档**：
  - `docs/audit-chain-and-export.md`：`Record_Hash` 预像（投影后事件移除自身 `Record_Hash`、设置 `Prev_Record_Hash`、RFC 8785 JCS canonicalize 后 SHA-256）、全零 genesis、purge anchor/head、projection 版本 1/2/3 行为、WORM JSONL header/event + manifest/sidecar 格式、批次成员完整性与 `rejected_event_ids` 重算合法性、离线 verifier 预期；明确 `Prev_Record_Hash`/`Record_Hash` 为 CA 服务端生成字段，客户端上传值不具权威性。
  - `docs/performance-baseline.md`：固定 20 万设备数据规模、峰值 1,000 req/s 混合负载、5,000 audit events/s（batch ≤500）、bundle/KRL `If-None-Match`/304 行为；参考环境/资源预算（区分发布参考环境与本地/CI 12C/8G 存储预算、NAS 归档与每轮清理预算）、测量方法、warmup/持续时长、PR smoke/CI 规模/release 全量 profile 与可判定通过/失败阈值（零非预期 5xx、合法成功率、p95/p99、审计零丢失/零重复、304 正确性、资源预算与清理）。
  - `docs/security-baseline.md`：mTLS 适用于已注册客户端接口；enroll 为 HTTPS + 一次性 enrollment token（OpenAPI `bearerFormat: opaque`、非 JWT；预置证书时可同时 mTLS）；admin/device/approver JWT token 最少 claims、过期与重放语义；`deviceToken` 固定 `role=cli`；adminToken 强制 mTLS；非浏览器客户端不引入 CSRF token；私钥不落盘、日志脱敏、fail-closed、内部 `/healthz`·`/readyz`·`/metrics` 边界与核对项。
  - `docs/release-and-deployment.md`、`docs/README.md` 与顶层 `README.md`：跨组件文档索引/职责矩阵、参考部署拓扑、运维与 enrollment 引导路径、CI 门禁（Windows x64/arm64 + Linux；macOS deferred 不声称绿）与人工验收门禁（未执行明确记录）、发布/升级回滚/证据要求。
- **校验与治理**：新增 `scripts/check_docs_baseline.py`（内嵌 `contract-v1.5.0` wire SHA-256 清单与结构化文档检查）及 `scripts/test_check_docs_baseline.py` 并纳入本地与 CI 校验；更新 `TODO.md`、`docs/architecture.md`/`docs/data-dictionary.md` 引用与 `docs/agents/review-checklist.md` 的性能敏感变更复跑基线要求；合并后在合并提交上创建 annotated tag `contract-v1.5.1`。
- **下游同步**：CA/Linux/Windows 仅需把 CI pin、契约 schema/example 副本与 golden 同步到 `contract-v1.5.1`（S13 T149），无客户端 DTO 变化；实现侧按安全基线/审计链/性能基线补齐证据与压测。

### v1.5.0

- **兼容性（additive，带一项条件收紧）**：除下述 `IssuedCertificate.break_glass_entitlement_id` 对既有 `certificate_purpose=BREAK_GLASS_CACHE` 响应新增条件必填（并禁止 `STANDARD`/缺省出现）外，所有既有字段、必填性、枚举值与 `AuditEvent.SchemaVersion=1.0` 保持不变；v1.4.0 的 STANDARD 请求/响应与客户端保持兼容。既有 v1.4.0 `BREAK_GLASS_CACHE` 证书响应若缺少 `break_glass_entitlement_id`，在 v1.5 Schema 下按条件规则拒绝，CA/客户端需同步补齐。不修改 `certificate-request` 既有 `BREAK_GLASS_CACHE` 条件/TTL/单 Principal/禁转发，也不改 `ttl_seconds` required/range/default。
- **BreakGlass entitlement schema**：新增 `schemas/break-glass-entitlement.schema.json`，顶层为 `BreakGlassEntitlementCreateRequest`（`subject_uuid`、1–5 唯一 `target_uuids`、`ttl_seconds` 300–604800、`not_before < not_after` 且窗口 ≤15d/1296000s、`approved_by` 1–256、`reason` 1–1024）；`$defs` 含 `BreakGlassEntitlement`、`BreakGlassEntitlementRevokeRequest`、`BreakGlassEntitlementRevocationResponse`。`entitlement_id` 为 1–128 字符、pattern `^[A-Za-z0-9._:-]+$`；`revoked_at` / `revocation_reason` 为 required 且 nullable，未撤销时为 null，`REVOKED` 时两者非 null；`status` 按当前时间与 `revoked_at` 推导（`REVOKED` 优先于 `EXPIRED`）。
- **BreakGlass 管理 API（OpenAPI 1.5.0）**：新增标签 `BreakGlass` 与三个端点：
  - `POST /v1/break-glass/entitlements`（`mtls+adminToken`，必填 `Idempotency-Key`，201 返回 `BreakGlassEntitlement`）；
  - `GET /v1/break-glass/entitlements/{entitlement_id}`（`mtls+deviceToken` 且设备 Subject 匹配，或 `mtls+adminToken` 任意；未知/不匹配 404，返回裸 `BreakGlassEntitlement`）；
  - `POST /v1/break-glass/entitlements/{entitlement_id}/revoke`（`mtls+adminToken`，必填 `Idempotency-Key`，200 返回 `{entitlement, revoked_cache_certificates}`）。
  使用标准 Problem schema：创建 `400/401/403/409/422/429/503`、查询 `400/401/403/404/429/503`、撤销 `400/401/403/404/409/422/429/503`（对应 code 见下）。幂等规则为同 key+同体回放已存结果（创建重放 201、撤销重放 200，含已撤销后）、同 key 不同体 409 `IDEMPOTENCY_CONFLICT`、已撤销后新 key 再撤销 409 `BREAK_GLASS_ENTITLEMENT_ALREADY_REVOKED`。`adminToken` 说明明确高权限操作由 CA 记录内部管理审计（不写入 v1.5 `AuditEvent`）。
- **Problem 错误码新增**：`BREAK_GLASS_ENTITLEMENT_NOT_FOUND`（404）、`BREAK_GLASS_ENTITLEMENT_ALREADY_REVOKED`（409）、`BREAK_GLASS_ENTITLEMENT_INVALID`（422）、`BREAK_GLASS_ENTITLEMENT_EXPIRED`（422）、`BREAK_GLASS_ENTITLEMENT_REVOKED`（422）、`BREAK_GLASS_TARGET_NOT_ALLOWED`（422）。
- **AuditEvent 单激活事件**：`EventType` 新增 `BREAK_GLASS_ACTIVATION`，`Request_Origin` 新增 `BREAK_GLASS`，`SchemaVersion` 保持 `1.0`。新增可选/条件字段：`Break_Glass_Entitlement_ID`、`Cached_Certificate_Serial`、`Activation_Result`（`SUCCEEDED|FAILED`）、`Activation_Mode`（`OFFLINE`）、`Activation_Reason`、`Failure_Reason`、`Reauthenticated`、`Explicit_Confirmed`、`Reauth_Method`（`AuthMethod` 且非 `LOCAL_GRANT`）。激活事件条件必填 `Certificate_Purpose=BREAK_GLASS_CACHE`、`Request_Origin=BREAK_GLASS`、`Activation_Mode=OFFLINE`、`Break_Glass_Entitlement_ID`、`Cached_Certificate_Serial`、`PublicKey_Fingerprint_SHA256`、`Activation_Result`、`Activation_Reason`、`Reauthenticated`、`Explicit_Confirmed`；禁止 `Certificate_Serial`；所有 BreakGlass 专用字段与 `Request_Origin=BREAK_GLASS` 在非激活事件禁止。`SUCCEEDED` 要求布尔均为 true、`Reauth_Method` 非 `LOCAL_GRANT` 且无 `Failure_Reason`；`FAILED` 要求 `Failure_Reason`，且 `Reauthenticated=true` 时要求 `Reauth_Method`。`Failure_Reason` 仅 `FAILED` 允许。
- **激活时间校验**：`RequestID` 为原缓存证书请求 ID；`EventTime` 为激活/失败发生时间（允许历史时间），`RecordedAt` 为本地写入时间，batch `sent_at` 为上报时间。CA 校验 `EventTime <= RecordedAt <= batch.sent_at`；违规按事件拒绝：202 receipt 中 `rejected[].code=VALIDATION_FAILED`，message 指明 `EventTime/RecordedAt/sent_at`。不要求逐事件签名，由 batch 设备签名覆盖；客户端不产生 approval/grant 审计。
- **缓存证书语义与 status**：`IssuedCertificate` 新增可选 `break_glass_entitlement_id`（共享 `$defs/EntitlementId`：≤128，pattern），`certificate_purpose=BREAK_GLASS_CACHE` 时必填，`STANDARD`/缺省时禁止；不新增 cache 列表/续期端点/`replaces_request_id`。有效缓存请求受策略 `break_glass_allowed` 与 entitlement `ACTIVE`/Subject/Target/TTL/窗口约束；`required_approvals` 不阻塞缓存证书；证书 `ttl_seconds` 客户端/策略默认 `86400`、policy `break_glass_ttl_cap_seconds` 默认 `86400`（最大 604800），且 `not_after <= entitlement.not_after`。续期复用 `POST /v1/certificates`；entitlement 撤销把未过期缓存证书序列号加入 KRL，过期停止续期，设备撤销沿用 `clear_break_glass_cache`。
- **Emergency CA 延后**：Emergency CA 不进入 v1.5/v1，无端点；仅作为产品 v1.1 里程碑的可选后续（不是契约版本号；未来启用需单独契约/tag）记录于 `TODO.md`。
- **下游同步**：CA 需实现 entitlement 持久化/幂等/状态推导、错误码、缓存证书签发/6h 续期/撤销 KRL 联动、激活事件 ingest 与时间校验；Windows/Linux 客户端需接入管理/查询 API、实现专用应急密钥缓存、6h 续期/24h 再认证、离线激活 UI 与审计补传，并停止产生 approval/grant 审计；各端重新生成 Go/C# 类型（Android 后置）。合并后打 annotated tag `contract-v1.5.0`。

### v1.4.0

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
