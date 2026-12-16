#!/usr/bin/env python3
"""Validate the docs-only contract-v1.5.1 release baseline and normative docs.

This gate complements validate_contract.py / check_links.py. It checks:
  1. docs/CONTRACT-VERSION.md declares the docs-only tag contract-v1.5.1,
     wire baseline contract-v1.5.0, product baseline v1.0.0 and OpenAPI 1.5.0;
  2. the cross-component normative docs exist and cover the required audit
     chain/export, security, performance and release/deployment rules;
  3. the top-level README and docs index link the normative documents;
  4. the deprecated "S12 as v1.1" ambiguity is not reintroduced, and v1.1 is
     explicitly a product milestone rather than a contract version.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_DOCS = [
    "README.md",
    "docs/README.md",
    "docs/CONTRACT-VERSION.md",
    "docs/audit-chain-and-export.md",
    "docs/security-baseline.md",
    "docs/performance-baseline.md",
    "docs/release-and-deployment.md",
]

# Tokens that must appear in each normative document. Keep these focused on
# normative requirements, not exact prose, so wording can evolve without
# weakening the gate.
CONTENT_CHECKS = {
    "docs/audit-chain-and-export.md": [
        "Prev_Record_Hash",
        "Record_Hash",
        "RFC 8785",
        "SHA-256",
        "genesis",
        "purge",
        "projection_version",
        "rejected_event_ids",
        "batch_header",
        "anchor_header",
        "manifest.jsonl",
        ".sha256",
        "offline",
        "ca-audit-verify",
        "batch_hash",
        "LEGACY_BATCH",
        "服务端生成字段",
    ],
    "docs/security-baseline.md": [
        "mTLS",
        "POST /v1/devices/enroll",
        "enrollmentToken",
        "adminToken",
        "deviceToken",
        "approverToken",
        "claims",
        "exp",
        "CSRF",
        "fail-closed",
        "私钥",
        "日志",
        "healthz",
        "readyz",
        "metrics",
    ],
    "docs/performance-baseline.md": [
        "200,000",
        "1,000 req/s",
        "5,000",
        "500",
        "If-None-Match",
        "304",
        "12",
        "8 GiB",
        "warmup",
        "p95",
        "p99",
        "99.9%",
        "零丢失",
        "资源预算",
        "清理",
        "PR CI",
        "CI 规模",
        "全量 profile",
    ],
    "docs/release-and-deployment.md": [
        "v1.0.0",
        "contract-v1.5.0",
        "contract-v1.5.1",
        "v1.1",
        "healthz",
        "readyz",
        "metrics",
        "Windows",
        "macOS",
        "真实目标机 sshd",
        "BreakGlass 离线激活",
        "升级",
        "回滚",
    ],
}

INDEX_LINKS = {
    "README.md": [
        "docs/audit-chain-and-export.md",
        "docs/security-baseline.md",
        "docs/performance-baseline.md",
        "docs/release-and-deployment.md",
        "docs/README.md",
    ],
    "docs/README.md": [
        "audit-chain-and-export.md",
        "security-baseline.md",
        "performance-baseline.md",
        "release-and-deployment.md",
    ],
}


def fail(failures: list[str], message: str) -> None:
    failures.append(message)


def main() -> int:
    failures: list[str] = []

    for rel in REQUIRED_DOCS:
        path = ROOT / rel
        if not path.is_file():
            fail(failures, f"missing required document: {rel}")
        elif not path.read_text(encoding="utf-8").strip():
            fail(failures, f"required document is empty: {rel}")

    contract_version = ROOT / "docs/CONTRACT-VERSION.md"
    if contract_version.is_file():
        text = contract_version.read_text(encoding="utf-8")
        checks = [
            (r"\|\s*契约 tag（文档发布）\s*\|\s*`contract-v1\.5\.1`", "tag row contract-v1.5.1"),
            (r"\|\s*wire 契约基线\s*\|\s*`contract-v1\.5\.0`", "wire baseline contract-v1.5.0"),
            (r"\|\s*产品发布基线\s*\|\s*`v1\.0\.0`", "product baseline v1.0.0"),
            (r"\|\s*OpenAPI `info\.version`\s*\|\s*`1\.5\.0`", "OpenAPI info.version 1.5.0"),
            (r"docs-only", "docs-only marker"),
            (r"### v1\.5\.1（docs-only）", "v1.5.1 change summary"),
            (r"v1\.1.*产品.*里程碑|产品 v1\.1 里程碑", "v1.1 product milestone clarification"),
        ]
        for pattern, label in checks:
            if not re.search(pattern, text, re.DOTALL):
                fail(failures, f"docs/CONTRACT-VERSION.md: missing {label}")
        if "S12 可作为 v1.1" in text and "废弃" not in text:
            fail(failures, "docs/CONTRACT-VERSION.md: stale S12/v1.1 ambiguity without deprecation note")

    for rel, tokens in CONTENT_CHECKS.items():
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                fail(failures, f"{rel}: missing required normative content {token!r}")

    for rel, targets in INDEX_LINKS.items():
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for target in targets:
            if target not in text:
                fail(failures, f"{rel}: missing index link to {target}")

    # Wire version remains frozen at 1.5.0 (docs-only release).
    openapi = ROOT / "api/openapi.yaml"
    if not openapi.is_file():
        fail(failures, "missing api/openapi.yaml")
    else:
        header = "\n".join(openapi.read_text(encoding="utf-8").splitlines()[:10])
        if not re.search(r"^\s*version:\s*1\.5\.0\s*$", header, re.MULTILINE):
            fail(failures, "api/openapi.yaml: info.version must remain 1.5.0 for docs-only contract-v1.5.1")

    # Version/tag wording must stay consistent across docs that mention v1.1.
    for rel in [
        "docs/architecture.md",
        "docs/data-dictionary.md",
        "TODO.md",
    ]:
        path = ROOT / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if "Emergency CA" in text and "v1.1" in text and "非契约版本号" not in text:
            fail(failures, f"{rel}: Emergency CA v1.1 wording must state it is not a contract version")

    if failures:
        print("FAILED", file=sys.stderr)
        for message in failures:
            print(f"  {message}", file=sys.stderr)
        return 1
    print("PASS  docs-only contract-v1.5.1 baseline and normative docs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
