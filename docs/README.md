# 跨组件文档索引

本仓库 `wuyuzaddd/ssh-ca-center` 是 SSH CA 体系的契约与跨组件规范事实源，不包含 CA/客户端实现代码。版本基线的唯一规范表见 [CONTRACT-VERSION.md §1](CONTRACT-VERSION.md#1-当前冻结版本)（产品 `v1.0.0` / wire `contract-v1.5.0` 含 S12 BreakGlass / docs-only tag `contract-v1.5.3`（VMware Linux VM 参考环境与存储/RSS 预算修订；分阶段性能基线 S0–S4，当前目标 S2 50,000 设备）；`v1.1` 仅指 Emergency CA 等后续产品里程碑，不是契约版本号）。

## 契约与语义

| 文档 | 内容 |
|---|---|
| [顶层 README](../README.md) | 仓库入口、版本基线与文档导航 |
| [CONTRACT-VERSION.md](CONTRACT-VERSION.md) | 冻结版本表、兼容规则、下游生成/同步步骤、版本变更摘要 |
| [architecture.md](architecture.md) | 总体架构、连接/身份/审批/BreakGlass 流程、接口总览、安全与轮换决策 |
| [data-dictionary.md](data-dictionary.md) | 字段级数据字典、条件规则、状态机、错误码、审计批次/激活规则 |
| [adr/0001-break-glass-entitlement-approval.md](adr/0001-break-glass-entitlement-approval.md) | BreakGlass entitlement 审批覆盖决策 |
| [../GLOSSARY.md](../GLOSSARY.md) | 领域统一术语 |
| [../api/openapi.yaml](../api/openapi.yaml) | OpenAPI 3.1.0 wire 契约（v1.5.0 冻结） |
| [../schemas/](../schemas/) | JSON Schema 2020-12 与合法/反例样例 |
| [../models/go/contracts.go](../models/go/contracts.go) | Go 契约映射模型 |

## 跨组件规范性文档（contract-v1.5.3 docs-only）

| 文档 | 内容 |
|---|---|
| [release-and-deployment.md](release-and-deployment.md) | 版本术语、跨组件文档/部署资产职责、参考拓扑、运维边界、发布/升级回滚/CI/人工验收门禁 |
| [zero-to-deploy.md](zero-to-deploy.md) | T155 跨组件零起点部署/配置/注册/升级回滚/排障清理指南、已知缺口与未执行人工门禁（链接到 CA/Linux/Windows 仓库文档） |
| [security-baseline.md](security-baseline.md) | mTLS/enrollment 例外、admin/device/approver token 最少 claims/过期/重放、非浏览器无 CSRF、私钥不落盘、日志脱敏、fail-closed、内部运维端点、安全核对项 |
| [security-checklist-evidence.md](security-checklist-evidence.md) | S13/T152 安全核对项 SEC-01–SEC-12 可复现证据、自动化测试/CI/compose 检查与客户端覆盖边界 |
| [audit-chain-and-export.md](audit-chain-and-export.md) | `Record_Hash` 预像/RFC 8785、genesis、投影版本、purge anchor/head、WORM JSONL header/event + manifest/sidecar、批成员与 `rejected_event_ids` 重算、离线验证器预期 |
| [performance-baseline.md](performance-baseline.md) | 分阶段验收阶梯 S0 5k → S1 20k → S2 50k（当前目标）→ S3 100k（S2 顺利且用户确认）→ S4 200k legacy（非阻断 stretch）、显式混合负载算术、VMware Linux VM 参考环境（16 vCPU/16 GiB/无 swap/本地 ext4 VMDK）、组件预算与存储预算（Postgres ≤6 GiB/temp ≤1 GiB/总峰值 ≤7 GiB/余量 ≥2 GiB，legacy `/data` ZFS 兼容）与无 NAS 规则、统一硬断言、阶段报告/调整规则与复跑触发 |

## 代理/流程文档

| 文档 | 内容 |
|---|---|
| [agents/ticket-template.md](agents/ticket-template.md) | Epic/子票/修复票模板与 DoD |
| [agents/review-checklist.md](agents/review-checklist.md) | 两轴（Standards + Spec）与安全/性能审查清单 |
| [agents/handoff-template.md](agents/handoff-template.md) | 阶段交接模板与度量记录 |
| [agents/issue-tracker.md](agents/issue-tracker.md) | Issue tracker 约定 |
| [agents/triage-labels.md](agents/triage-labels.md) | 分诊标签 |
| [agents/domain.md](agents/domain.md) | 领域文档约定 |

## 组件仓库资产归属

| 仓库 | 自有文档/资产（不混入本契约仓库） |
|---|---|
| `wuyuzaddd/ssh-cert-authority` | CA 实现、compose 集成栈与 mock 服务、Dockerfile、CA 配置样例、enrollment token 引导 CLI/seed、`/healthz`/`/readyz`（及可选内部 `/metrics`）、压测 harness、CA 部署/升级/回滚文档 |
| `wuyuzaddd/ssh-ca-linux` | Linux GUI/daemon/headless、systemd units、安装包、配置样例、升级/回滚文档 |
| `wuyuzaddd/bwssh` | Windows GUI/Core、安装包、配置样例、升级/回滚文档 |

## 校验

```bash
./scripts/agent-test.sh
# 等价分步：
python3 scripts/validate_contract.py
python3 scripts/check_links.py
python3 scripts/check_docs_baseline.py
python3 scripts/test_check_docs_baseline.py
```

契约仓库只做文档入口与跨组件规范，链接必须保持可达；schema/OpenAPI/Go 模型的任何语义变化仍须按 [CONTRACT-VERSION.md](CONTRACT-VERSION.md) §3 升级版本。
