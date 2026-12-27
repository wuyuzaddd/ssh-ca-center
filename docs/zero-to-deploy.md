# 跨组件零起点部署、升级与回滚指南（S13 / T155）

本指南从干净主机出发，把 `wuyuzaddd/ssh-ca-center`（契约）、
`wuyuzaddd/ssh-cert-authority`（CA/compose）、`wuyuzaddd/ssh-ca-linux`
（Linux 客户端）与 `wuyuzaddd/bwssh`（Windows GUI/CA 模式）串成一次可
重复的零起点部署，并给出升级/回滚、排障/清理和已知缺口。契约版本以
[CONTRACT-VERSION.md §1](CONTRACT-VERSION.md#1-当前冻结版本) 为唯一规范表：
产品发布基线 `v1.0.0`、wire 契约 `contract-v1.5.0`、docs-only tag
`contract-v1.5.3`（VMware Linux VM 参考环境与存储/RSS 预算修订；分阶段性能基线 S0–S4；wire 字节不变）；`v1.1` 仅是 Emergency CA 等后续产品里程碑（不是契约版本号）。

组件自有文档（每个仓库只维护自己的可部署资产）：

| 仓库 | 权威文档/资产 |
|---|---|
| `wuyuzaddd/ssh-cert-authority` | [compose 部署/配置/升级回滚](https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/deploy/compose/README.md)、`compose.yaml`、`deploy/compose/` 配置样例与 mock、`Dockerfile`、`ca-admin` 引导/管理 CLI、[性能 runbook](https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/docs/performance-testing.md)、`scripts/compose-smoke.sh`、`scripts/compose-e2e.sh`、`scripts/trust-lifecycle-e2e.sh`、`scripts/audit-export-e2e.sh`、`scripts/upgrade-rollback-smoke.sh` |
| `wuyuzaddd/ssh-ca-linux` | [systemd 安装/升级/回滚/排障](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/systemd.md)、[部署与打包](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/deployment.md)、`systemd/` units、`packaging/build-deb.sh`、`packaging/verify-deb.sh`、`docs/config.example.json` |
| `wuyuzaddd/bwssh` | [CA 模式配置与运维](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode.md)、[Windows 安装/升级/回滚与 CA 模式部署](https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode-deployment.md)、`installer/bwssh.iss`、`docs/ca-mode-samples/` |
| 本仓库 | 契约/schema/模型、跨组件规范与索引（不含实现或可部署代码） |

本指南中的“手动步骤”均可直接复制执行（无占位符）；参考
栈的自动化验收脚本只操作它们自己创建的隔离 Compose project、端口和
volumes，不会修改或验证你正在运行的手动/已有栈。

## 1. 前置条件与主机边界

- Linux 主机（参考验收环境：VMware Workstation 上单台 Linux 虚拟机，16 逻辑
  x86_64 vCPU / 16 GiB RAM / 无 swap / 本地 ext4 单文件 VMDK 可用空间至少
  20 GiB；本地存储总峰值预算 7 GiB、结束余量至少 2 GiB，见
  [performance-baseline.md](performance-baseline.md)）。
- 工具：`git`、Go 1.24+、Docker Engine + Compose v2、`curl`、`openssl`、
  `python3`、`ssh-keyscan`、`ssh-keygen`；Linux 包构建另需 `dpkg-deb`。
  Windows 安装包由 GitHub Actions（`.NET 10`、Inno Setup 6）构建，不在
  本机强制安装 .NET 工具链；本地 `bwssh` 默认拒绝 `dotnet`，使用 CI。
- 仓库均检出在可互相引用的目录：契约仓库固定在 tag `contract-v1.5.3`
  （或包含同等 docs-only 内容的镜像），CA 仓库的 `go.mod` 通过
  `replace sshca.local/contract => ../sshCA-center/models/go` 引用契约；
  Linux 客户端同样使用该相对 replace。
- **数据边界**：Postgres 数据与 WAL 只放本地盘（或生产受支持持久卷），
  **不得**放到 NAS/SMB/网络文件系统；参考验收使用 VM 本地 ext4 存储
  （路径可配置，例如 `/home/.../sshca-loadtest/{work,evidence}`），legacy
  `/data` 本地 ZFS 卷继续作为兼容环境被接受（写入
  `/data/sshca-loadtest/{work,evidence}`）；**不使用 NAS**，不得使用
  `/var/tmp` 或 `/mnt/sshca-nas`，本地证据记录 SHA-256，并记录解析后的
  本地路径、文件系统类型、容量/可用空间、IO 探测与 VM/存储偏差。
- 凭据边界：仓库不提交 secrets、私钥、token、`.env`、DB dump；所有
  运行期秘密由部署环境生成或由 MDM/KMS/IdP 下发，权限 `0600`/`0700`。
- 出站 Go module 下载如需要代理，在构建前导出
  `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY`（Compose 会转发为 build args）。

## 2. 版本与组件边界

- **契约仓库**：只放 `api/openapi.yaml`、`schemas/`、`models/go/`、规范
  文档与校验脚本；不包含 CA/client 实现、Dockerfile、compose、systemd
  units、安装包或任何可部署代码。`contract-v1.5.3` 为 docs-only tag，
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
git clone --branch contract-v1.5.3 --depth 1 \
  https://github.com/wuyuzaddd/ssh-ca-center.git sshCA-center

# CA 仓库与 Linux 客户端放在契约仓库同级目录（满足 ../sshCA-center replace）
git clone https://github.com/wuyuzaddd/ssh-cert-authority.git
git clone https://github.com/wuyuzaddd/ssh-ca-linux.git
```

CA 构建（镜像由 compose 在首次启动时构建）：

```bash
cd ssh-cert-authority
export SSHCA_CONTRACT_DIR="$PWD/../sshCA-center"
python3 scripts/check_contract_pin.py --contract-dir "$SSHCA_CONTRACT_DIR"
docker compose -f compose.yaml build
```

Linux 构建与 `.deb` 安装包（不提交构建产物）：

```bash
cd ssh-ca-linux
./scripts/agent-test.sh                # 本地 CPU 受限；CI 无人工限制
packaging/build-deb.sh 1.0.0           # 输出到 dist/，由 CI 再次构建并校验
packaging/verify-deb.sh dist/ssh-ca_1.0.0_*.deb
```

Windows 安装包由 `wuyuzaddd/bwssh` 的 GitHub Actions CI/Release 构建
（`bwssh-setup-<version>-x64.exe` / `-arm64.exe`）；本地不要运行
`dotnet build/test`，推送分支等待 CI 即可。

## 4. 配置秘密、Token、KMS、mTLS 与 IdP

原则：**配置样例只含非秘密值**；秘密由运行时生成或外部下发，并以最小
权限挂载到唯一需要它的进程。

- **Compose 参考栈**：Compose 服务 `ca-init`（镜像入口命令 `ca-dev-init`）
  一次生成运行期秘密/dev TLS 证书/dev 设备 CA 材料到相互隔离的本地
  Docker volumes（`ca-secrets`、`postgres-secret`、`openbao-token`、
  `idp-token`）；CA 容器只读挂载 `ca-secrets`，Postgres 只挂
  `postgres-secret`，mock 服务各自只挂自己的 token。
  `deploy/compose/ca.env` 只放地址、文件路径、signer key id、TTL 等非秘密
  配置；不要往其中加入密码、token、私钥或 HMAC 秘密。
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

## 5. 零起点部署步骤（Compose → CA bootstrap → 注册 → 审批/签发 → KRL）

### 5.1 Compose project 命名

下面手动命令统一显式使用 `-p "$PROJECT"`（示例 `PROJECT=sshca-demo`）。
如果直接执行不带 `-p` 的 `docker compose -f compose.yaml up -d --build`，
Compose 会根据当前目录名推导默认 project 名（例如在
`ssh-cert-authority` 目录下为 `ssh-cert-authority`，非字母数字转成 `-`
/小写）；之后所有 `docker compose` 命令都必须在同一目录执行，或显式传
同样的 `-p <推导出的名称>`，否则会操作另一套容器/卷。自动化脚本各自使用
每次运行唯一的 `sshca-s13-*` project，不与手动栈混用。

### 5.2 启动、就绪与一次性注册 token

```bash
cd ssh-cert-authority
export SSHCA_CONTRACT_DIR="$PWD/../sshCA-center"
export PROJECT=sshca-demo
export WORK="$HOME/sshca-demo"
umask 077 && mkdir -p "$WORK"

docker compose -p "$PROJECT" -f compose.yaml up -d --build

# 等待 ca-init/ca-bootstrap 完成、ca 就绪，并复制 dev TLS CA 证书到 0600 文件
docker compose -p "$PROJECT" -f compose.yaml cp \
  ca:/run/sshca/server-ca.pem "$WORK/server-ca.pem"
chmod 600 "$WORK/server-ca.pem"
for i in $(seq 1 120); do
  if [ "$(curl -fsS --max-time 3 --cacert "$WORK/server-ca.pem" \
    https://127.0.0.1:8443/readyz 2>/dev/null || true)" = "ready" ]; then
    break
  fi
  sleep 1
done
curl -fsS --cacert "$WORK/server-ca.pem" https://127.0.0.1:8443/healthz; echo
curl -fsS --cacert "$WORK/server-ca.pem" https://127.0.0.1:8443/readyz; echo
```

`/healthz` 是 liveness，`/readyz` 对 Postgres 与当前 signer 真实签名
探测 fail-closed（失败返回 `503`）；两者属于内部运维面，不在客户端
OpenAPI 内。下面的 `enroll_device` 是可直接执行的手动注册助手（与
`scripts/compose-smoke.sh` / `scripts/compose_e2e.py` 的请求体、文件权限
和 `Idempotency-Key` 语义一致）：

```bash
enroll_device() {
  # 用法: enroll_device <label> <device_uuid> <client_type> <hostname> \
  #         <subject_uuid> <subject_account>
  local label="$1" uuid="$2" ctype="$3" host="$4" subj="$5" acct="$6" token code
  token="$(docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
    ca-admin enrollment-token issue \
      --device-uuid "$uuid" --client-type "$ctype" \
      --subject-uuid "$subj" --subject-account "$acct" \
      --subject-type HUMAN --ttl 1h --actor zero-to-deploy \
    | sed -n 's/^token: //p')"
  [ -n "$token" ] || { echo "enrollment-token issue failed" >&2; return 1; }
  openssl ecparam -name prime256v1 -genkey -noout -out "$WORK/$label-key.pem"
  openssl req -new -key "$WORK/$label-key.pem" -out "$WORK/$label.csr.pem" \
    -subj "/CN=$host"
  python3 - "$WORK/$label.csr.pem" "$WORK/$label-enroll.json" \
    "$uuid" "$ctype" "$host" "$subj" "$acct" <<'PY'
import json, sys
csr = open(sys.argv[1], encoding="utf-8").read()
body = {
    "device_uuid": sys.argv[3], "hostname": sys.argv[5], "platform": "LINUX",
    "client_type": sys.argv[4], "subject_uuid": sys.argv[6],
    "subject_account": sys.argv[7], "csr_pem": csr,
}
with open(sys.argv[2], "w", encoding="utf-8") as f:
    json.dump(body, f)
PY
  printf 'Authorization: Bearer %s' "$token" > "$WORK/$label-enroll-auth"
  unset token
  code="$(curl -sS --max-time 15 --cacert "$WORK/server-ca.pem" \
    -o "$WORK/$label-enroll-response.json" -w '%{http_code}' \
    -X POST https://127.0.0.1:8443/v1/devices/enroll \
    -H @"$WORK/$label-enroll-auth" \
    -H "Idempotency-Key: zero-to-deploy-enroll-$label" \
    -H "Content-Type: application/json" \
    --data-binary @"$WORK/$label-enroll.json")"
  rm -f "$WORK/$label-enroll-auth" "$WORK/$label-enroll.json"
  [ "$code" = "201" ] || { echo "enroll $label returned HTTP $code" >&2; return 1; }
  python3 - "$WORK/$label-enroll-response.json" \
    "$WORK/$label-cert.pem" "$WORK/$label-auth" "$WORK/$label-device.json" <<'PY'
import json, sys
resp = json.load(open(sys.argv[1], encoding="utf-8"))
assert resp.get("mtls_certificate_pem") and resp.get("device_token"), resp
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(resp["mtls_certificate_pem"])
with open(sys.argv[3], "w", encoding="utf-8") as f:
    f.write("Authorization: Bearer %s\n" % resp["device_token"])
with open(sys.argv[4], "w", encoding="utf-8") as f:
    json.dump({k: resp.get(k) for k in (
        "device_uuid", "client_type", "approval_capable")}, f)
PY
  chmod 600 "$WORK/$label-key.pem" "$WORK/$label-cert.pem" "$WORK/$label-auth"
  rm -f "$WORK/$label-enroll-response.json" "$WORK/$label.csr.pem"
  echo "enrolled $label ($ctype, approval_capable=$(python3 -c \
    'import json,sys; print(json.load(open(sys.argv[1]))["approval_capable"])' \
    "$WORK/$label-device.json"))"
}

SUBJECT_UUID=11111111-1111-4111-8111-111111111111
SUBJECT_ACCOUNT=smoke@corp.example.com

# 请求证书的 Linux headless 设备（approval_capable=false）与同 Subject 的 GUI 审批设备
enroll_device headless 22222222-2222-4222-8222-222222222222 LINUX_HEADLESS \
  zero-to-deploy-headless "$SUBJECT_UUID" "$SUBJECT_ACCOUNT"
enroll_device approver 22222222-2222-4222-8222-222222222223 LINUX_GUI \
  zero-to-deploy-approver "$SUBJECT_UUID" "$SUBJECT_ACCOUNT"
```

Token 明文只存在于临时变量和 `0600` 文件，注册后立即删除；脚本/日志不会
打印 token。注册返回 device mTLS 证书 + 短期 device token，后续接口必须
同时使用 mTLS 与 `Authorization: Bearer <device_token>`。

### 5.3 请求、审批/决策、签发与证书安装

Compose dev 策略 `deploy/compose/policy.yaml` 要求 1 个审批，默认路由到
同 Subject 的 GUI 设备。**仅开发/测试栈**：dev CA 使用
`/run/sshca/token-hmac-secret` 做 HS256 内部审批令牌；生产必须由企业
IdP/Windows Hello 签发令牌并验证，不得使用本节读取 dev secret 的做法。
下面完整执行：生成临时 SSH 公钥 → `POST /v1/certificates` → 读取 dev
HMAC secret 生成 GUI approver JWT → 用审批设备私钥签名
`request_id + "\n" + expected_revision + "\n" + APPROVE` → 提交决策 →
轮询 `GET /v1/certificates/{request_id}` → 保存并安装 OpenSSH 证书。

```bash
ssh-keygen -q -t ed25519 -N '' -C '' -f "$WORK/id_ed25519"
TARGET_UUID=33333333-3333-4333-8333-333333333333
APPROVER_UUID=22222222-2222-4222-8222-222222222223

python3 - "$WORK/request.json" "$WORK/id_ed25519.pub" \
  "$SUBJECT_UUID" "$SUBJECT_ACCOUNT" "$TARGET_UUID" "$APPROVER_UUID" <<'PY'
import json, sys
pub = " ".join(open(sys.argv[2], encoding="utf-8").read().split()[:2])
body = {
    "public_key": pub, "ttl_seconds": 300, "principals": ["smoke"],
    "audit": {
        "ConnectionMode": "DIRECT", "Subject_UUID": sys.argv[3],
        "Subject_Account": sys.argv[4], "Subject_Type": "HUMAN",
        "Initiator_UUID": "22222222-2222-4222-8222-222222222222",
        "Initiator_Hostname": "zero-to-deploy-headless",
        "Initiator_IP": "10.10.20.15", "Initiator_Platform": "LINUX",
        "Target_UUID": sys.argv[5], "Target_Hostname": "zero-to-deploy-target",
        "Target_IP": "10.10.30.8", "App_Context": "ssh",
        "App_Context_Source": "DECLARED", "Approver_Device_UUID": sys.argv[6],
    },
}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(body, f)
PY

code="$(curl -sS --max-time 15 --cacert "$WORK/server-ca.pem" \
  --cert "$WORK/headless-cert.pem" --key "$WORK/headless-key.pem" \
  -o "$WORK/request-response.json" -w '%{http_code}' \
  -X POST https://127.0.0.1:8443/v1/certificates \
  -H @"$WORK/headless-auth" -H "Idempotency-Key: zero-to-deploy-cert-1" \
  -H "Content-Type: application/json" --data-binary @"$WORK/request.json")"
[ "$code" = "202" ] || { echo "POST /v1/certificates HTTP $code" >&2; exit 1; }
REQUEST_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' \
  "$WORK/request-response.json")"

# DEV/TEST ONLY: generate the HS256 approver JWT exactly as the CA's dev/internal
# token validator expects. Production uses IdP-federated approver tokens instead.
docker compose -p "$PROJECT" -f compose.yaml exec -T ca \
  cat /run/sshca/token-hmac-secret > "$WORK/token-hmac-secret"
chmod 600 "$WORK/token-hmac-secret"
python3 - "$WORK/approver-token.jwt" "$WORK/token-hmac-secret" \
  "$WORK/approver-cert.pem" "$APPROVER_UUID" "$SUBJECT_ACCOUNT" <<'PY'
import base64, hashlib, hmac, json, secrets, sys, time
now = int(time.time())
def b64(value):
    raw = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
pem = open(sys.argv[3], encoding="utf-8").read()
der = base64.b64decode("".join(l.strip() for l in pem.splitlines() if l and not l.startswith("-----")))
claims = {
    "sub": sys.argv[5], "aud": "sshca-approver", "role": "approver",
    "device_uuid": sys.argv[4], "amr": "WINDOWS_HELLO",
    "mtls_fingerprint_sha256": hashlib.sha256(der).hexdigest(),
    "iss": "sshca", "iat": now, "auth_time": now, "exp": now + 300,
    "jti": secrets.token_hex(16),
}
head, body = b64({"alg": "HS256", "typ": "JWT"}), b64(claims)
sig = hmac.new(open(sys.argv[2], "rb").read().strip(),
               f"{head}.{body}".encode(), hashlib.sha256).digest()
with open(sys.argv[1], "w", encoding="utf-8") as f:
    f.write(f"{head}.{body}.{base64.urlsafe_b64encode(sig).rstrip(b'=').decode()}")
PY
rm -f "$WORK/token-hmac-secret"
chmod 600 "$WORK/approver-token.jwt"

python3 - "$WORK/decision.json" "$WORK/approver-key.pem" \
  "$REQUEST_ID" "$APPROVER_UUID" "$SUBJECT_ACCOUNT" <<'PY'
import base64, datetime, json, subprocess, sys
request_id, approver_uuid, account = sys.argv[3], sys.argv[4], sys.argv[5]
payload = f"{request_id}\n0\nAPPROVE".encode()
sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", sys.argv[2]],
                     input=payload, capture_output=True, check=True).stdout
auth_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
body = {
    "decision": "APPROVE", "expected_revision": 0, "reason": "CHG-zero-to-deploy",
    "approver": {
        "account": account, "device_uuid": approver_uuid,
        "hostname": "zero-to-deploy-approver", "ip": "10.10.20.16",
        "auth_method": "WINDOWS_HELLO", "authenticated_at": auth_at,
        "assertion": base64.b64encode(sig).decode(),
    },
}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(body, f)
PY

code="$(curl -sS --max-time 15 --cacert "$WORK/server-ca.pem" \
  --cert "$WORK/approver-cert.pem" --key "$WORK/approver-key.pem" \
  -o "$WORK/decision-response.json" -w '%{http_code}' \
  -X POST "https://127.0.0.1:8443/v1/approvals/$REQUEST_ID/decision" \
  -H "Authorization: Bearer $(cat "$WORK/approver-token.jwt")" \
  -H "Idempotency-Key: zero-to-deploy-decision-1" \
  -H "Content-Type: application/json" --data-binary @"$WORK/decision.json")"
rm -f "$WORK/approver-token.jwt"
[ "$code" = "200" ] || { echo "decision HTTP $code" >&2; exit 1; }

# Poll certificate status and install the certificate file next to the private key.
for i in $(seq 1 60); do
  curl -sS --max-time 15 --cacert "$WORK/server-ca.pem" \
    --cert "$WORK/headless-cert.pem" --key "$WORK/headless-key.pem" \
    -H @"$WORK/headless-auth" \
    -o "$WORK/cert-status.json" \
    "https://127.0.0.1:8443/v1/certificates/$REQUEST_ID"
  state="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("status",""))' \
    "$WORK/cert-status.json")"
  [ "$state" = "ISSUED" ] && break
  [ "$state" = "PENDING" ] || [ "$state" = "APPROVED" ] || {
    echo "certificate request terminal state: $state" >&2; exit 1; }
  sleep 1
done
[ "$state" = "ISSUED" ]
python3 - "$WORK/cert-status.json" "$WORK/id_ed25519-cert.pub" <<'PY'
import json, sys
status = json.load(open(sys.argv[1], encoding="utf-8"))
cert = status["certificate"]["certificate"].strip() + "\n"
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(cert)
PY
chmod 644 "$WORK/id_ed25519-cert.pub"
ssh-keygen -L -f "$WORK/id_ed25519-cert.pub"
```

`Authorization: Bearer $(cat ...)` 会把令牌放进本地 curl argv（仅短生命周期
dev 示例）；正式脚本（`scripts/compose-smoke.sh`、`scripts/compose_e2e.py`）
改用 `0600` curl 配置文件 `-H @file` 并做日志脱敏扫描。运行证书时可显式
指定私钥与证书：
`ssh -i "$WORK/id_ed25519" -o CertificateFile="$WORK/id_ed25519-cert.pub" -l smoke ...`。

### 5.4 读取 CA bundle/KRL 并配置 Target sshd 信任

```bash
# 读取 CA public-key bundle（返回 ACTIVE + 未过期 DEPRECATED 公钥）并生成
# Target 的 TrustedUserCAKeys 文件（不信任 REVOKED key）。
curl -sS --max-time 15 --cacert "$WORK/server-ca.pem" \
  --cert "$WORK/headless-cert.pem" --key "$WORK/headless-key.pem" \
  -D "$WORK/bundle.headers" -o "$WORK/bundle.json" \
  -H @"$WORK/headless-auth" https://127.0.0.1:8443/v1/ca/public-keys
python3 - "$WORK/bundle.json" "$WORK/trusted_user_ca_keys" <<'PY'
import json, sys
bundle = json.load(open(sys.argv[1], encoding="utf-8"))
lines = [k["public_key"].strip() for k in bundle["keys"]
         if k.get("status") in ("ACTIVE", "DEPRECATED")]
assert lines, "bundle has no trusted CA keys"
open(sys.argv[2], "w", encoding="utf-8").write("\n".join(lines) + "\n")
PY

# 读取 KRL 并校验 OpenSSH 格式。
curl -sS --max-time 15 --cacert "$WORK/server-ca.pem" \
  --cert "$WORK/headless-cert.pem" --key "$WORK/headless-key.pem" \
  -D "$WORK/krl.headers" -o "$WORK/krl.bin" \
  -H @"$WORK/headless-auth" https://127.0.0.1:8443/v1/revocations/krl
ssh-keygen -Q -l -f "$WORK/krl.bin"
```

真实 Target 主机（root）配置 sshd 只信任上述材料，并在修改后先验证再重载：

```bash
sudo install -d -m 0755 /etc/ssh
sudo install -m 0644 "$WORK/trusted_user_ca_keys" /etc/ssh/trusted_user_ca_keys
sudo install -m 0644 "$WORK/krl.bin" /etc/ssh/revoked_keys
# 在 /etc/ssh/sshd_config（或 sshd_config.d/）中确保恰好使用这两个路径：
#   TrustedUserCAKeys /etc/ssh/trusted_user_ca_keys
#   RevokedKeys       /etc/ssh/revoked_keys
sudo sshd -t
sudo systemctl reload sshd
```

Compose 的 `target-sshd` 容器默认信任 `/trust/ca.pub`；若要手动向它安装
同一组文件（`scripts/trust-lifecycle-e2e.sh` 自动执行同样的步骤）：

```bash
docker compose -p "$PROJECT" -f compose.yaml cp \
  "$WORK/trusted_user_ca_keys" target-sshd:/etc/ssh/trusted_user_ca_keys
docker compose -p "$PROJECT" -f compose.yaml cp \
  "$WORK/krl.bin" target-sshd:/etc/ssh/revoked_keys
docker compose -p "$PROJECT" -f compose.yaml exec -T target-sshd sh -c \
  "sed -i 's|^TrustedUserCAKeys .*|TrustedUserCAKeys /etc/ssh/trusted_user_ca_keys|' /etc/ssh/sshd_config && chmod 644 /etc/ssh/trusted_user_ca_keys /etc/ssh/revoked_keys"
docker compose -p "$PROJECT" -f compose.yaml restart target-sshd
```

### 5.5 CA 公钥轮换与回滚（`ca-admin`）

以下为 dev/compose + mock OpenBao 的手动演练命令（生产用真实 KMS/HSM
创建新 key，再以同一 `ca-admin` 流程导入公钥；生产 KMS/HSM 自动换钥是
operator follow-up）。完整四阶段（并行信任、grace、签发热切换、收缩）
以及回滚/拒绝负例也由 `scripts/trust-lifecycle-e2e.sh` 自动执行。

```bash
# 1) 在 mock OpenBao 创建候选 dev 签名 key ca-candidate（DEV ONLY），导入公钥
#    为第二个 ACTIVE CA key（并行信任开始；旧 key 仍 ACTIVE）。
OPENBAO_TOKEN="$(docker compose -p "$PROJECT" -f compose.yaml exec -T mock-openbao \
  cat /run/sshca-openbao/openbao-token)"
CAND_PUB="$(curl -fsS -X POST -H "X-Vault-Token: $OPENBAO_TOKEN" \
  http://127.0.0.1:18200/dev/keys/ca-candidate | awk '{print $1" "$2}')"
unset OPENBAO_TOKEN
docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
  ca-admin key add --key-id compose-dev-ca-candidate --public-key "$CAND_PUB" \
    --reason "T155 rollback candidate" --actor zero-to-deploy

# 2) 回滚候选（尚未切换/废弃）：直接 revoke 候选 key，旧 ACTIVE key 保持
#    可用；随后重新读取 bundle/KRL 并更新 Target trust。
docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
  ca-admin key revoke --key-id compose-dev-ca-candidate \
    --reason "rotation aborted" --actor zero-to-deploy

# 3) 正式轮换：在 mock OpenBao 创建另一个新 key ca-next，导入并废弃旧 key，
#    并给出 >= max_ttl + clock_skew (3600 + 30 = 3630s，这里取 3700s) 的
#    grace period。
OPENBAO_TOKEN="$(docker compose -p "$PROJECT" -f compose.yaml exec -T mock-openbao \
  cat /run/sshca-openbao/openbao-token)"
NEXT_PUB="$(curl -fsS -X POST -H "X-Vault-Token: $OPENBAO_TOKEN" \
  http://127.0.0.1:18200/dev/keys/ca-next | awk '{print $1" "$2}')"
unset OPENBAO_TOKEN
docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
  ca-admin key add --key-id compose-dev-ca-next --public-key "$NEXT_PUB" \
    --reason "T155 rotation" --actor zero-to-deploy
NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
GRACE="$(date -u -d '+3700 seconds' +%Y-%m-%dT%H:%M:%SZ)"
docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
  ca-admin key deprecate --key-id compose-dev-ca \
    --replaced-by-key-id compose-dev-ca-next \
    --deprecated-at "$NOW" --grace-period-ends-at "$GRACE" \
    --reason "T155 cutover" --actor zero-to-deploy
# 切换 CA 使用的签名 key；旧 key 已 DEPRECATED，继续用它配置会 /readyz 503
# 且签发 fail-closed。
SSHCA_COMPOSE_SIGNER_KEY_ID=compose-dev-ca-next \
SSHCA_COMPOSE_OPENBAO_KEY_NAME=ca-next \
  docker compose -p "$PROJECT" -f compose.yaml up -d --force-recreate --no-deps ca
# 重新等待 /healthz=ok、/readyz=ready，并重新执行 5.4 的 bundle/KRL 读取与
# Target 信任更新（并行信任期旧+新公钥都应在 trusted_user_ca_keys 中）。

# 4a) 正常收缩（生产必须走这里）：grace_period_ends_at 到期前 grace gate 会
#     拒绝 revoke（ErrCAKeyGraceActive；仅明确 --emergency 才可提前应急撤销）。
#     先查询旧 key 的 grace_period_ends_at（Unix 时间戳），等待到期后再撤销：
GRACE_EPOCH="$(docker compose -p "$PROJECT" -f compose.yaml exec -T postgres sh -c \
  'export PGPASSWORD="$(cat /run/sshca-postgres/postgres-password)";
   psql -U sshca -d sshca -tAc "SELECT floor(extract(epoch from grace_period_ends_at))::bigint
     FROM ca_keys WHERE key_id = '\''compose-dev-ca'\''"')"
test -n "$GRACE_EPOCH" || { echo "compose-dev-ca has no grace_period_ends_at" >&2; false; }
echo "compose-dev-ca grace ends at epoch $GRACE_EPOCH; now $(date -u +%s)"
while [ "$(date -u +%s)" -lt "$GRACE_EPOCH" ]; do
  echo "waiting $((GRACE_EPOCH - $(date -u +%s)))s for grace_period_ends_at..."
  sleep 30
done
docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
  ca-admin key revoke --key-id compose-dev-ca \
    --reason "rotation complete" --actor zero-to-deploy
# 收缩后再次执行 5.4 更新 Target 信任并验证旧 key 证书失效、新 key 正常。
```

上面 4a 是正常生产收缩的**完整路径**（查询 -> 等待 -> 单次 revoke，真实等待约
3700s）；4a 执行完即完成收缩，不要再执行 4b/4c。若仅在**本地 dev/compose
演练**中不想真实等待，则跳过 4a，改为依次执行 4b（确定性 aging fixture，
与 T151 自动测试相同，只改本地 dev 库）与 4c（单次 revoke）；4b -> 4c 替代
4a，两条路径二选一，不可都执行（重复 revoke 会被状态机以
`ErrCAKeyStateTransition` 拒绝）。该 fixture 仅允许用于 dev/compose，禁止
对生产库执行，且不要与 `--emergency` 混用。生产真实紧急情况才显式加
`--emergency` 提前撤销 DEPRECATED key（审计记录 `emergency=true`，不替代
正常 grace 收敛）。

```bash
# 4b) 仅限本地 dev/compose 演练的确定性 fixture（替代 4a，不要在 4a 后
#     执行）：把旧 key 的 grace_period_ends_at 置为 1 秒前，避免真实等待；
#     返回 compose-dev-ca 才算成功。随后执行 4c 完成收缩。
AGED="$(docker compose -p "$PROJECT" -f compose.yaml exec -T postgres sh -c \
  'export PGPASSWORD="$(cat /run/sshca-postgres/postgres-password)";
   psql -U sshca -d sshca -v ON_ERROR_STOP=1 -tAc "WITH aged AS (
     UPDATE ca_keys SET grace_period_ends_at = now() - interval '\''1 second'\''
     WHERE key_id = '\''compose-dev-ca'\'' RETURNING key_id
   ) SELECT key_id FROM aged"')"
test "$AGED" = "compose-dev-ca" || { echo "aging fixture failed: $AGED" >&2; false; }

# 4c) 本地 dev 演练收缩（仅在 4b fixture 后执行；与 4a 二选一，不可重复
#     revoke）：
docker compose -p "$PROJECT" -f compose.yaml run --rm --no-deps -T ca \
  ca-admin key revoke --key-id compose-dev-ca \
    --reason "rotation complete" --actor zero-to-deploy
# 收缩后再次执行 5.4 更新 Target 信任并验证旧 key 证书失效、新 key 正常。
```

### 5.6 自动化脚本（隔离栈；不验证手动/已有栈）

以下脚本各自创建唯一的 Compose project、独立端口、本地 volumes，并在
成功/失败/中断时清理（`SSHCA_COMPOSE_KEEP=1` 可保留 project 供排查）。
它们覆盖的步骤与边界如下：

| 脚本 | 自动化覆盖 | 系统/人工边界 |
|---|---|---|
| `scripts/compose-smoke.sh` | pin 校验、构建、`/healthz`/`/readyz`、mock IdP、一次性 token 注册、mTLS bundle + ETag/304、KRL、Target sshd 信任公钥、安全负例、日志脱敏扫描、清理 | 脚本自动；CI 运行两轮 |
| `scripts/compose-e2e.sh` | GUI 注册、证书请求、dev approver token/签名断言/决策、签发轮询、证书安装与真实 Target sshd 登录、TransportHop、App Context 降级、双人审批、Single-Device Mode、审计/泄露扫描 | 脚本自动（使用 dev HMAC 审批令牌）；生产审批令牌由 IdP 提供 |
| `scripts/trust-lifecycle-e2e.sh` | 设备撤销与签发/续期/清理竞态、KRL ETag/304/`ssh-keygen -Q`、真实 Target sshd 拒绝撤销证书并断言日志、CA key 四阶段轮换/回滚/收缩、并行信任、真实第二 mock OpenBao key 签名切换、grace gate | 脚本自动；生产 KMS/HSM 自动换钥仍是 operator follow-up |
| `scripts/audit-export-e2e.sh` | 真实 CA 审计事件、WORM 导出、主机侧独立哈希链校验、`ca-audit-export`/`ca-audit-verify` 离线验证与篡改负例 | 脚本自动；导出 artifact 不提交仓库 |
| `scripts/upgrade-rollback-smoke.sh` | 隔离栈升级/回滚：确定性 previous-schema fixture（schema 停在 0017，最新迁移 0018 未应用）→ 当前镜像真实前向迁移 → 状态/bundle/KRL/审计链保持 → 离线审计验证 → 备份恢复（scratch + 实时回滚） | 不等同于任意旧二进制/schema 降级回滚；不验证正在运行的手动栈 |

```bash
cd ssh-cert-authority
export SSHCA_CONTRACT_DIR="$PWD/../sshCA-center"
scripts/compose-smoke.sh
scripts/compose-e2e.sh
scripts/trust-lifecycle-e2e.sh
scripts/audit-export-e2e.sh
scripts/upgrade-rollback-smoke.sh
```

## 6. Linux 客户端部署与 systemd

Linux 部署与打包细节见
[Linux systemd 文档](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/systemd.md)
与 [Linux 部署文档](https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/deployment.md)。
按包安装的最小零起点步骤（在 `ssh-ca-linux` 仓库根目录构建 `.deb` 后）：

```bash
packaging/build-deb.sh 1.0.0
sudo apt-get install -y ./dist/ssh-ca_1.0.0_amd64.deb

# 包 postinst 已通过 /usr/lib/sysusers.d/ssh-ca.conf（systemd-sysusers）创建
# ssh-ca 组/系统用户并执行 tmpfiles；下面显式校验并幂等重跑 tmpfiles。
sudo id ssh-ca && sudo getent group ssh-ca
sudo systemd-tmpfiles --create /usr/lib/tmpfiles.d/ssh-ca.conf
sudo install -m 0644 /usr/share/doc/ssh-ca/config.example.json /etc/ssh-ca/config.json
sudo install -m 0644 /usr/share/doc/ssh-ca/ssh-ca.env.example /etc/ssh-ca/ssh-ca.env
# MDM 下发固定 TLS trust anchor（必须与 CA 提供的一致）：
sudo install -m 0644 ca-bundle.pem /etc/ssh-ca/ca-bundle.pem

# 固定 PAM service（内容同 docs/auth.md；启用 pam helper 前必须存在）：
sudo tee /etc/pam.d/ssh-ca >/dev/null <<'EOF'
auth    required pam_unix.so
account required pam_unix.so
EOF
sudo chmod 0644 /etc/pam.d/ssh-ca

sudo systemctl daemon-reload
sudo systemctl enable --now ssh-ca-trust-sync.timer ssh-ca-audit-upload.timer \
  ssh-ca-trust.path ssh-ca-pam-helper.service

# 一次性 enrollment token：先确保 /run/secrets 存在，再由 ssh-ca 拥有 0600 文件。
sudo install -d -m 0755 root:root /run/secrets
sudo install -o ssh-ca -g ssh-ca -m 0600 /dev/null \
  /run/secrets/ssh-ca-enrollment-token
# 将 ca-admin enrollment-token issue 输出写入该文件（不要写入 shell 历史/日志），然后：
sudo -u ssh-ca ssh-ca enroll --config /etc/ssh-ca/config.json \
  --token-file /run/secrets/ssh-ca-enrollment-token
sudo rm -f /run/secrets/ssh-ca-enrollment-token

# 每个 OS 用户一次（包提供 /usr/lib/systemd/user/ssh-ca-daemon.service；
# 如需覆盖可复制到 ~/.config/systemd/user/）。
systemctl --user daemon-reload
systemctl --user enable --now ssh-ca-daemon.service
ssh-ca version && ssh-ca daemon status && sudo -u ssh-ca ssh-ca trust status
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
- macOS 继续 deferred/manual：`ci.yml` 的 macOS job 仅在手动
  `run_macos=true` 时运行，`release.yml` 在 release published 或手动
  `platform=all|macos` 时也会包含 macOS job；推送/PR CI 不运行 macOS，本
  发布不声称 macOS 绿。

## 8. 升级与回滚

> 注意：`scripts/compose-smoke.sh` 与 `scripts/upgrade-rollback-smoke.sh`
> 都创建**独立的全新 project/volumes/端口**，它们验证的是新栈可部署性
> 和脚本化升级/恢复流程，**不会验证或替代**你正在运行的手动/线上栈升级。
> 升级已有栈后必须按 8.2 的命令在**该栈**上做升级后检查。

### 8.1 升级

1. **契约**：按 [release-and-deployment.md](release-and-deployment.md)
   发布新契约 tag；下游 pin/副本/golden 同步后跑跨仓库检查；wire 未变
   时只更新 pin/docs。
2. **CA / compose**：备份 Postgres（本地盘，`pg_dump` 到 `0600` 文件），
   拉取新 commit，保持本地 Postgres volumes，更新/重建 CA 容器：
   ```bash
   docker compose -p "$PROJECT" -f compose.yaml up -d --build
   ```
   等待 `/healthz`/`/readyz`，然后按 8.2 在**同一 project/volumes**上核对
   schema 迁移、bundle/KRL、审计链 head/离线导出验证与设备状态；样本
   smoke 脚本只在独立新栈运行，不验证这次升级。
   迁移向前幂等，启动前验证；不得删除或改写已发布审计链/entitlement/
   撤销状态。
3. **Linux**：用 `sudo apt-get install -y ./dist/ssh-ca_1.1.0_amd64.deb` 升级
   新 `.deb`（替换为新构建的版本/路径；apt 解析依赖；或原子 `install -m 0755`
   新二进制），重跑
   `systemd-tmpfiles --create /usr/lib/tmpfiles.d/ssh-ca.conf`，重装/校验
   units，`daemon-reload` 并重启服务/各用户 daemon；保留 `/etc/ssh-ca`、
   `/var/lib/ssh-ca/identity`、`/var/lib/ssh-ca/trust`、
   `/var/lib/ssh-ca/audit`。重启会按设计清除内存证书与 runtime
   LocalGrant，需要重新 PAM 再认证。
4. **Windows**：运行新版本安装包覆盖安装；用户数据
   `%LOCALAPPDATA%\BwSshAgent`（含 CA 身份/发件箱/设置）保留；不卸载
   时默认不清理。CA 模式需确认 manifest/targets/bundle 指纹与设备状态，
   必要时由 MDM 重新下发一次性 token 注册。

### 8.2 升级后 live-stack 验证命令（必须针对升级的 `$PROJECT` 执行）

```bash
# 1) 健康/就绪（fail-closed）
curl -fsS --cacert "$WORK/server-ca.pem" https://127.0.0.1:8443/healthz; echo
curl -fsS --cacert "$WORK/server-ca.pem" https://127.0.0.1:8443/readyz; echo

# 2) 已注册设备的 mTLS bundle/KRL 与 KRL 格式
curl -sS --cacert "$WORK/server-ca.pem" \
  --cert "$WORK/headless-cert.pem" --key "$WORK/headless-key.pem" \
  -o "$WORK/bundle-after.json" -H @"$WORK/headless-auth" \
  https://127.0.0.1:8443/v1/ca/public-keys
curl -sS --cacert "$WORK/server-ca.pem" \
  --cert "$WORK/headless-cert.pem" --key "$WORK/headless-key.pem" \
  -o "$WORK/krl-after.bin" -H @"$WORK/headless-auth" \
  https://127.0.0.1:8443/v1/revocations/krl
ssh-keygen -Q -l -f "$WORK/krl-after.bin"

# 3) 状态与迁移版本（只读；不要把 dump/密码提交到仓库或放入共享存储）
docker compose -p "$PROJECT" -f compose.yaml exec -T postgres sh -c \
  'export PGPASSWORD="$(cat /run/sshca-postgres/postgres-password)";
   psql -U sshca -d sshca -tAc "
     SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 3;
     SELECT count(*) FROM devices;
     SELECT last_seq || '\'' '\'' || last_hash FROM audit_chain WHERE id=1;"'

# 4) 在运行中的 CA 容器内导出并离线验证审计链（产物临时、退出即删）
docker compose -p "$PROJECT" -f compose.yaml exec -T ca sh -c \
  'd="$(mktemp -d)"; ca-audit-export -action export -dir "$d" -limit 1000 &&
   ca-audit-export -action verify -dir "$d"; rc=$?; rm -rf "$d"; exit $rc'
```

### 8.3 回滚

- **不声称自动回滚**；每个组件按验证过的步骤人工回滚，且不得删除或
  改写审计链、entitlement、撤销/KRL 状态。
- **CA**：Postgres 迁移是向前迁移；回滚到旧镜像仅在该 schema 与旧代码
  兼容时支持，否则必须恢复到升级前备份（`pg_dump` 备份文件可本地恢复
  到独立库/卷并启动旧镜像/当前兼容镜像）。`scripts/upgrade-rollback-smoke.sh`
  验证的是**确定性 previous-schema fixture + 当前镜像前向迁移 + 备份恢复
  回滚**（隔离栈），不验证任意旧二进制/schema 降级；当前没有更早的
  v1.0.0 发布镜像，因此不把同一镜像 retag 冒充上一版本镜像。旧的
  mock/开发卷不与新卷混用（混用会 key 冲突并 fail closed），清理用
  `down -v`。
- **Linux**：重新安装上一版本 `.deb`/二进制与对应 units，重跑
  `systemd-tmpfiles --create /usr/lib/tmpfiles.d/ssh-ca.conf`、
  `daemon-reload`，重启 root 服务与各用户 daemon；保留身份/信任/审计
  目录，检查 `ssh-ca trust status` 与 journal。runtime LocalGrant/临时
  证书不会恢复。
- **Windows**：可重新运行上一版本安装包覆盖安装（数据默认保留），或在
  卸载对话框选择保留数据后重装旧版；卸载时勾选删除本地数据会清除缓存
  密码库、CA 身份/发件箱/设置/PIN，需重新注册。

## 9. 排障与清理

- **Compose**：`docker compose -p "$PROJECT" -f compose.yaml ps -a`、
  `logs ca ca-bootstrap mock-openbao postgres`；`/readyz` 503 时检查
  Postgres 与 signer/KMS（mock OpenBao 停止/token 不匹配会失败关闭）。
  端口冲突用 `SSHCA_COMPOSE_*_PORT` 或 smoke 脚本的自动端口。注意旧卷
  混用导致的 key 不一致：统一 `down -v` 后从零重建。
- **清理**：`docker compose -p "$PROJECT" -f compose.yaml down -v
  --remove-orphans` 删除容器、网络和 `postgres-data`/`openbao-data`/
  `ca-secrets`/`ca-trust` 等本地卷；删除 `$WORK` 下的临时 token/私钥/
  TLS 文件。`ca-init` 服务退出非零时检查其日志（`ca-dev-init` 会拒绝
  符号链接、目录、错误权限和损坏文件）；`down -v` 后重建。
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

- **S13 最终收尾状态（T156，2026-12-27）**：产品 `v1.0.0`；wire 契约 `contract-v1.5.0` 冻结且字节未变；docs-only tag `contract-v1.5.3` 位于 `integration/s13` 的 T167 合并提交 `64c110d713f2c2c538900bc425860a11a4d6ea69`。T156 文档前的最终 CA 集成为 `687b19d242444558b67c9102e59a3b13612ab423`（T164 文档 PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/22 合并，含 T171 PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/20 `bb887e0` 与 T172 PR https://github.com/wuyuzaddd/ssh-cert-authority/pull/21 `c4d574e`）；下游已同步到 `contract-v1.5.3`（Linux `352f8e4`、bwssh `ca9a0e1`、CA T168 合并 `a91f970` 更早完成）。T156 closeout 验证/CI/PR merge 结果跟踪在本地 `.scratch/s13-handoff.md` 与 issue https://github.com/wuyuzaddd/ssh-ca-center/issues/175（最终结果在完成时记录）。
- **自动化验证**：契约 `./scripts/agent-test.sh`（schema/OpenAPI/链接/
  文档基线/wire SHA-256/Go 模型/Python 正负测试）；CA `./scripts/agent-test.sh`、
  `scripts/compose-smoke.sh`、`scripts/compose-e2e.sh`、
  `scripts/trust-lifecycle-e2e.sh`、`scripts/audit-export-e2e.sh`、
  `scripts/upgrade-rollback-smoke.sh`；Linux `./scripts/agent-test.sh`
  （含真实 sshd 用例）与 `packaging/build-deb.sh` + `packaging/verify-deb.sh`
  （含 setuid/setgid 负例自检）；bwssh Windows x64/arm64 CI 与 Linux CI
  （安装包构建/静默安装卸载验证，确认 app 文件被移除且
  `%LOCALAPPDATA%\BwSshAgent` 数据保留）。macOS CI 保持
  deferred/manual，不声称绿。
- **T156 最终收尾验证（2026-12-27）**：契约 `./scripts/agent-test.sh`
  与链接检查/`check_docs_baseline.py`/Python 正负测试通过；CA 全量测试与
  Postgres 集成（含 T171/T172 回归）通过；Linux `scripts/agent-test.sh`
  （含真实 sshd 用例）与 `.deb` 构建/校验通过；bwssh 按仓库规则本地不运行
  `dotnet`，由 CI 覆盖 Windows x64/arm64 + Linux；跨仓库
  `python3 scripts/check_downstream_sync.py --require-all` 通过；macOS CI
  继续 deferred/manual，不声称绿。最终 closeout 分支验证/CI/PR merge 结果跟踪在
  `.scratch/s13-handoff.md` 与
  https://github.com/wuyuzaddd/ssh-ca-center/issues/175（最终结果在完成时记录）。
- **契约同步**：下游 pin/副本/golden 与 CI 已同步到 `contract-v1.5.3`
  （wire `contract-v1.5.0` 未变），由 T168（wuyuzaddd/ssh-ca-center#188）
  完成：CA 合并 `a91f970`、Linux `352f8e4`、bwssh `ca9a0e1`；运行
  `python3 scripts/check_downstream_sync.py --require-all` 与下游仓库本地
  `scripts/check_contract_sync.py`、`check_contract_pin.py` 校验通过。
- **性能基线（诚实记录）**：按 `contract-v1.5.3` 修订后的 VMware Linux VM
  参考环境（16 vCPU/16 GiB/无 swap/本地 ext4 VMDK；Postgres ≤6 GiB/temp
  ≤1 GiB/总峰值 ≤7 GiB）与分阶段基线（S0 5k → S1 20k → **S2 50k 当前目标**
  → S3 100k 仅 S2 顺利通过且用户确认后 → S4 200k legacy 非阻断 stretch），
  **当前目标 S2 已通过**：
  - T164 官方阶段性验收（2026-12-27，CA `c4d574ef35032c70848f4f704534f277854a0210` /
    `contract-v1.5.3`，安静 VM 16 vCPU/16 GiB/无 swap/本地 ext4）：S0
    stage0-5k PASS（30000/30000，250 req/s，1250 audit/s）；S1 stage1-20k
    PASS（59999/59999，499.992 req/s，2500 audit/s）；S2 stage2-50k PASS
    3/3 轮（299998/299998/299997 legal，0 failed/5xx，
    999.993/999.993/999.990 req/s，5000 audit/s，每轮 1.8M audit events
    accepted/exported 零 timeout/loss/duplicate/error，`export_verified=true`，
    chain 1,980,000；PG RSS ≤3,489,660,928 B <3,758,096,384 B，PG CPU
    2.91/3.27/2.95 of 4 cores，storage PG 6,092,086,485–6,095,846,613 B
    <6,442,450,944 B，cleanup/ETag PASS）。
  - 证据：host compact
    `/data/sshca-loadtest/evidence/t164-official-stage0-5k-20261227T080211Z/`、
    `/data/sshca-loadtest/evidence/t164-official-stage1-20k-20261227T080211Z/`、
    `/data/sshca-loadtest/evidence/t164-official-stage2-50k-20261227T080211Z/`；
    S2 report SHA-256
    `757a480d439adfbf0ded07d2ff2d436be9b9cf14ad615677a52b9bf3e52a80b0`；
    summary SHA-256
    `68d5b6aa0f1fe642c690d7524430c20827e20db2c93ad04f75fbf239d2678b03`；
    完整 WORM 保留在 VM。
  - S3 100k **未运行**，需要用户显式确认；S4 200k legacy **未运行**，
    为非阻断 stretch；**不声称 S3/S4 容量/性能**。
  - 历史记录（非当前状态）：历史 T154 smoke PASS、历史 20 万规模
    CI-scale 旧基线失败保留为历史；历史失败记录中旧基线性能未达到
    （NOT met），早先 T164 试验及 2026-12-27 pre-fix `2d3e70b` 的失败
    （含 T171 stale-plan timeout 与外部用户 htop 全局停顿）也保留为历史，
    且早期 S2 尚未完成验收；T171（PR
    https://github.com/wuyuzaddd/ssh-cert-authority/pull/20）与 T172（PR
    https://github.com/wuyuzaddd/ssh-cert-authority/pull/21，并用
    `plan_cache_mode=force_custom_plan` 修复 pending-link/idempotency stale
    plans）修复了 stale query-plan 缺陷；外部用户 htop/console 干扰属于独立环境事件，由安静 VM 官方重跑规避，T154/T157 历史阈值失败另列为历史，不代表当前状态。T151 的 `MarkIssued` 锁/查询与 signer 锁
    增加签发热路径开销，任何旧 report 不得作为 T151 后证据。
- **生产 KMS/HSM**：生产 KMS/HSM 自动换钥（auto key swap）仍是 operator
  后续（follow-up，见 T151/TODO）；compose mock OpenBao/IdP 不是生产
  边界。T151 只演练 trust metadata 生命周期与 mock 双 key 切换。
- **人工验收门禁（独立记录，不得用 CI 替代）**：
  - 真实目标机 sshd 人工端到端验收：未执行。
  - 真实 CA + 客户端 BreakGlass 离线激活人工验收：未执行。
  两者必须在 S13 handoff/发布记录中保留“未执行”状态，完成后才记录
  日期/操作者/commit/tag/环境/证据路径与偏差。
- **平台与延后事项（诚实范围）**：macOS 继续 deferred/manual，不声称绿；
  Android S14 尚未开始；Emergency CA 为可选产品 v1.1 里程碑（不是契约版本号，
  不在 v1.5/v1 启用、不提供任何端点；若启用需单独契约/tag）；SIEM/WORM
  连接器未实现；WORM `PurgeFiles` 前缀顺序与生产 `VerifyChainHead` 调用方
  仍为延后工程项；T155 升级/回滚 smoke 验证隔离栈的 previous-schema
  fixture 前向迁移与备份恢复，不验证任意旧二进制/schema 降级。
- **T155 本地验证记录（历史）**：本指南的链接检查、契约仓库范围检查、
  CA compose/升级回滚 smoke、Linux 打包/systemd CI、bwssh Windows/Linux CI
  的当时记录见各仓库 commit 消息与 `.scratch/` 交接记录；当前最终状态以本节
  S13 收尾状态与 T156 记录为准。
