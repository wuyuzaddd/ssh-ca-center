# SSH CA Context

本仓库描述企业 SSH 短时效证书与审计系统的统一语言。术语以本文件为准；接口字段可以保留历史拼写，但文档与设计讨论使用下列名称。

## Identity

**Subject**:
发起访问的人或工作负载；由其稳定身份标识，而不是由设备标识。
_Avoid_: User（当可能指设备时）、Account（当可能指设备账号时）

**Subject UUID**:
**Subject** 的稳定标识，来自企业 IdP 或 CA 本地账号；不是设备 UUID。
_Avoid_: User ID、Principal

**Initiator**:
实际提交证书申请的**设备**。
_Avoid_: Client（当可能指 Subject 时）、Source host

**Approver**:
执行批准或拒绝的**Subject**；只有 GUI 客户端能承担审批。
_Avoid_: Signer（旧 CA 术语）、Admin

**Approver Device**:
具备 GUI、`approval_capable=true`，可以接收审批请求的设备。
_Avoid_: Forwarder、Windows host

**GUI Client**:
带交互界面、可审批的客户端，包括 Windows GUI、Linux GUI、Android GUI。
_Avoid_: Desktop（当 Linux headless 也存在时）

**Headless Client**:
无审批 UI、只负责申请、轮询、信任同步的 Linux 客户端。
_Avoid_: Agent（当指 GUI agent 时）

## Connection

**Direct**:
**Initiator** 直接连接 **Target**，没有 **TransportHop**。
_Avoid_: Local、No-jump

**Via Transport Hop**:
**Initiator** 通过一个只做 TCP/ProxyJump 的 **TransportHop** 连接 **Target**。
_Avoid_: Forwarder mode、Jump mode

**TransportHop**:
只转发 TCP、不持有目标证书的跳板主机；v1 契约统一使用 `TransportHop`，不得新增 `Forwarder` 字段。
_Avoid_: Forwarder、Bastion（当强调只转发时）、Relay（当指自定义数据面时）

**TransportHop Session ID**:
用于把 **Initiator** 声明与 **TransportHop** 日志关联的会话标识。
_Avoid_: Request ID、SSH session ID

**Target**:
最终被 SSH 登录的设备。
_Avoid_: Destination（当可能指 URL/主机名时）

**App Context**:
触发连接的应用语义，例如 `vscode`、`cmd`、`ssh`；不是进程名本身。
_Avoid_: Application、Process

**Principal**:
SSH 证书中授权的目标账号名；绝不是设备 UUID。
_Avoid_: Subject、User UUID

## Approval

**Approval Request**:
等待人工决策的证书申请；在 GUI 上表现为 Toast/审批窗口。
_Avoid_: Pending cert、Sign request（旧 CA 术语）

**Local Grant**:
客户端本地的免审批授权，作用域是设备、进程实例、Target、Principal 和公钥指纹；锁屏/退出即失效。v1 的进程实例由客户端本地强制，CA 只验签，服务端强绑定属于 v2。
_Avoid_: Permanent approval、Server-side grant

**Auto-Sign Mode**:
**Local Grant** 的一种预设；在有效期内跳过人工审批，但不改变证书 TTL，也不允许离线签发。
_Avoid_: Never ask、Permanent approval

**Single-Device Mode**:
只有一个 GUI 设备可用时，允许 `required_approvals=1` 的部署模式；不会伪造第二个审批人。
_Avoid_: Single-user bypass、Self-approval mode

**Approval Fallback**:
指定 **Approver Device** 在超时未响应后，按策略向同一 **Subject** 的其他 GUI 设备开放审批。
_Avoid_: Broadcast、Escalation

**Approver Device Revocation**:
审批设备 60 天无审批或 30 天无心跳后自动失去审批能力，需 CA 或另一台 GUI 重新指定。
_Avoid_: Device ban、Lockout

## Certificates

**Certificate Request**:
一次申请单，包含公钥、TTL、Principal 与审计元数据；服务端生成 `RequestID`。
_Avoid_: CSR（这是 SSH 证书，不是 X.509 CSR）

**Issued Certificate**:
CA 签发的短时效 OpenSSH 用户证书；只绑定 **Principal**，不绑定设备 UUID。
_Avoid_: Token、Credential

**CA Public Key Bundle**:
全量客户端拉取的受信 CA 公钥集合，状态为 `ACTIVE`、`DEPRECATED`、`REVOKED`。
_Avoid_: Trust store（当指本机文件时）、CA list

**KRL**:
OpenSSH Key Revocation List，用于按证书序列号紧急吊销。
_Avoid_: CRL（X.509 概念）

**BreakGlass Certificate**:
CA 在线时预签发的离线缓存证书，绑定专用应急密钥；不是设备自签证书。
_Avoid_: Self-signed cert、Offline cert

**BreakGlass Entitlement**:
管理员对某个 **Subject** 和一组 **Target** 的限时离线应急授权；在有效期内覆盖缓存证书的首次签发与续期审批，表达时间窗口与撤销状态，而不是单张证书。
_Avoid_: Emergency CA、Permanent approval、Offline grant

**BreakGlass Activation**:
操作者离线使用缓存证书启用应急访问的过程或尝试：要求本地再认证、说明理由、显式确认，并记录成功或失败结果（失败尝试也记录实际布尔值/原因）；它不签发新证书。
_Avoid_: Offline issuance、Self-signed cert

**Emergency CA**:
独立于主 CA 的离线应急信任锚；仅在 BreakGlass 缓存不可用且企业显式启用单独契约时才会存在，不属于 v1/v1.5。
_Avoid_: Backup CA、Offline CA（当指主 CA 的离线副本时）

## Policy & Audit

**Policy Provider**:
返回 `ALLOW`/`DENY`、TTL 上限、审批人数与自动签发资格的策略组件；失败时 fail-closed。
_Avoid_: Authorizer、Rules engine

**Audit Event**:
不可变的授权/审批/签发记录，以 `RequestID` 串联；真实连接由目标机 sshd 日志补充。
_Avoid_: Log line、Access log（当指 sshd 日志时）

**Observed Source IP**:
CA 或可信反向代理实际看到的传输源 IP，用于校准客户端声明的 IP。
_Avoid_: Client IP（当指声明值时）
