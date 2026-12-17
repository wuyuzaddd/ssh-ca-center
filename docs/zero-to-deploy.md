# 跨组件零起点部署、升级与回滚指南（S13 / T155）

本指南从干净主机出发，把 `wuyuzaddd/ssh-ca-center`（契约）、
`wuyuzaddd/ssh-cert-authority`（CA/compose）、`wuyuzaddd/ssh-ca-linux`
（Linux 客户端）与 `wuyuzaddd/bwssh`（Windows GUI/CA 模式）串成一次可
重复的零起点部署，并给出升级/回滚、排障/清理和已知缺口。契约版本以
[CONTRACT-VERSION.md §1](CONTRACT-VERSION.md#1-当前冻结版本) 为唯一规范表：
产品发布基线 `v1.0.0`、wire 契约 `contract-v1.5.0`、docs-only tag
`contract-v1.5.1`（wire 字节不变）；`v1.1` 仅是 Emergency CA 等后续产品里程碑（不是契约版本号，非契约版本号）。

组件自有文档（每个仓库只维护自己的可部署资产）：

| 仓库 | 权威文档/资产 |
|---|---|
| `wuyuzaddd/ssh-cert-authority` | [compose 部署/配置/升级回滚](https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/deploy/compose/README.md)、`compose.yaml`、`deploy/compose/` 配置样例与 mock、`Dockerfile`、`ca-admin` 引导/管理 CLI、[性能 runbook](https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/docs/performance-testing.md)、`scripts/compose-smoke.sh`、`scripts/upgrade-rollback-smoke.sh` |
| `wuyuzaddd/ssh-ca-linux` | [systemd 安装/升级/回滚/排障](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/systemd.md)、[部署与打包](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/deployment.md)、`systemd/` units、`packaging/build-deb.sh`、`docs/config.example.json` |
| `wuyuzaddd/bwssh` | [CA 模式配置与运维](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode.md)、[Windows 安装/升级/回滚与 CA 模式部署](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode-deployment.md)、`installer/bwssh.iss`、`docs/ca-mode-samples/` |
| 本仓库 | 契约/schema/模型、跨组件规范与索引（不含实现或可部署代码） |

## 1. 前置条件与主机边界

- Linux 主机（参考环境 12 逻辑核 / 8 GiB RAM / 无 swap；本地盘至少留
  5 GiB 可用空间，见 [performance-baseline.md](performance-baseline.md)）。
- 工具：`git`、Go 1.24+、Docker Engine + Compose v2、`curl`、`openssl`、
  `python3`、`ssh-keyscan`、`ssh-keygen`；Linux 包构建另需 `dpkg-deb`。
  Windows 安装包由 GitHub Actions（`.NET 10`、Inno Setup 6）构建，不在
  本机强制安装 .NET 工具链；本地 `bwssh` 默认拒绝 `dotnet`，使用 CI。
- 仓库均检出在可互相引用的目录：契约仓库固定在 tag `contract-v1.5.1`
  （或包含同等 docs-only 内容的镜像），CA 仓库的 `go.mod` 通过
  `replace sshca.local/contract => ../sshCA-center/models/go` 引用契约；
  Linux 客户端同样使用该相对 replace。
- **数据边界**：Postgres 数据与 WAL 只放本地盘（或生产受支持持久卷），
  **不得**放到 NAS/SMB；NAS 仅用于 WORM 导出、报告和日志等 artifact。
- 凭据边界：仓库不提交 secrets、私钥、token、`.env`、DB dump；所有
  运行期秘密由部署环境生成或由 MDM/KMS/IdP 下发，权限 `0600`/`0700`。
- 出站 Go module 下载如需要代理，在构建前导出
  `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY`（Compose 会转发为 build args）。

## 2. 版本与组件边界

- **契约仓库**：只放 `api/openapi.yaml`、`schemas/`、`models/go/`、规范
  文档与校验脚本；不包含 CA/client 实现、Dockerfile、compose、systemd
  units、安装包或任何可部署代码。`contract-v1.5.1` 为 docs-only tag，
  wire 文件与 `contract-v1.5.0` 字节一致（由
  `scripts/check_docs_baseline.py` 的 SHA-256 清单守住）。
- **CA 服务**：真实 `/v1` 实现、Postgres 存储与迁移、mTLS/TLS、策略、
  signer-KMS HTTP seam（`openbao-transit`）、审计导出与离线验证器。
  Compose 中的 **mock OpenBao/mock IdP 仅用于开发/验收，不是生产安全
  边界**；生产必须替换为真实 KMS/HSM/OpenBao 与真实 IdP，并使用生产
  凭据与证书。
- **Linux 客户端**：`ssh-ca`、`ssh-ca-daemon`、`ssh-ca-trust-helper`、
  `ssh-ca-pam-helper` 与 `systemd/` units；可选 Avalonia GUI。
- **Windows GUI**：保留原有 Bitwarden 非 CA 模式；CA 模式通过 manifest、
  固定 TLS bundle 指纹与一次性注册 token 注册设备。macOS 继续
  deferred/manual，不得声称 macOS CI 绿。
- 任何新契约字段/端点/枚举变化都必须按
  [release-and-deployment.md](release-and-deployment.md) 与
  [CONTRACT-VERSION.md](CONTRACT-VERSION.md) 升级版本；本发布不改变 wire。

## 3. 获取与构建

```bash
# 契约仓库固定在发布 tag（CI 与 compose smoke 会校验 pin）
git clone --branch contract-v1.5.1 --depth 1 \
  https://github.com/wuyuzaddd/ssh-ca-center.git sshCA-center

# CA 仓库与 Linux 客户端放在契约仓库同级目录（满足 ../sshCA-center replace）
git clone https://github.com/wuyuzaddd/ssh-cert-authority.git
git clone https://github.com/wuyuzaddd/ssh-ca-linux.git
```

CA 构建（镜像由 compose 在首次启动时构建）：

```bash
cd ssh-cert-authority
SSHCA_CONTRACT_DIR="$PWD/../sshCA-center" docker compose -f compose.yaml build
```

Linux 构建与 `.deb` 安装包（不提交构建产物）：

```bash
cd ssh-ca-linux
./scripts/agent-test.sh                # 本地 CPU 受限；CI 无人工限制
packaging/build-deb.sh 1.0.0           # 输出到 dist/，由 CI 再次构建并校验
```

Windows 安装包由 `wuyuzaddd/bwssh` 的 GitHub Actions CI/Release 构建
（`bwssh-setup-<version>-x64.exe` / `-arm64.exe`）；本地不要运行
`dotnet build/test`，推送分支等待 CI 即可。

## 4. 配置秘密、Token、KMS、mTLS 与 IdP

原则：**配置样例只含非秘密值**；秘密由运行时生成或外部下发，并以最小
权限挂载到唯一需要它的进程。

- **Compose 参考栈**：`ca-dev-init` 一次生成运行期秘密/dev TLS 证书/
  dev 设备 CA 材料到相互隔离的本地 Docker volumes（`ca-secrets`、
  `postgres-secret`、`openbao-token`、`idp-token`）；CA 容器只读挂载
  `ca-secrets`，Postgres 只挂 `postgres-secret`，mock 服务各自只挂自己的
  token。`deploy/compose/ca.env` 只放地址、文件路径、signer key id、
  TTL 等非秘密配置；不要往其中加入密码、token、私钥或 HMAC 秘密。
- **生产替换**：`SSHCA_SIGNER_BACKEND` 使用真实 `openbao-transit` 或其
  他受支持的生产 KMS/HSM；`SSHCA_TLS_CERT_FILE`/`KEY_FILE`、
  `SSHCA_DEVICE_CA_CERT_FILE`/`KEY_FILE`、`SSHCA_OPENBAO_TOKEN` 等由
  生产 secret manager/文件注入；`SSHCA_POLICY_ATTRIBUTE_URL` 指向真实
  IdP/CMDB 适配器。生产 CA 私钥只存在于 KMS/HSM/OpenBao Transit，不
  落盘到仓库或普通配置卷。
- **一次性 enrollment token**：契约没有 HTTP 发 token 端点；由运维用
  `ca-admin enrollment-token issue` 或 MDM/CMDB 通过同一离线路径发放，
  绑定 device/client_type/Subject，只显示一次并写入 `0600` 文件，使用
  后立即删除；不要记录到日志或提交到仓库。
- **设备身份**：Linux 身份在 `0700` 目录、`0600` 文件（默认
  `/var/lib/ssh-ca/identity`）；Windows 用 DPAPI 保护
  `%LOCALAPPDATA%\BwSshAgent\ca\ca-identity.dat`。客户端只把临时私钥
  放内存/OS 受保护存储。
- **Target sshd 信任材料**：只信任 CA 公钥与 KRL：
  `TrustedUserCAKeys /etc/ssh/trusted_user_ca_keys`、
  `RevokedKeys /etc/ssh/revoked_keys`；由受信配置/MDM 或 root helper
  校验后安装，不能从不可信目录直接读取。

## 5. 零起点部署步骤（Compose → CA bootstrap → 注册）

以下命令与 `wuyuzaddd/ssh-cert-authority` 的 compose 栈一致：

```bash
cd ssh-cert-authority
export SSHCA_CONTRACT_DIR="$PWD/../sshCA-center"
docker compose -f compose.yaml up -d --build
```

等待一次性 `ca-init`、`ca-bootstrap` 完成及 `ca` 就绪；把运行期 dev TLS
CA 证书复制到临时目录（不要提交）：

```bash
docker compose -p <project> -f compose.yaml cp ca:/run/sshca/server-ca.pem ./server-ca.pem
curl --cacert ./server-ca.pem https://127.0.0.1:8443/healthz   # ok
curl --cacert ./server-ca.pem https://127.0.0.1:8443/readyz    # ready
```

`/healthz` 是 liveness，`/readyz` 对 Postgres 与当前 signer 真实签名
探测 fail-closed（失败返回 `503`）；两者属于内部运维面，不在客户端
OpenAPI 内。

签发一次性 token 并注册设备（以 Linux headless 为例）：

```bash
docker compose -p <project> -f compose.yaml run --rm --no-deps -T ca \
  ca-admin enrollment-token issue \
    --device-uuid 22222222-2222-4222-8222-222222222222 \
    --client-type LINUX_HEADLESS \
    --subject-uuid 11111111-1111-4111-8111-111111111111 \
    --subject-account smoke@corp.example.com \
    --subject-type HUMAN --ttl 1h --actor compose-operator
```

把输出的 `token:` 写入 `0600` 临时文件，使用 `POST /v1/devices/enroll`
（mTLS CSR + 一次性 token + `Idempotency-Key`）注册；之后用设备 mTLS
证书 + 设备 bearer token 访问 `/v1/ca/public-keys`、
`/v1/revocations/krl` 等接口。完整注册/审批/证书/KRL/轮换流程见
[CA compose 文档](https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/deploy/compose/README.md)
与 [CA-SERVICE.md](https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/CA-SERVICE.md)。

自动零起点验证（两轮干净栈；含就绪、enroll、mTLS bundle/ETag 304、
KRL、Target sshd 信任、安全负例与日志脱敏扫描）：

```bash
scripts/compose-smoke.sh
```

升级/回滚 smoke（保留数据/审计链验证，见 §8）：

```bash
scripts/upgrade-rollback-smoke.sh
```

## 6. Linux 客户端部署与 systemd

Linux 部署与打包细节见
[Linux systemd 文档](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/systemd.md)
与 [Linux 部署文档](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/deployment.md)。
最小步骤：

```bash
sudo apt-get install -y ssh-ca_1.0.0_amd64.deb   # 或按文档安装构建产物/二进制
sudo install -m 0644 /etc/ssh-ca/...              # 使用 docs/config.example.json 与 MDM ca-bundle
sudo systemd-tmpfiles --create /etc/tmpfiles.d/ssh-ca.conf
sudo systemctl daemon-reload
sudo systemctl enable --now ssh-ca-trust-sync.timer ssh-ca-audit-upload.timer \
  ssh-ca-trust.path ssh-ca-pam-helper.service
sudo -u ssh-ca ssh-ca enroll --config /etc/ssh-ca/config.json \
  --token-file /run/secrets/ssh-ca-enrollment-token
systemctl --user enable --now ssh-ca-daemon.service  # 每个 OS 用户一次
ssh-ca version && ssh-ca daemon status && ssh-ca trust status
```

- 由 `ssh-ca-trust-helper`（root，无网络能力）校验候选 bundle/KRL，运行
  `sshd -t` 并原子安装/失败回滚；`ssh-ca-daemon` 按 OS 用户隔离运行，
  不监听网络 socket；`ssh-ca-pam-helper` 只服务固定 Unix socket。
- `systemd/` units、tmpfiles、配置样例与安装包内容必须与发布 commit
  对应；安装/升级不得引入新权限或把私钥/令牌写进不安全位置。

## 7. Windows GUI / CA 模式部署

- 从 GitHub Release 或 CI artifact 获取
  `bwssh-setup-<version>-x64.exe` / `-arm64.exe`（无代码签名，遵循
  README 的 SmartScreen 提示与校验来源）。
- 默认 Bitwarden 非 CA 模式保持不变；启用 CA 模式时由 MDM 下发
  `manifest.json`、`targets.json`、固定 TLS bundle 及 SHA-256、一次性
  注册 token（放在仓库外、仅当前用户可读并注册后删除）。示例（无秘密）
  见 [bwssh CA 模式部署文档](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode-deployment.md)
  与 [bwssh CA 模式运维](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode.md)
  的 `docs/ca-mode-samples/`。
- 必填字段、文件 ACL/权限校验、`targets_sha256`、失败关闭、审批/
  BreakGlass/LocalGrant 行为以 `docs/ca-mode.md` 为准；客户端不会回退到
  Bitwarden，也不会伪造审批/设备生命周期审计。
- macOS 继续 deferred/manual（`run_macos=true` 才运行），本发布不声称
  macOS 绿。

## 8. 升级与回滚

### 8.1 升级

1. **契约**：按 [release-and-deployment.md](release-and-deployment.md)
   发布新契约 tag；下游 pin/副本/golden 同步后跑跨仓库检查；wire 未变
   时只更新 pin/docs。
2. **CA / compose**：备份 Postgres（本地盘，`pg_dump` 到 `0600` 文件），
   拉取新 commit，保持本地 Postgres volumes，执行
   `docker compose -f compose.yaml up -d --build`；等待
   `/healthz`/`/readyz`，再跑
   `scripts/compose-smoke.sh` 与 `scripts/upgrade-rollback-smoke.sh`。
   迁移向前幂等，启动前验证；不得删除或改写已发布审计链/entitlement/
   撤销状态。
3. **Linux**：安装新 `.deb`（或原子 `install -m 0755` 新二进制），重跑
   `systemd-tmpfiles --create`，重装/校验 units，`daemon-reload` 并重启
   服务/各用户 daemon；保留 `/etc/ssh-ca`、`/var/lib/ssh-ca/identity`、
   `/var/lib/ssh-ca/trust`、`/var/lib/ssh-ca/audit`。重启会按设计清除
   内存证书与 runtime LocalGrant，需要重新 PAM 再认证。
4. **Windows**：运行新版本安装包覆盖安装；用户数据
   `%LOCALAPPDATA%\BwSshAgent`（含 CA 身份/发件箱/设置）保留；不卸载
   时默认不清理。CA 模式需确认 manifest/targets/bundle 指纹与设备状态，
   必要时由 MDM 重新下发一次性 token 注册。

### 8.2 回滚

- **不声称自动回滚**；每个组件按验证过的步骤人工回滚，且不得删除或
  改写审计链、entitlement、撤销/KRL 状态。
- **CA**：Postgres 迁移是向前迁移；回滚到旧镜像仅在该 schema 与旧代码
  兼容时支持，否则必须恢复到升级前备份（`pg_dump` 备份文件可本地恢复
  到独立库/卷并启动旧镜像）。`scripts/upgrade-rollback-smoke.sh` 验证
  镜像切换/重启保留数据与审计链以及备份/恢复流程；不验证任意
  schema 降级。旧的 mock/开发卷不与新卷混用（混用会 key 冲突并 fail
  closed），清理用 `down -v`。
- **Linux**：重新安装上一版本 `.deb`/二进制与对应 units，重跑
  `systemd-tmpfiles --create`、`daemon-reload`，重启 root 服务与各用户
  daemon；保留身份/信任/审计目录，检查 `ssh-ca trust status` 与
  journal。runtime LocalGrant/临时证书不会恢复。
- **Windows**：可重新运行上一版本安装包覆盖安装（数据默认保留），或在
  卸载对话框选择保留数据后重装旧版；卸载时勾选删除本地数据会清除缓存
  密码库、CA 身份/发件箱/设置/PIN，需重新注册。

## 9. 排障与清理

- **Compose**：`docker compose -p <project> -f compose.yaml ps -a`、
  `logs ca ca-bootstrap mock-openbao postgres`；`/readyz` 503 时检查
  Postgres 与 signer/KMS（mock OpenBao 停止/token 不匹配会失败关闭）。
  端口冲突用 `SSHCA_COMPOSE_*_PORT` 或 smoke 脚本的自动端口。注意旧卷
  混用导致的 key 不一致：统一 `down -v` 后从零重建。
- **清理**：`docker compose -p <project> -f compose.yaml down -v
  --remove-orphans` 删除容器、网络和 `postgres-data`/`openbao-data`/
  `ca-secrets`/`ca-trust` 等本地卷；删除临时 token/私钥/TLS 文件。
- **Linux**：`systemctl status`/`journalctl -u ssh-ca-*` 与
  `journalctl --user -u ssh-ca-daemon.service`；`systemd-analyze verify`；
  常见错误（`daemon unavailable`、权限 0700/0600、PAM helper、trust
  helper 退出 75、状态文件不可用）见
  [Linux systemd 文档](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/systemd.md)。
- **Windows**：见
  [bwssh CA 模式配置与运维](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode.md)
  的排障表（manifest/TLS 指纹/权限、401/403 注册令牌、审批 403/409
  路由、PAM/再认证、LocalGrant 清除、BreakGlass 缓存/再认证、设备撤销）。

## 10. 验收证据、已知缺口与未执行人工门禁

- **自动化验证**：契约 `./scripts/agent-test.sh`（schema/OpenAPI/链接/
  文档基线/wire SHA-256/Go 模型）；CA `./scripts/agent-test.sh`、
  `scripts/compose-smoke.sh`、`scripts/upgrade-rollback-smoke.sh`；
  Linux `./scripts/agent-test.sh`（含真实 sshd 用例）与
  `packaging/build-deb.sh` + `dpkg-deb`/安装校验；bwssh Windows
  x64/arm64 CI 与 Linux CI（安装包构建/检查）。macOS CI 保持
  deferred/manual，不声称绿。
- **契约同步**：下游 pin/副本/golden 与 CI 仍指向 `contract-v1.5.1`
  （wire `contract-v1.5.0` 未变），运行
  `python3 scripts/check_downstream_sync.py` / 仓库本地
  `scripts/check_contract_sync.py` 与 `check_contract_pin.py`。
- **性能基线（诚实记录）**：T154 smoke PASS，但历史 CI-scale（20 万
  设备）未通过阈值，性能基线仍未达到（NOT met）；全量 profile
  （full profile）尚未运行，待 T156 在最终合并代码/参考环境重跑并
  留存报告。T151 的 `MarkIssued` 锁/查询与 signer 锁增加签发热路径
  开销，任何旧 report 不得作为 T151 后证据；本发布不声称容量/性能
  通过。
- **生产 KMS/HSM**：生产 KMS/HSM 自动换钥（auto key swap）仍是 operator
  后续（follow-up，见 T151/TODO）；compose mock OpenBao/IdP 不是生产
  边界。
- **人工验收门禁（独立记录，不得用 CI 替代）**：
  - 真实目标机 sshd 人工端到端验收：未执行。
  - 真实 CA + 客户端 BreakGlass 离线激活人工验收：未执行。
  两者必须在 S13 handoff/发布记录中保留“未执行”状态，完成后才记录
  日期/操作者/commit/tag/环境/证据路径与偏差。
- **T155 本地验证记录**：本指南的链接检查、契约仓库范围检查、
  CA compose/升级回滚 smoke、Linux 打包/systemd CI（本地未跑真实
  sshd 时可复用既有 CI 证据，推送后由 GitHub Actions 运行）、bwssh
  Windows/Linux CI（推送后运行）见各仓库 commit 消息与
  `.scratch/` 交接记录。发布整体是否可交付以 T156 最终验收和两轴
  审查结论为准，本阶段不提前声称全绿。
