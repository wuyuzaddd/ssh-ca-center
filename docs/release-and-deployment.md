# 跨组件发布、部署与升级基线

> 交叉引用：Spec https://github.com/wuyuzaddd/ssh-ca-center/issues/163、Epic https://github.com/wuyuzaddd/ssh-ca-center/issues/164、T146 https://github.com/wuyuzaddd/ssh-ca-center/issues/165、T158 https://github.com/wuyuzaddd/ssh-ca-center/issues/178。

## 1. 版本术语与发布基线

版本术语、产品/wire/docs 对应关系与数据版本以 [`CONTRACT-VERSION.md` §1](CONTRACT-VERSION.md#1-当前冻结版本) 的规范表为唯一事实源，本节不再复制版本表。发布流程中的 tag 规则以 [`CONTRACT-VERSION.md`](CONTRACT-VERSION.md) §3 与本节为准：`contract-v1.5.3` 是 **docs-only** 发布 tag（VMware Linux VM 参考环境与存储/RSS 预算修订），wire 内容与 `contract-v1.5.0` 一致。

`contract-v1.5.3` 的文档内容见：[`CONTRACT-VERSION.md`](CONTRACT-VERSION.md)、[`audit-chain-and-export.md`](audit-chain-and-export.md)、[`security-baseline.md`](security-baseline.md)、[`performance-baseline.md`](performance-baseline.md)（S0–S4 阶段阶梯，当前验收目标 S2 50,000 设备；VMware Linux VM 16 vCPU/16 GiB/无 swap/本地 ext4 参考环境与 6/1/7 GiB 存储预算）。

## 2. 文档与部署资产职责

| 仓库 | 负责的文档/资产 | 不负责 |
|---|---|---|
| `wuyuzaddd/ssh-ca-center`（本仓库） | wire 契约与 schema/Go 模型、数据字典/架构、版本与兼容规则、跨组件发布/部署/安全/性能规范与索引、README、文档校验 | CA/客户端实现代码、compose/mock/Dockerfile、systemd units/安装包、客户端配置 |
| `wuyuzaddd/ssh-cert-authority` | CA 服务与 `/v1` 实现、compose 集成栈（Postgres、CA、mock KMS/OpenBao、mock IdP、Linux Target sshd）、配置样例、Dockerfile、enrollment token 引导 CLI/seed、`/healthz`/`/readyz` 与可选内部 `/metrics`、压测 harness、CA 升级/回滚与部署说明 | 契约定义、客户端 UI/打包 |
| `wuyuzaddd/ssh-ca-linux` | Linux GUI/daemon/headless CLI、systemd units、Linux 安装包与配置样例、升级/回滚文档、真实 sshd/daemon E2E | 契约定义、CA 服务代码 |
| `wuyuzaddd/bwssh` | Windows GUI/Core、授权与审批流程、Windows 安装包/配置、升级/回滚文档、真实 mTLS/Core 集成测试 | 契约定义、CA 服务代码 |

- 文档必须通过本仓库相对链接检查；任何契约语义/字段改动不得由部署文档“绕过”冻结契约，必须按 `CONTRACT-VERSION.md` §3 升级版本。
- 所有跨仓库引用使用完整 `wuyuzaddd/<repo>#N` 或完整 URL；不向上游 `cloudtools/ssh-cert-authority`、`luoxiaoxin123/bwssh` 推送、开 issue/PR 或评论。

## 3. 参考部署拓扑与运维边界

产品 v1.0.0 的参考部署由以下组件构成（CA 仓库的 compose 栈提供可重复参考环境；仅用于开发/验收的 mock 必须显式标注，不得作为生产契约）：

1. **Postgres**：持久化申请、审批、设备、Subject、幂等键、审计 outbox、CA key/bundle/KRL、BreakGlass entitlement/cache；数据与 WAL 留本地盘（或生产受支持持久卷），不放到 SMB/NAS。
2. **CA 服务**（`ssh-cert-authority`）：`/v1` API，HTTPS+mTLS；生产私钥只通过 KMS/HSM/OpenBao Transit 签名；默认仅监听 localhost，经可信反向代理暴露时显式启用并严格解析转发头。
3. **mock/参考依赖**：mock KMS/OpenBao 与 mock IdP 仅用于开发、CI/E2E 与参考验收；mock 数据/密钥不得进入生产。
4. **Linux Target sshd**：只信任 CA 公钥（`trusted_user_ca_keys`）与 KRL；用于 E2E/人工验收，真实目标机人工验收单独记录。
5. **客户端**：Windows GUI（bwssh）、Linux GUI/daemon/headless；客户端本地生成临时密钥，私钥不出本机/OS keystore，离线仅使用预签发未过期缓存证书。

内部运维面与凭据：

- `/healthz`（liveness）、`/readyz`（Postgres 可用性 + 当前 signer/KMS 可签名性，失败 fail-closed 返回非就绪）、可选 `/metrics`（仅内部监听地址）**不进入客户端 OpenAPI 契约**；不得匿名暴露公网。
- 一次性 enrollment token 由 CA 引导/管理 CLI 或 seed 工具发放（compose/E2E/发布文档复用），不新增 HTTP 管理端点；生产由 MDM/CMDB 通过同一运维路径发放并审计。
- 高权限管理操作（设备撤销、BreakGlass entitlement 创建/撤销等）要求 `adminToken` + mTLS，CA 写内部管理审计（不写入 v1.5 `AuditEvent`）。

## 4. 发布、升级/回滚与验收门禁

### 4.1 契约发布

1. 在契约分支通过 `scripts/agent-test.sh`（`validate_contract.py`、`check_links.py`、`check_docs_baseline.py`、`test_check_docs_baseline.py`、脚本语法、Go `gofmt`/`vet`/`test`）。
2. 确认冻结 wire 文件（`api/openapi.yaml`、`schemas/*.schema.json` 及 `schemas/examples/`、`models/go/contracts.go`）相对 `contract-v1.5.0` 字节一致（`check_docs_baseline.py` 内嵌 `contract-v1.5.0` SHA-256 清单会拒绝任何改动/增删）；`validate_contract.py` 的样例/反例/OpenAPI 校验结果不变。
3. 合并后（PR merge 完成）在合并提交上创建 annotated tag **`contract-v1.5.3`**（docs-only），记录 commit SHA；**不得在功能分支/未合并提交上创建或移动该 tag**。已创建于 `integration/s13` 的 T167 合并提交 `64c110d713f2c2c538900bc425860a11a4d6ea69`。下游 pin/契约副本/golden 已由 S13 T168（wuyuzaddd/ssh-ca-center#188）同步完成。
4. 下游仓库 CI pin 与契约副本已同步到 `contract-v1.5.3`（CA T168 合并 `a91f970`、Linux `352f8e4`、bwssh `ca9a0e1`），并通过 `scripts/check_downstream_sync.py`；客户端 DTO 无变化，不得因 docs-only 版本引入字段变化。

### 4.2 部署、升级与回滚

- **零起点部署**：跨组件端到端步骤、命令与清理见 [`zero-to-deploy.md`](zero-to-deploy.md)（并链接 CA/Linux/Windows 各自文档）；按 CA/Linux/Windows 组件文档从空环境部署（compose 支持清理重跑）；不得依赖未文档化的手工步骤。README/配置样例/systemd units/安装包必须与发布 commit/tag 对应。
- **升级**：版本升级保留 Postgres 状态与审计链不可变语义；迁移可重复/幂等并在启动前验证；过期/撤销/权限变化按 fail-closed 语义生效。
- **回滚**：必须可回滚到上一版本且不丢失审计/状态（不得删除或改写已发布审计链/entitlement/撤销状态）；回滚 smoke 必须验证 API 与数据仍可用，审计链可继续验证。具体命令与限制由 CA/Linux/Windows 仓库文档给出并测试。
- **安全与数据**：不提交 secrets、私钥、token、DB dump、`.env`；参考验收使用本地 ext4 VM 存储（路径可配置，如 `/home/.../sshca-loadtest/{work,evidence}`），legacy `/data` 本地 ZFS 卷兼容（写入 `/data/sshca-loadtest/{work,evidence}`）；**不使用 NAS**，**不得使用 `/var/tmp`、NAS/SMB 或网络文件系统**承载 Postgres 数据/WAL/测试工作/证据，本地证据记录 SHA-256；凭据放仓库外 0600 文件；本地测试遵守 CPU 预算 wrapper（`scripts/agent-test.sh`，CI 不设置人工 CPU 限制；bwssh 本地默认拒绝 `dotnet`，除非显式受限放行）。

### 4.3 CI 与人工验收门禁

- **必需 CI**：Windows x64/arm64 与 Linux CI 必须通过；macOS CI 继续 deferred/manual（`run_macos` 默认 false），**不得声称 macOS 绿**。契约仓库 CI 运行 schema/OpenAPI 校验、链接检查、文档基线与 Go 检查。
- **PR CI 压测**：仅跑 `docs/performance-baseline.md` 的轻量 smoke（本地峰值 ≤0.5 GiB）；普通 CI 跑 CI 规模 profile（50,000 设备、250 req/s、1,250 audit events/s、batch 500、完整性断言，CI 存储预算 PG ≤2 GiB/temp ≤0.5 GiB/派生合计 ≤2.5 GiB）；发布前/当前目标验收必须跑阶段目标 **S2**（50,000 设备、1,000 req/s、5,000 audit events/s、3 轮均须通过）并保存解析后的本地证据目录（如 `/home/.../sshca-loadtest/evidence`，legacy `/data/sshca-loadtest/evidence` 兼容；不使用 NAS/SMB/网络文件系统）下阶段报告与偏差；S3 100,000 仅在 S2 顺利通过且用户确认后启用，S4 200,000 legacy 为非阻断 stretch，未运行不得声称通过；阶段报告/调整规则见 `docs/performance-baseline.md` §5–§6，不得自行下调阈值。性能敏感变更需重跑基线并登记。
- **E2E 覆盖边界**：compose 参考环境覆盖 DIRECT、Via Transport Hop、App Context 降级（`UNAVAILABLE`/`unknown`）、双人审批、Single-Device Mode、设备撤销、KRL、CA 公钥四阶段轮换/回滚；无法在 Linux compose 运行的平台真实客户端路径由对应平台 CI 的真实 mTLS/客户端测试覆盖，并在发布记录说明边界。
- **人工验收门禁（独立记录，不得用 CI 结果替代）**：
  - 真实目标机 sshd 端到端验收；
  - 真实 CA + 客户端 BreakGlass 离线激活验收。
  未执行时必须在 S13 handoff/发布记录明确写“未执行”，不得声称通过；执行时记录日期、操作者、commit/tag、环境/配置、证据路径与偏差。
- **安全与审查收尾**：两轴（Standards + Spec）审查 + 安全 checklist 按 `docs/agents/review-checklist.md` 执行，修复票必须含失败前/通过后的回归测试，复审至 `NO BLOCKING FINDINGS`；`docs/security-baseline.md` 的核对项证据由 S13 安全验证票补齐，无未关闭高危项方可发布。

### 4.4 S13 最终收尾状态（T156，2026-12-27）

- **版本与 wire**：产品 `v1.0.0`；wire 契约 `contract-v1.5.0` 冻结且字节未变；docs-only tag `contract-v1.5.3` 位于 `integration/s13` 的 T167 合并提交 `64c110d713f2c2c538900bc425860a11a4d6ea69`。
- **最终集成与同步**：T156 文档前最终 CA 集成 `687b19d242444558b67c9102e59a3b13612ab423`（T164 文档 PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/22 合并，含 T171 PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/20 `bb887e0` 与 T172 PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/21 `c4d574e`）；下游已同步 `contract-v1.5.3`（Linux `352f8e4`、bwssh `ca9a0e1`、CA T168 合并 `a91f970` 更早完成）。
- **T164 官方 S2 验收（PASS，2026-12-27）**：安静 VMware VM（16 vCPU / 16 GiB / 无 swap / 本地 ext4）、CA `c4d574ef35032c70848f4f704534f277854a0210` / `contract-v1.5.3`；S0 stage0-5k、S1 stage1-20k、S2 stage2-50k 3/3 轮全部 PASS（S2 每轮 1.8M audit events 零 timeout/loss/duplicate/error、`export_verified=true`、chain 1,980,000，PG RSS/CPU/storage 均在预算内，cleanup/ETag PASS）。host compact 证据 `/data/sshca-loadtest/evidence/t164-official-stage0-5k-20261227T080211Z/`、`...stage1-20k-20261227T080211Z/`、`...stage2-50k-20261227T080211Z/`；S2 report SHA-256 `757a480d439adfbf0ded07d2ff2d436be9b9cf14ad615677a52b9bf3e52a80b0`，summary SHA-256 `68d5b6aa0f1fe642c690d7524430c20827e20db2c93ad04f75fbf239d2678b03`；完整 WORM 保留在 VM。早先 pre-fix `2d3e70b` 失败保留为历史记录，由 T171/T172 修复。
- **未运行与边界**：S3 100k 未运行，需用户显式确认；S4 200k legacy 未运行，为非阻断 stretch；不声称 S3/S4 容量/性能。
- **人工门禁（未执行）**：真实目标机 sshd 人工端到端验收未执行；真实 CA + 客户端 BreakGlass 离线激活（含 Linux/Windows mTLS）人工验收未执行。
- **平台与后续**：macOS 继续 deferred/manual，不声称 macOS CI 绿；Android S14 尚未开始；生产 KMS/HSM 自动换钥（auto key swap）为 operator follow-up；SIEM/WORM 连接器未实现，WORM `PurgeFiles` 前缀顺序与生产 `VerifyChainHead` 调用方为延后工程项；Emergency CA 为可选产品 v1.1 里程碑（不是契约版本号、无端点）。
- **T156 收尾记录**：最终 closeout 验证（本地 wrapper/Python/链接检查）与分支 CI/PR merge 结果跟踪在 S13 本地 handoff 与 issue https://github.com/wuyuzaddd/ssh-ca-center/issues/175（最终结果在完成时记录）。
