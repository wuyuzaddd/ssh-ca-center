# Specs

本目录是项目的规格层。每个 spec 描述一个可验收的行为边界，不替代 OpenAPI/JSON Schema 契约。

> 当前仓库未配置 issue tracker / triage 标签，因此 spec 先落盘在此。若接入 issue tracker，请运行 `/setup-matt-pocock-skills`，再把本目录的 spec 发布并打 `ready-for-agent` 标签；发布时不要把 spec 内容和 issue 内容维护成两份。

## Specs

| Spec | 内容 |
|---|---|
| [000-project-overall.md](000-project-overall.md) | 项目总体目标、用户故事、实现决策、测试缝 |
| [001-s1-fix.md](001-s1-fix.md) | S1 共享脚手架与规范清理 |
| [002-s2-fix.md](002-s2-fix.md) | S2 设备能力、Subject 绑定、审批 token 修复 |
| [003-s3-fix.md](003-s3-fix.md) | S3 策略完整性、单设备、auto-sign、路由 |
| [004-s4-fix.md](004-s4-fix.md) | S4 Signer 类型复用、错误分类、证书不变量 |
| [005-s5-fix.md](005-s5-fix.md) | S5 Subject/审批主体、断言、LocalGrant、契约测试 |

## 测试缝约定

优先复用已有 seam，不新增低层 seam：

- **HTTP API seam**：`/v1` handler 通过 `httptest` + 内存 repository + fake signer；验证外部行为、状态码、错误码。
- **Postgres integration seam**：真实 Postgres + 迁移；验证事务、幂等、并发 revision、撤销队列。
- **Policy seam**：`Policy.Provider` 接口；YAML / OPA / AttributeProvider 各自单测，API 只验证接线。
- **Signer seam**：`Signer` / `Issuer` 接口；证书不变量用 `ssh-keygen -L` 做外部验证。
- **TLS enrollment seam**：真实 TLS 握手 + 客户端证书；验证 mTLS 与撤销。
- **Contract seam**：OpenAPI/JSON Schema 校验与契约测试；不手写第二套 DTO。

## 当前进度说明

截至本目录创建时：

- S0 完成，`contract-v1.0.0` 已打 tag。
- S1–S5 有实现，但按“代码有问题算未完成”的标准均未通过验收。
- S6–S14 未开始。
- 详细进度见 `../TODO.md` 与评审报告。
