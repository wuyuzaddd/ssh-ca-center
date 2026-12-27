# SSH CA Contract Center

本仓库是 `wuyuzaddd/` SSH 短时效证书与审计体系的**契约与跨组件规范仓库**，只提供 OpenAPI、JSON Schema、Go 契约映射、数据字典/架构、跨组件发布/安全/审计/性能规范与校验脚本，不包含 CA 服务或客户端实现代码。

## 当前版本基线

版本基线的唯一规范表见 [docs/CONTRACT-VERSION.md §1](docs/CONTRACT-VERSION.md#1-当前冻结版本)：产品 `v1.0.0`（含 S12 BreakGlass）/ wire `contract-v1.5.0`（OpenAPI、JSON Schema、Go 模型、错误码/字段/枚举/端点冻结不变）/ 当前 docs-only tag `contract-v1.5.3`（VMware Linux VM 参考环境与存储/RSS 预算修订；分阶段性能基线 S0–S4、当前目标 S2 50,000 设备；wire 与 `contract-v1.5.0` 字节一致，无 schema/API/模型语义变更）；`v1.1` 仅指 Emergency CA 等后续产品里程碑，不是契约版本号（“S12 可作为 v1.1”为废弃表述）。下游 CA/Linux/Windows 仓库只使用冻结契约字段；下游 pin/契约副本/golden 同步到 `contract-v1.5.3` 由 S13 T168（wuyuzaddd/ssh-ca-center#188）完成。

## 文档导航

- 跨组件文档索引：[docs/README.md](docs/README.md)
- 版本/兼容/下游接入：[docs/CONTRACT-VERSION.md](docs/CONTRACT-VERSION.md)
- 架构与接口总览：[docs/architecture.md](docs/architecture.md) · 数据字典：[docs/data-dictionary.md](docs/data-dictionary.md) · 术语：[GLOSSARY.md](GLOSSARY.md)
- 本次 docs-only 规范：
  - [审计哈希链、WORM 导出与离线验签](docs/audit-chain-and-export.md)
  - [安全基线与核对项](docs/security-baseline.md)
  - [性能与容量验收基线](docs/performance-baseline.md)
  - [跨组件发布、部署与升级基线](docs/release-and-deployment.md)
- [跨组件零起点部署、升级与回滚指南（T155）](docs/zero-to-deploy.md)
- Wire 契约事实源：[api/openapi.yaml](api/openapi.yaml)、[schemas/](schemas/)、[models/go/contracts.go](models/go/contracts.go)
- Spec 与历史会话文档：[specs/README.md](specs/README.md) · 后续事项：[TODO.md](TODO.md)

## 跨组件仓库

| 仓库 | 职责 |
|---|---|
| `wuyuzaddd/ssh-ca-center`（本仓库） | wire 契约、跨组件规范、文档索引与校验 |
| `wuyuzaddd/ssh-cert-authority` | CA 服务、compose 集成栈（Postgres/CA/mock KMS·OpenBao/mock IdP/Linux Target sshd）、enrollment 引导 CLI/seed、`/healthz`·`/readyz`（内部运维面）、压测 harness、CA 部署/升级回滚文档 |
| `wuyuzaddd/ssh-ca-linux` | Linux GUI/daemon/headless、systemd units、安装包与升级/回滚文档 |
| `wuyuzaddd/bwssh` | Windows GUI/Core、安装包与升级/回滚文档 |

从干净主机出发的跨组件零起点部署、升级/回滚与清理步骤见 [docs/zero-to-deploy.md](docs/zero-to-deploy.md)；参考部署与职责边界、CI 门禁（Windows x64/arm64 与 Linux 必需；macOS deferred/manual 不声称绿）及人工验收门禁（真实目标机 sshd、真实 CA/客户端 BreakGlass 离线激活未执行时须明确记录）见 [docs/release-and-deployment.md](docs/release-and-deployment.md)。

## 本地校验

```bash
./scripts/agent-test.sh
# 或分步：
python3 scripts/validate_contract.py
python3 scripts/check_links.py
python3 scripts/check_docs_baseline.py
python3 scripts/test_check_docs_baseline.py
python3 scripts/test_check_downstream_sync.py
cd models/go && gofmt -l . && go vet ./... && go test ./...
```

本地运行使用 CPU 受限 wrapper（`scripts/agent-test.sh`）；GitHub Actions 不做人工 CPU 限制。`validate_contract.py` 校验 schema 样例/反例与 OpenAPI；`check_links.py` 校验文档相对链接；`check_docs_baseline.py` 校验 docs-only 版本表（当前 `contract-v1.5.3`）/规范文档结构化内容（含 S0–S4 阶段阶梯、阶段报告规则、VMware Linux VM 参考环境/精确预算与 legacy `/data` ZFS 兼容/无 NAS 规则），并用内嵌 SHA-256 清单验证 wire 文件与 `contract-v1.5.0` 字节一致；`test_check_docs_baseline.py` 回归验证 wire 改动、旧环境/预算要求、stale 版本引用或阶段/阈值/环境规则错误会失败。下游跨仓库副本/pin 检查使用 `python3 scripts/check_downstream_sync.py`（由 S13 T168 同步）；`test_check_downstream_sync.py` 回归验证版本表解析与 fail-closed 分支。

## 治理与安全边界

- 不向上游仓库（`cloudtools/ssh-cert-authority`、`luoxiaoxin123/bwssh` 等）推送、开 issue/PR 或评论；跨仓库引用使用完整 `wuyuzaddd/<repo>#N` 或 URL。
- 不在仓库提交 secrets、私钥、token、DB dump、`.env` 或 `.scratch/`；生产私钥仅在 KMS/HSM，日志/响应脱敏，安全关键依赖 fail-closed（详见 [docs/security-baseline.md](docs/security-baseline.md)）。
- 任何 wire 契约变更必须按 [docs/CONTRACT-VERSION.md](docs/CONTRACT-VERSION.md) §3 升级版本并同步 schema/样例/模型/文档；docs-only 修订不得夹带字段或端点变化。
