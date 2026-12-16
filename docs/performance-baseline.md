# 性能与容量验收基线

> 版本基线：以 [`CONTRACT-VERSION.md` §1](CONTRACT-VERSION.md#1-当前冻结版本) 的规范表为准（本文随 docs-only `contract-v1.5.1` 发布，不改变 wire 契约）。
> 本文固定 20 万设备规模、峰值 1,000 req/s 混合负载与 5,000 audit events/s（batch ≤500）的参考环境、测量方法与通过/失败阈值。CA 仓库的压测 harness、PR CI 轻量 smoke、CI 20 万设备规模中等负载和发布前全量 profile 必须以本文为唯一验收依据，不得用内部微基准替代外部 HTTP/mTLS 证据。

## 1. 固定数据规模与参考部署环境

### 1.1 数据规模（release/CI 规模 profile）

- **200,000 个已注册设备**（`devices` 全量预置，包含唯一 `device_uuid`、Subject 绑定、客户端类型、有效 mTLS 证书/密钥材料与设备签名公钥）。
- 至少 **20,000 个不同 Subject**，至少 **10,000 个 Target 设备**（包含在 200,000 设备集合内），以覆盖审批路由、`DIRECT` / `VIA_TRANSPORT_HOP` 元数据与按 Subject/Target 查询/校验路径。
- 预置 CA 公钥 bundle（至少一个 `ACTIVE` key）与 KRL；预置审计链与导出状态；所有签名/吊销/授权前置数据在正式测量前准备好。
- 负载必须通过真实 HTTPS + mTLS 访问真实 CA 进程与真实 Postgres；不得用内存 store 或直接函数调用替代。批量审计事件通过 `POST /v1/audit/events` 上传，批次大小 ≤500。

### 1.2 参考部署环境与执行存储预算

计算与内存规格（发布参考环境与本地/CI 全量 profile 共用下限）：单机 Linux x86_64，**12 个逻辑核、8 GiB RAM、无 swap**；CA 进程 `GOMAXPROCS=4` 等资源归属见下表。Postgres 数据目录与 WAL 必须留在本地盘；专用 SMB NAS（例如 `/mnt/sshca-nas/tmp/sshca-s13`）只存放 WORM 导出、报告与日志（不存放 Postgres 数据/WAL），CI 同样把报告/导出写到 artifact 而非 runner 本地盘。

| 组件 | 资源预算（上限） | 说明 |
|---|---|---|
| Postgres | 4 CPU / 3.0 GiB RSS | 本地实例；`max_connections ≤ 200`；数据/WAL 在本地盘 |
| CA 服务（单副本） | 4 CPU / 1.5 GiB RSS | Go 进程，`GOMAXPROCS=4`；直接终结 TLS；signer 使用参考 compose 的本地/mock 签名后端，不引入公网/真实 KMS 延迟 |
| mock 服务（KMS/OpenBao/IdP） | 1 CPU / 0.5 GiB RSS 合计 | 仅用于验收，不进入生产契约 |
| 压测 harness | 2 CPU / 1.5 GiB RSS | 外部 HTTP/mTLS 客户端，记录逐请求结果 |
| OS 与余量 | 1 CPU / 1.5 GiB RSS | 总内存预算 = 8.0 GiB，不得 OOM |

**执行存储预算（按环境区分）**：

| 执行环境 | 本地盘要求 / 峰值预算 | 说明 |
|---|---|---|
| 发布参考环境（release 全量证明） | 本地 SSD（ext4）**≥ 20 GiB 可用** | 可保留整轮 Postgres 数据/WAL、临时密钥与完整导出；仍必须按 §1.3 清理并归档证据 |
| 本地/CI（12C/8G，约 8 GiB 可用本地盘） | Postgres 数据+WAL **≤ 4 GiB**；临时密钥/进程日志/本地暂存 **≤ 1 GiB**；合计峰值 **≤ 5 GiB**，并保留 **≥ 2 GiB** 余量 | 使本机 12 核/8 GiB/约 8 GiB 可用盘可以执行单轮 release 全量 profile；WORM 导出/报告/日志边生成边写入 NAS 或 CI artifact，不在本地盘累积 |
| CI 20 万规模中等负载 profile | Postgres 数据+WAL **≤ 2 GiB**；临时文件 **≤ 0.5 GiB** | 报告/导出上传 artifact；记录 runner 实际硬件与存储 |
| PR CI 轻量 smoke | 本地峰值 **≤ 0.5 GiB** | 结束后清理临时 DB/密钥/日志 |

- 参考环境不包含额外反向代理；CA 直接绑定本机 HTTPS 监听。所有进程与内存可通过 cgroup/`taskset`/`GOMAXPROCS` 限制；测量开始时确认无其他重负载进程。
- 资源预算按整个测量窗口的持续峰值 RSS/CPU 统计；任何组件超过预算、进程重启或 OOM 均判定失败。

### 1.3 数据与清理预算

- 单轮 release 全量 profile 的本地盘数据上限：200,000 设备基础数据 + 本轮 1,500,000 条审计事件（300 s × 5,000 events/s），通过 `max_wal_size`/checkpoint 与轮次间清理把 Postgres 数据+WAL 控制在 §1.2 预算内（本地 12C/8G 环境 ≤ 4 GiB）。
- 每轮结束（或开始下一轮前）必须：① 将本轮 WORM JSONL/manifest/sidecar、机器可读报告与关键日志流式/复制到 NAS 或 CI artifact 并校验哈希；② 清理本轮审计事件/outbox/临时导出与本轮临时暂存状态（可保留 200,000 设备基础数据，但须 `VACUUM` 或重建临时数据目录使本地占用回到预算内），确认本地盘剩余 ≥ 2 GiB；③ 在整次运行结束时删除本地临时 DB/dump/密钥文件，不得提交 secrets/私钥/DB dump。清理结果写入报告。
- **共享运行时例外与日志归档**：参考运行在同一环境连续执行多轮时，CA/mock/Postgres 服务及其共享运行密钥（TLS/mTLS 证书、设备 CA、token HMAC、mock 密钥等）在整次运行开始时一次性生成于本地临时工作目录，并跨轮只读复用；不存在“每轮独立密钥文件”可供逐轮删除。因此逐轮清理不要求删除或重建这些共享运行密钥/进程，但必须在整次运行结束时删除本地工作目录与全部临时密钥，并把容器/进程/工作目录/临时密钥清理结果写入报告。同理，CA/mock/Postgres 的活动日志是跨轮追加的共享文件：接受的逐轮实现是按轮次范围切片并归档到每轮证据目录（记录字节数与 SHA-256，并写入该轮确定性归档清单），配合每轮临时 DB 数据清理、本地暂存删除和磁盘余量确认；整次运行结束时将完整日志复制/归档到证据目录并删除本地工作副本。若实现改为逐轮轮转日志文件，也须保证每轮归档哈希、每轮边界切分与运行结束清理；不得将共享活动日志或临时密钥跨轮留在本地盘而未归档或未在运行结束清理。

## 2. 固定负载 profile

### 2.1 Release 全量 profile（发布前必跑）

- **HTTP 峰值 1,000 req/s**，持续测量 **300 秒**（300,000 个请求），其中审计批次请求计入总 req/s。
- **审计吞吐 5,000 audit events/s**：批大小固定为 **500 events/batch**，即 10 个 `POST /v1/audit/events` 请求/秒。
- 混合比例固定如下（合计 100%）：

| 权重 | 请求类型 | 负载构造 | 合法预期状态 |
|---:|---|---|---|
| 30% | `POST /v1/certificates` | 已注册设备 + 合法 mTLS/设备令牌，生成唯一合法申请（STANDARD 或策略允许的自动签发路径，覆盖签名/落库） | 200/201/202 |
| 30% | `GET /v1/certificates/{request_id}` | 轮询测量期间创建或预置的申请；同一资源交替使用无条件请求与匹配 `If-None-Match` | 200 或 304 |
| 15% | `GET /v1/approvals/pending` | 已注册且 `approval_capable=true` 的 GUI 设备/审批令牌；返回待审批列表快照（该端点冻结契约为 200 快照，不定义 ETag/304） | 200 |
| 10% | `POST /v1/approvals/{request_id}/decision` | 预置的待审批申请，唯一 revision/决策，满足路由与审批断言 | 200 |
| 10% | `GET /v1/ca/public-keys` | 90% 带当前 ETag 的 `If-None-Match`（期望 304），10% 无条件/错 ETag（期望 200） | 200 或 304 |
| 4% | `GET /v1/revocations/krl` | 90% 带当前 ETag 的 `If-None-Match`（期望 304），10% 无条件/错 ETag（期望 200） | 200 或 304 |
| 1% | `POST /v1/audit/events` | 每批 500 个唯一合法事件，设备签名，`Idempotency-Key` 唯一；合计 5,000 events/s | 202 |

- 在 300 秒测量前执行 **60 秒 warmup**（同 profile，统计丢弃）；同一参考环境连续执行 **3 轮**独立测量（每轮按 §1.3 归档并清理临时运行状态，不重建 200,000 设备基础数据或说明复用方式），**每一轮都必须通过**第 4 节全部阈值。
- 条件请求（bundle/KRL/轮询）必须覆盖“资源未变更时的 304”与“ETag 变化后返回 200 + 新 ETag”两类行为；测量期间至少产生 1 次可控的 ETag 变更（例如 bundle/KRL 版本更新）以验证 200/304 切换，且预期 304 请求比例不得低于上述权重。`GET /v1/approvals/pending` 按冻结契约始终返回 200 快照，不定义 `ETag`/`If-None-Match`，不计入 304 断言。

### 2.2 CI 规模 profile（普通 CI 持续执行）

- **200,000 设备**数据规模；**中等负载**：总请求 **250 req/s**，测量 **120 秒**，warmup **30 秒**，1 轮。
- 审计吞吐 **1,250 events/s**，batch **250 events**（5 个 `POST /v1/audit/events` 请求/秒；其余端点按 §2.1 比例缩放，总请求仍为 250 req/s）。
- 必须执行完整性断言：零非预期 5xx、合法请求成功率、审计零丢失/零重复、哈希链/导出可验证、bundle/KRL 的 ETag/304 正确性；延迟阈值使用第 4 节同一绝对阈值（参考环境预算不变，若 CI runner 不同须在报告中记录实际硬件并按发布参考环境阈值判定，禁止静默放宽）。

### 2.3 PR CI 轻量 smoke（每次 PR）

- **1,000 设备**、总请求 **50 req/s**、测量 **15 秒**（warmup **5 秒**），审计批次 50 events（100 events/s）。
- 必须验证：无意外 5xx、合法状态码、bundle/KRL `If-None-Match` 304 行为、审计批接受与可导出/链验证、干净清理。
- 不要求 20 万规模或第 4 节 p95/p99 延迟门槛；但 smoke 不得静默跳过，失败必须阻断 PR。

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
- 证据输出：每轮生成机器可读报告（JSON/YAML）与关键日志，包含 Git commit、contract tag、环境/预算、profile 参数、预热/持续时长、请求计数、状态分布、p50/p95/p99、吞吐、审计计数与链验证结果、资源峰值、清理结果。发布前 full profile 报告与 WORM 导出/日志存放 NAS（`/mnt/sshca-nas/tmp/sshca-s13` 等专用工作目录，不提交仓库）；Postgres 数据/WAL 留本地盘。CI/PR 仅上传摘要报告/必要日志。

## 4. 通过 / 失败阈值（判定必须可计算）

Release 全量 profile 每轮必须同时满足下列全部阈值；CI 规模 profile 按相同阈值（§2.2 的缩放参数）判定；PR smoke 仅执行 §2.3 指定的 smoke 断言。

| 类别 | 指标 | 通过阈值（失败条件） |
|---|---|---|
| 错误 | 非预期 5xx | **0** 个（任何非预期 5xx 即失败） |
| 合法成功率 | 合法预期状态成功率 | **≥ 99.9%**（含预期 304；低于即失败） |
| 交互延迟 | 非审计交互请求 p95 / p99 | **p95 ≤ 250 ms**，**p99 ≤ 500 ms** |
| 审计延迟 | `POST /v1/audit/events` p95 / p99 | **p95 ≤ 500 ms**，**p99 ≤ 1,000 ms** |
| 吞吐 | 完成合法请求速率 / 审计事件速率 | ≥ **990 req/s** 且 ≥ **4,950 events/s**（目标值的 99%） |
| 审计完整性 | 丢失/重复/拒绝 | 发送唯一事件数 = receipt `accepted` 总和；**0 丢失、0 重复、0 意外拒绝**；批成员与链/签名验证全部通过 |
| 304 正确性 | ETag / `If-None-Match`（bundle/KRL/证书轮询条件请求） | 期望 304 的请求 **100%** 返回 304 且无实体体；期望 200 的请求 **100%** 返回 200 + 正确 ETag/资源；错误状态码或 body 任一即失败；`GET /v1/approvals/pending` 仅按 200 快照判定 |
| 资源预算 | 进程 RSS/CPU、存储、稳定性 | 各组件持续 RSS/CPU 不超 §1.2 预算；本地盘占用不超 §1.2 对应环境存储预算（本地 12C/8G 全量 profile 峰值 ≤ 5 GiB 且保留 ≥ 2 GiB 余量）；**0 OOM、0 进程重启、0 非预期 5xx/连接错误** |
| 稳定性/清理 | 运行与收尾 | 3 轮 release 每轮均通过；无残留临时 DB/进程/临时密钥/未归档证据；不得提交 secrets/私钥/DB dump |

- 任一指标未达阈值、证据缺失/不可复现、或出现 harness/CA/Postgres 错误均判定 **FAIL**；不得以“平均值达标”或跳过某轮替代逐轮判定。
- CI 20 万规模 profile 若实际 runner 硬件低于参考环境，必须在报告中记录硬件/预算与偏差；延迟阈值仍按 §4 判定，确需调整时只能通过新的契约 docs-only 修订固定并记录原因，不能在实现中静默放宽。

## 5. 复跑触发条件与证据登记

性能敏感变更（签发/证书编码、Postgres 持久化/事务/查询、审计链/批量摄取/导出、CA 公钥 bundle/KRL/ETag、认证/令牌/mTLS 路径、压测 harness 本身）必须在合并/发布前重跑本文基线（至少 CI 规模；发布前必须 full profile）并在 PR/issue 中引用报告与偏差；评审时按 `docs/agents/review-checklist.md` 检查是否已登记。发布前 full profile 报告必须与 S13 发布证据一起归档，未跑 full profile 不得声称达到容量验收。数据规模、负载混合、参考环境、测量方法或阈值有任何变化，都必须先修订本文并评审，再更新 harness。
