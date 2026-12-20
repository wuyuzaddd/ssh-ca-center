# 性能与容量验收基线（分阶段 S0–S4）

> 版本基线：以 [`CONTRACT-VERSION.md` §1](CONTRACT-VERSION.md#1-当前冻结版本) 的规范表为准（本文随 docs-only `contract-v1.5.3` 发布，不改变 wire 契约；wire 仍为 `contract-v1.5.0`，OpenAPI/Schema/Go 模型/样例字节不变）。
> 本文固定分阶段验收阶梯 S0–S4、当前验收目标 S2（50,000 设备）、混合负载显式算术、VMware Linux VM 参考环境与本地存储规则、测量方法、统一硬断言、阶段报告/升级与调整规则。CA 仓库的压测 harness、PR CI 轻量 smoke、CI 50,000 设备规模中等负载与发布前阶段验收必须以本文为唯一验收依据，不得用内部微基准替代外部 HTTP/mTLS 证据。

## 1. 固定数据规模、参考部署环境与存储预算

### 1.1 数据规模与阶段阶梯（S0–S4）

- 阶段阶梯固定为 **S0 5,000 → S1 20,000 → S2 50,000 → S3 100,000（仅 S2 顺利通过且用户确认后）→ S4 200,000（legacy full，非阻断 stretch）**。**当前开发/验收目标为 S2（50,000 设备）**；S0/S1 是进入 S2 前的回归阶梯；S3 仅在 S2 顺利通过（3 轮均通过且无调整/豁免）并经用户明确确认后才启用；S4 保留旧 200,000 设备/1,000 req/s/5,000 events/s 的 legacy `full` 参数作为**非阻断 stretch**，未执行或未通过不阻断 S13 发布，也不得声称已通过。
- 各阶段设备数据必须全量预置（`devices` 包含唯一 `device_uuid`、Subject 绑定、客户端类型、有效 mTLS 证书/密钥材料与设备签名公钥）；Subject/Target 下限见阶段阶梯表，以覆盖审批路由、`DIRECT` / `VIA_TRANSPORT_HOP` 元数据与按 Subject/Target 查询/校验路径。
- 预置 CA 公钥 bundle（至少一个 `ACTIVE` key）与 KRL；预置审计链与导出状态；所有签名/吊销/授权前置数据在正式测量前准备好。
- 负载必须通过真实 HTTPS + mTLS 访问真实 CA 进程与真实 Postgres；不得用内存 store 或直接函数调用替代。批量审计事件通过 `POST /v1/audit/events` 上传，批次大小固定为 500（≤500）。

**阶段阶梯参数表（固定，下游 harness 必须按此实现）：**

| 阶段 | 定位/门禁 | 已注册设备 | 至少 Subject | 至少 Target | 总 HTTP req/s | 审计 events/s | 批次大小 | 审计 POST req/s | 交互总 req/s | 交互端点速率（30:30:15:10:10:4） | Warmup | 测量 | 轮次 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| S0 | 起步/回归阶梯 | 5,000 | ≥500 | ≥250 | 250 | 1,250 | 500 | 2.5 | 247.5 | 75 / 75 / 37.5 / 25 / 25 / 10 | 30 s | 120 s | 1 |
| S1 | 中间阶梯 | 20,000 | ≥2,000 | ≥1,000 | 500 | 2,500 | 500 | 5 | 495 | 150 / 150 / 75 / 50 / 50 / 20 | 30 s | 120 s | 1 |
| S2 | **当前验收目标（50,000 设备）** | 50,000 | ≥5,000 | ≥2,500 | 1,000 | 5,000 | 500 | 10 | 990 | 300 / 300 / 150 / 100 / 100 / 40 | 60 s | 300 s | 3 |
| S3 | 仅 S2 顺利通过且用户确认后 | 100,000 | ≥10,000 | ≥5,000 | 1,000 | 5,000 | 500 | 10 | 990 | 300 / 300 / 150 / 100 / 100 / 40 | 60 s | 300 s | 3 |
| S4 | legacy full；**非阻断 stretch** | 200,000 | ≥20,000 | ≥10,000 | 1,000 | 5,000 | 500 | 10 | 990 | 300 / 300 / 150 / 100 / 100 / 40 | 60 s | 300 s | 3 |

- S0/S1 每阶段执行 1 轮；S2/S3/S4 每轮都须通过第 4 节全部硬断言，任一轮失败即该阶段失败，不得以平均值或跳过轮次替代逐轮判定。
- S2/S3/S4 的每轮测量前执行 60 s warmup（同 profile，统计丢弃），连续执行 3 轮独立测量；S0/S1 每轮测量前执行 30 s warmup（统计丢弃）。
- **当前目标 S2** 的 50,000 设备/1,000 req/s/5,000 events/s、3 轮均通过是 S13 当前验收口径；S3 的 100,000 设备与 S4 的 200,000 设备不自动成为阻断门槛，升级/执行前须满足上述门禁与用户确认规则。任何阶段都沿用第 4 节同一组硬断言，不因阶段规模较小或环境/存储类型（如 legacy ZFS）放宽阈值。

### 1.2 参考部署环境与执行存储预算

计算与内存规格（发布参考环境）：单台 Linux x86_64 虚拟机，在 **VMware Workstation**（已批准测试 VM：`testVM`，VMware 25）上运行，**16 个逻辑 x86_64 vCPU、16 GiB RAM、无 swap**，本地 **ext4 单文件 VMware VMDK**（可用空间 **≥ 20 GiB**），桥接/低延迟网络；CA 进程 `GOMAXPROCS=4` 等资源归属见下表。参考环境不包含额外反向代理；CA 直接绑定本机 HTTPS 监听。所有进程与内存可通过 cgroup/`taskset`/`GOMAXPROCS` 限制；测量开始时确认无其他重负载进程。每份阶段报告必须记录实际虚拟机/磁盘事实（hypervisor、CPU/RAM/swap、磁盘型号/路径/容量/可用空间）与相对参考环境的虚拟化/存储偏差。

**当前实测参考 VM/磁盘事实（T164 VM trial，2026-12-20 实测）：** 16 vCPU（i9-13900HX）/ **15,961 MiB** RAM / swap 0（`swapoff`）/ 单文件 VMware Virtual S ext4 94.9 GiB 根盘（`/dev/sda1`，86–87 GiB 可用）；`prep/io-probe.txt`：4 KiB fsync n=100 p50 **0.627 ms**、p95 1.75 ms、max 2.853 ms；256 MiB fdatasync **703.7 MiB/s**；4×64 MiB concurrent 834.4 MiB/s；8×64 MiB 1,033.3 MiB/s（早先 ad-hoc 探测 0.468 ms / 734–1,075 MiB/s 亦观测到；以本 trial 产物值为规范引用）。

**参考与本地存储路径规则（用户确认）：** VM 本地 ext4 根文件系统/磁盘为当前参考存储；本地路径可配置（例如 `/home/<user>/sshca-loadtest/work` 与 `/home/<user>/sshca-loadtest/evidence`，阶段报告记录解析后的绝对路径）。**legacy `/data` 本地 ZFS 卷继续作为兼容环境被接受**（若使用，沿用 `/data/sshca-loadtest/{work,evidence}`）。**禁止**将 Postgres 数据/WAL、测试工作数据或证据放到 `/var/tmp`、NAS/SMB 或任何网络文件系统（不得使用 `/mnt/sshca-nas`）；证据必须保存在本地并记录 SHA-256 哈希。每份阶段报告必须记录解析后的本地路径、文件系统类型、实际容量、可用空间与基础 IO 探测结果，以及 VM/存储环境偏差（environment deviation）；**不得因虚拟化、存储类型（包括 legacy ZFS）或其他环境偏差放宽第 4 节任何断言或阈值**。

| 组件 | 资源预算（上限） | 说明 |
|---|---|---|
| Postgres | 4 CPU / 3.5 GiB RSS（3,758,096,384 B） | 本地实例；`max_connections ≤ 200`；数据/WAL 在本地 ext4 路径（legacy `/data` ZFS 兼容） |
| CA 服务（单副本） | 4 CPU / 1.5 GiB RSS | Go 进程，`GOMAXPROCS=4`；直接终结 TLS；signer 使用参考 compose 的本地/mock 签名后端，不引入公网/真实 KMS 延迟 |
| mock 服务（KMS/OpenBao/IdP） | 1 CPU / 0.5 GiB RSS 合计 | 仅用于验收，不进入生产契约 |
| 压测 harness | 2 CPU / 1.5 GiB RSS | 外部 HTTP/mTLS 客户端，记录逐请求结果 |
| OS 与余量 | 5 CPU / 9.0 GiB RSS | 总内存预算 = 16.0 GiB，不得 OOM |
| 合计 | 16 vCPU / 16.0 GiB RAM | 组件与 OS/余量合计等于 VM 参考规格 |

**执行存储预算（按环境区分）：**

| 执行环境 | 本地存储要求 / 峰值预算 | 说明 |
|---|---|---|
| 当前参考验收环境及 staged S0–S4 / legacy full profile（VMware Linux VM，16 vCPU/16 GiB，本地 ext4 VMDK） | Postgres 数据+WAL **≤ 6 GiB（6,442,450,944 B）**；临时文件/临时密钥/进程日志/本地暂存 **≤ 1 GiB**；本地合计峰值 **≤ 7 GiB（7,516,192,768 B）**，结束余量 **≥ 2 GiB** | 本地路径可配置于 ext4 根盘（如 `/home/<user>/sshca-loadtest/{work,evidence}`）；记录解析后的绝对路径、文件系统类型、容量、可用空间、基础 IO 探测与 VM/存储偏差；禁止 `/var/tmp`、NAS/SMB/网络文件系统；不得因偏差放宽阈值 |
| legacy `/data` 本地 ZFS 兼容环境 | 同参考预算：Postgres 数据+WAL **≤ 6 GiB**；临时文件 **≤ 1 GiB**；本地合计峰值 **≤ 7 GiB**；结束余量 **≥ 2 GiB** | 兼容接受；若使用写入 `/data/sshca-loadtest/{work,evidence}`；不因 ZFS 放宽阈值；报告记录存储类型/容量/可用空间/IO 探测作为环境偏差 |
| CI 规模 profile（50,000 设备中等负载） | Postgres 数据+WAL **≤ 2 GiB**；临时文件 **≤ 0.5 GiB**；派生合计峰值 **≤ 2.5 GiB** | 报告/导出上传 CI artifact；记录 runner 实际硬件与存储类型；不得静默放宽阈值 |
| PR CI 轻量 smoke | 本地峰值 **≤ 0.5 GiB** | 结束后清理临时 DB/密钥/日志 |

- 资源预算按整个测量窗口的持续峰值 RSS/CPU 统计；任何组件超过预算、进程重启或 OOM 均判定失败。
- 参考 VM 与 legacy `/data` ZFS 兼容环境的虚拟化/存储类型/容量/可用空间/基础 IO 探测及与参考环境的偏差必须写入阶段报告；偏差不是降低阈值的理由。

### 1.3 数据与清理预算

- 单轮阶段 profile 的本地盘数据上限：按阶段预置设备基础数据 + 本轮成功审计事件（S0：120 s × 1,250 = 150,000 条；S1：120 s × 2,500 = 300,000 条；S2/S3/S4：300 s × 5,000 = 1,500,000 条；CI 50,000 规模：120 s × 1,250 = 150,000 条），通过 `max_wal_size`/checkpoint 与轮次间清理把 Postgres 数据+WAL 控制在 §1.2 预算内（当前参考 VM 本地环境 ≤ 6 GiB；legacy `/data` ZFS 兼容环境同样 ≤ 6 GiB；CI profile ≤ 2 GiB）。
- 每轮结束（或开始下一轮前）必须：① 将本轮 WORM JSONL/manifest/sidecar、机器可读报告与关键日志归档到解析后的本地证据目录（例如 `/home/<user>/sshca-loadtest/evidence`，或 legacy `/data/sshca-loadtest/evidence`；CI 使用 artifact）并校验 SHA-256；② 清理本轮审计事件/outbox/临时导出与本轮临时暂存状态（可保留阶段设备基础数据，但须 `VACUUM` 或重建临时数据目录使本地占用回到预算内），确认本地盘剩余 ≥ 2 GiB；③ 在整次运行结束时删除本地临时 DB/dump/密钥文件与解析后本地工作目录（例如 `/home/<user>/sshca-loadtest/work`，或 legacy `/data/sshca-loadtest/work`）中的临时工作数据（保留已验证证据），不得提交 secrets/私钥/DB dump。清理结果写入报告。
- **共享运行时例外与日志归档**：同一环境连续执行多轮时，CA/mock/Postgres 服务及其共享运行密钥（TLS/mTLS 证书、设备 CA、token HMAC、mock 密钥等）在整次运行开始时一次性生成于本地临时工作目录，并跨轮只读复用；不存在“每轮独立密钥文件”可供逐轮删除。因此逐轮清理不要求删除或重建这些共享运行密钥/进程，但必须在整次运行结束时删除本地工作目录与全部临时密钥，并把容器/进程/工作目录/临时密钥清理结果写入报告。同理，CA/mock/Postgres 的活动日志是跨轮追加的共享文件：接受的逐轮实现是按轮次范围切片并归档到每轮证据目录（记录字节数与 SHA-256，并写入该轮确定性归档清单），配合每轮临时 DB 数据清理、本地暂存删除和磁盘余量确认；整次运行结束时将完整日志复制/归档到解析后的本地证据目录（或 CI artifact）并删除本地工作副本。若实现改为逐轮轮转日志文件，也须保证每轮归档哈希、每轮边界切分与运行结束清理；不得将共享活动日志或临时密钥跨轮留在本地盘而未归档或未在运行结束清理；不得依赖 NAS/SMB/网络文件系统。

## 2. 固定负载 profile

### 2.1 阶段验收 profile 与混合负载算术

阶段验收按 §1.1 的 S0–S4 阶梯执行；其中当前目标为 S2。每个阶段的总 HTTP 速率包含审计批量 POST 请求，混合负载比率不再以含审计 POST 的总速率百分比表达，而按以下**显式算术**计算：

- **审计 POST 速率**：`audit POST rate = audit_events_per_sec / batch_size`；batch_size 固定为 500。
- **交互总速率**：`interactive 总 rate = 总 HTTP rate − audit POST rate`。
- **六个非审计端点**：对 interactive 总速率按相对权重 `30:30:15:10:10:4`（合计 99，归一化为 `weight / 99 × interactive 总 rate`）分配；顺序为 `POST /v1/certificates`（30）、`GET /v1/certificates/{request_id}`（30）、`GET /v1/approvals/pending`（15）、`POST /v1/approvals/{request_id}/decision`（10）、`GET /v1/ca/public-keys`（10）、`GET /v1/revocations/krl`（4）。这些权重是交互端点之间的相对权重，不是含审计 POST 的总 HTTP 请求百分比。
- **派生的每端点速率（req/s）**：

| 阶段 | 审计 POST req/s | interactive 总 req/s | `POST /v1/certificates` | `GET /v1/certificates/{request_id}` | `GET /v1/approvals/pending` | `POST /v1/approvals/{request_id}/decision` | `GET /v1/ca/public-keys` | `GET /v1/revocations/krl` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S0 | 2.5 | 247.5 | 75 | 75 | 37.5 | 25 | 25 | 10 |
| S1 | 5 | 495 | 150 | 150 | 75 | 50 | 50 | 20 |
| S2 / S3 / S4 | 10 | 990 | 300 | 300 | 150 | 100 | 100 | 40 |

**混合负载端点表：**

| 相对权重 | 请求类型 | 负载构造 | 合法预期状态 |
|---:|---|---|---|
| 30 | `POST /v1/certificates` | 已注册设备 + 合法 mTLS/设备令牌，生成唯一合法申请（STANDARD 或策略允许的自动签发路径，覆盖签名/落库） | 200/201/202 |
| 30 | `GET /v1/certificates/{request_id}` | 轮询测量期间创建或预置的申请；同一资源交替使用无条件请求与匹配 `If-None-Match` | 200 或 304 |
| 15 | `GET /v1/approvals/pending` | 已注册且 `approval_capable=true` 的 GUI 设备/审批令牌；返回待审批列表快照（该端点冻结契约为 200 快照，不定义 ETag/304） | 200 |
| 10 | `POST /v1/approvals/{request_id}/decision` | 预置的待审批申请，唯一 revision/决策，满足路由与审批断言 | 200 |
| 10 | `GET /v1/ca/public-keys` | 90% 带当前 ETag 的 `If-None-Match`（期望 304），10% 无条件/错 ETag（期望 200） | 200 或 304 |
| 4 | `GET /v1/revocations/krl` | 90% 带当前 ETag 的 `If-None-Match`（期望 304），10% 无条件/错 ETag（期望 200） | 200 或 304 |
| 不计入上述交互权重 | `POST /v1/audit/events` | 每批 500 个唯一合法事件，设备签名，`Idempotency-Key` 唯一；合计 `audit_events_per_sec`（S0 1,250 / S1 2,500 / S2–S4 5,000） | 202 |

- Warmup 与测量时长、轮次按 §1.1 阶段阶梯表：S0/S1 warmup 30 s、测量 120 s、1 轮；S2/S3/S4 warmup 60 s、测量 300 s、3 轮。warmup 使用同 profile，统计全部丢弃。
- 条件请求（bundle/KRL/轮询）必须覆盖“资源未变更时的 304”与“ETag 变化后返回 200 + 新 ETag”两类行为；测量期间至少产生 1 次可控的 ETag 变更（例如 bundle/KRL 版本更新）以验证 200/304 切换，且预期 304 请求比例不得低于上述权重。`GET /v1/approvals/pending` 按冻结契约始终返回 200 快照，不定义 `ETag`/`If-None-Match`，不计入 304 断言。
- S2/S3/S4 每轮独立测量（每轮按 §1.3 归档并清理临时运行状态，不重建预置设备基础数据或说明复用方式）；每轮均须通过第 4 节全部阈值。

### 2.2 CI 规模 profile（普通 CI 持续执行）

- **50,000 设备**数据规模（≥5,000 个不同 Subject、≥2,500 个 Target 设备）；**中等负载**：总请求 **250 req/s**，审计吞吐 **1,250 events/s**，batch **500 events**（2.5 个 `POST /v1/audit/events` 请求/秒），interactive 总速率 **247.5 req/s**，按相同相对权重 `30:30:15:10:10:4` 派生端点速率为 75 / 75 / 37.5 / 25 / 25 / 10 req/s（加 2.5 个审计 POST/s 合计 250 req/s）；warmup **30 秒**，测量 **120 秒**，1 轮。
- **存储预算（沿用 CI 预算）**：Postgres 数据+WAL **≤ 2 GiB**；临时文件 **≤ 0.5 GiB**；派生合计峰值 **≤ 2.5 GiB**；报告/导出上传 CI artifact。
- 必须执行同一组硬断言（第 4 节）：零非预期 5xx、合法请求成功率 ≥99.9%、审计零丢失/零重复/零意外拒绝且导出链/签名验证通过、bundle/KRL 的 ETag/304 100% 正确性、吞吐 ≥ 阶段目标 99%（本 profile 目标 250 req/s / 1,250 events/s，即 ≥247.5 req/s 且 ≥1,237.5 events/s）；延迟阈值使用第 4 节同一绝对阈值。若 CI runner 硬件或存储与参考环境不同，必须在报告中记录实际硬件/存储与偏差，禁止静默放宽。

### 2.3 PR CI 轻量 smoke（每次 PR）

- **1,000 设备**、总请求 **50 req/s**、测量 **15 秒**（warmup **5 秒**），审计批次 50 events（100 events/s）。
- 必须验证：无意外 5xx、合法状态码、bundle/KRL `If-None-Match` 304 行为、审计批接受与可导出/链验证、干净清理。
- 不要求阶段验收规模（S0–S4）或第 4 节 p95/p99 延迟门槛；但 smoke 不得静默跳过，失败必须阻断 PR。

## 3. 测量方法

- 使用外部 HTTP/mTLS harness，按固定权重和固定速率（open-loop 或等效到达调度）发送请求；每个请求记录端点、开始/结束时间、状态码、Problem code、字节数、ETag 与成功/失败分类。不得包含 warmup 请求。
- 成功率定义：`合法预期状态（含预期 304）的响应数 / 总合法请求数`；`5xx` 除预期错误注入外不得出现；4xx 若非该用例预期状态计为失败。
- 延迟分位数：对测量窗口内所有已完成的交互式请求（排除审计批次请求）计算 nearest-rank p95/p99；审计批次请求单独计算 p95/p99。超时按失败计入并记录超时阈值（建议客户端单请求超时 ≤ 5 秒）。
- 吞吐：测量窗口内已完成合法请求数 / 实际测量秒数；审计事件吞吐按成功 202 receipt 中 `accepted` 唯一事件总数 / 测量秒数，并同时校验 `duplicates=0`、`rejected=0`（合法负载）。
- 审计完整性：记录发送的唯一 `batch_id` / `event_id` 集合、每个 202 receipt（`accepted`/`duplicates`/`rejected`），运行结束后验证导出/链：
  - `sum(receipt.accepted) == 发送的唯一事件数`，无丢事件、无重复事件；
  - 所有接受事件在导出链中恰好出现一次，无批成员缺失/重复/额外事件；
  - 从 anchor 到 head 的链验证、批次签名与 `batch_hash` 验证全部通过（按 `docs/audit-chain-and-export.md`）；
  - 无 `rejected`、无 `duplicates`（同一批重放校验可由单独负例/幂等断言覆盖，不计入合法负载丢失去重）。
- ETag/304：记录每个条件请求提供的 `If-None-Match` 与响应 `ETag`；资源未变化时必须返回 304 且响应体为空（或不得包含资源实体），`ETag` 与当前版本一致；不匹配/无条件请求必须返回 200 与资源体及当前 ETag；变更后第一个请求返回 200 + 新 ETag，后续匹配请求返回 304。条件请求语义仅适用于定义 `ETag`/304 的 `GET /v1/ca/public-keys`、`GET /v1/revocations/krl` 与 `GET /v1/certificates/{request_id}`；`GET /v1/approvals/pending` 只断言 200 列表快照及响应体/`server_time`，不发送 `If-None-Match`、不期待 304。
- 证据输出：每轮生成机器可读报告（JSON/YAML）与关键日志，包含 Git commit、contract tag、环境/预算（含 VM hypervisor/虚拟化偏差、解析后的本地路径、存储类型/容量/可用空间/IO 探测）、profile/阶段参数、预热/持续时长、请求计数、状态分布、p50/p95/p99、吞吐、审计计数与链验证结果、资源峰值、清理结果。阶段报告与 WORM 导出/日志存入解析后的本地证据目录（例如 `/home/<user>/sshca-loadtest/evidence`，或 legacy `/data/sshca-loadtest/evidence`；或 CI artifact），证据保存在本地并记录 SHA-256 哈希，**不使用 NAS/SMB/网络文件系统**；Postgres 数据/WAL 留在本地 ext4 路径（legacy `/data` 本地 ZFS 卷兼容），不得放到 `/var/tmp`。CI/PR 仅上传摘要报告/必要日志。阶段报告字段按第 5 节填写。

## 4. 通过 / 失败阈值（判定必须可计算）

阶段验收 S0–S4 的每一轮必须同时满足下列全部阈值；CI 规模 profile 按相同阈值（§2.2 的目标与存储预算）判定；PR smoke 仅执行 §2.3 指定的 smoke 断言。各阶段使用**同一组硬断言**，不因阶段规模、虚拟化/存储偏差或 legacy ZFS 环境静默放宽。

| 类别 | 指标 | 通过阈值（失败条件） |
|---|---|---|
| 错误 | 非预期 5xx | **0** 个（任何非预期 5xx 即失败） |
| 合法成功率 | 合法预期状态成功率 | **≥ 99.9%**（含预期 304；低于即失败） |
| 交互延迟 | 非审计交互请求 p95 / p99 | **p95 ≤ 250 ms**，**p99 ≤ 500 ms** |
| 审计延迟 | `POST /v1/audit/events` p95 / p99 | **p95 ≤ 500 ms**，**p99 ≤ 1,000 ms** |
| 吞吐 | 完成合法 HTTP 请求速率 / 审计事件速率 | ≥ 阶段目标的 **99%**：S0 ≥ **247.5 req/s** 且 ≥ **1,237.5 events/s**；S1 ≥ **495 req/s** 且 ≥ **2,475 events/s**；S2/S3/S4 ≥ **990 req/s** 且 ≥ **4,950 events/s**（CI 50,000 profile：≥ **247.5 req/s** 且 ≥ **1,237.5 events/s**） |
| 审计完整性 | 丢失/重复/拒绝 | 发送唯一事件数 = receipt `accepted` 总和；**0 丢失、0 重复、0 意外拒绝**；批成员与导出链、批次签名/`batch_hash` 验证全部通过 |
| 304 正确性 | ETag / `If-None-Match`（bundle/KRL/证书轮询条件请求） | 期望 304 的请求 **100%** 返回 304 且无实体体；期望 200 的请求 **100%** 返回 200 + 正确 ETag/资源；错误状态码或 body 任一即失败；`GET /v1/approvals/pending` 仅按 200 快照判定 |
| 资源预算 | 进程 RSS/CPU、存储、稳定性 | 各组件持续 RSS/CPU 不超 §1.2 预算（Postgres 4 CPU/3.5 GiB RSS、CA 4 CPU/1.5 GiB、mock 1 CPU/0.5 GiB、harness 2 CPU/1.5 GiB、OS 5 CPU/9.0 GiB，合计 16 vCPU/16 GiB）；本地存储：Postgres 数据+WAL **≤ 6 GiB**、temp **≤ 1 GiB**、本地总峰值 **≤ 7 GiB** 且结束余量 **≥ 2 GiB**（legacy `/data` ZFS 兼容环境同预算；CI 沿用其预算：Postgres ≤ 2 GiB、temp ≤ 0.5 GiB、派生合计 ≤ 2.5 GiB）；**0 OOM、0 进程重启、0 非预期 5xx/连接错误** |
| 稳定性/清理 | 运行与收尾 | S0/S1 1 轮、S2/S3/S4 **3 轮**每轮均通过；清理结果符合 §1.3（无残留临时 DB/进程/临时密钥/未归档证据）；不得提交 secrets/私钥/DB dump |

- 任一指标未达阈值、证据缺失/不可复现、或出现 harness/CA/Postgres 错误均判定 **FAIL**；不得以“平均值达标”或跳过某轮替代逐轮判定。
- 参考 VM 与 legacy `/data` ZFS 兼容环境的虚拟化/存储类型/容量/可用空间/IO 探测偏差必须记录在阶段报告中，但**不得因此放宽上述断言**；CI runner 硬件/存储低于参考环境同样必须记录偏差并按本节阈值判定。
- 确需调整任何阈值/规模/环境规则时，只能通过用户批准的 docs-only 契约修订固定并在 `docs/performance-baseline.md` 与 `docs/CONTRACT-VERSION.md` 记录旧值/新值/原因，不得在实现或 harness 中静默放宽；批准前仍按本节现行阈值判定失败。

## 5. 阶段报告、升级与降档/调整规则

本节为规范性规则；阶段报告不提交仓库（保存在解析后的本地证据目录，例如 `/home/<user>/sshca-loadtest/evidence` 或 legacy `/data/sshca-loadtest/evidence`，并在 GitHub issue 摘要引用路径与 SHA-256）。

### 5.1 阶段推进与升级门禁

- 按 S0 → S1 → S2 逐档推进；**当前验收目标为 S2**。
- **S3（100,000 设备）** 仅在 S2 顺利通过（S2 的 3 轮均通过第 4 节全部阈值，无未关闭失败或豁免）且用户明确确认后才启用。
- **S4（legacy full，200,000 设备）** 为**非阻断 stretch**；未运行、未通过或环境不足时不得阻断 S13 发布/当前目标验收，但不得声称已通过 S4。
- 任何阶段失败必须保存报告；不得跳过失败阶段或用其他阶段结果替代。

### 5.2 阶段报告与调整触发条件

**触发条件（满足任一即必须提交阶段报告并启动根因/调整评估）：**

1. 同一阶段完成 **≥2 个针对性修复轮次**仍 FAIL；
2. 连续 **3 次阶段运行**中所有仍失败的关键指标相对上一次改善均 **<5%**（或无改善）；
3. 确认存在环境硬约束且代码侧已无合理优化空间。

**关键指标集合（报告必须逐项覆盖）：**

- 合法成功率；
- 合法 HTTP 吞吐；
- 审计事件吞吐；
- 交互 p95 / p99；
- 审计 p95 / p99；
- 非预期 5xx / 错误分类计数；
- 审计丢失 / 重复 / 拒绝；
- Postgres 数据+WAL / 临时文件 / 本地总峰值占用；
- 各组件 CPU / RSS 峰值；
- 清理结果。

**阶段报告必须具备的字段：**

1. 阶段（S0–S4）、commit SHA、contract tag、环境（CPU/RAM/swap、VM hypervisor/虚拟化偏差、解析后的本地路径、存储类型/容量/可用空间/基础 IO 探测及相对参考环境的偏差）；
2. 目标 vs 实测：逐项列出每个关键指标的绝对差距与相对差距；
3. 逐轮证据路径 + SHA-256（机器可读报告、日志、审计导出/链验证证据；证据保存在本地）；
4. 已尝试修复及每轮效果（逐轮变化与对应 commit/参数）；
5. 根因归因（代码、配置、数据规模或环境硬约束，含证据）；
6. 具体调整建议：指标/规模、旧值 → 建议新值、数据依据、替代方案（至少一项未采用方案的取舍）；
7. 结论（PASS/FAIL、是否满足升级/降档触发条件、下一步）。

**阈值与调整审批规则：**

- 实现方、harness 或验收执行者**不得自行下调阈值/规模/断言**，也不得跳过阶段或轮次。
- 任何阶段参数或阈值的修改，必须是用户批准的 **docs-only 契约修订**，在 `docs/performance-baseline.md` 与 `docs/CONTRACT-VERSION.md` 记录旧值、新值、批准来源/日期与原因，并同步更新 harness 与下游 pin/文档；批准前按现行值继续判定 FAIL。
- 阶段报告中的“调整建议”本身不改变基线；在用户批准并完成契约修订前，现行阈值继续生效。

## 6. 复跑触发条件与证据登记

性能敏感变更（签发/证书编码、Postgres 持久化/事务/查询、审计链/批量摄取/导出、CA 公钥 bundle/KRL/ETag、认证/令牌/mTLS 路径、压测 harness 本身）必须在合并/发布前重跑本文基线：至少运行 CI 规模 profile（§2.2，50,000 设备/250 req/s/1,250 events/s），并在发布/当前目标验收前运行当前目标 **S2**（50,000 设备/1,000 req/s/5,000 events/s，3 轮均须通过）并留存阶段报告与偏差登记；PR/issue 必须引用报告路径与 SHA-256，评审时按 `docs/agents/review-checklist.md` 检查是否已登记。若尝试 S3/S4，必须遵循 §5 的升级/确认与报告规则，S4 始终为非阻断 stretch，未运行不得声称通过。阶段报告与证据归档到解析后的本地证据目录（例如 `/home/<user>/sshca-loadtest/evidence` 或 legacy `/data/sshca-loadtest/evidence`；不使用 NAS/SMB/网络文件系统；CI 使用 artifact），不提交 secrets/私钥/DB dump。数据规模、负载混合、参考环境/存储规则、测量方法或阈值有任何变化，都必须先由用户批准并完成 docs-only 契约修订（修订本文与 `docs/CONTRACT-VERSION.md`），再更新 harness。
