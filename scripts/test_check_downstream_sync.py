#!/usr/bin/env python3
"""Regression tests for scripts/check_downstream_sync.py version-table parsing."""

from __future__ import annotations

import unittest
from pathlib import Path

import check_downstream_sync as sync

ROOT = Path(__file__).resolve().parent.parent


class ParseContractVersionTableTest(unittest.TestCase):
    def test_current_docs_only_table(self) -> None:
        text = (ROOT / "docs/CONTRACT-VERSION.md").read_text(encoding="utf-8")
        self.assertEqual(
            sync.parse_contract_version_table(text),
            ("contract-v1.5.1", True, "contract-v1.5.0"),
        )

    def test_legacy_tag_row_still_parses(self) -> None:
        text = """# 契约版本

## 1. 当前冻结版本

| 项目 | 值 |
|---|---|
| 契约 tag | `contract-v1.5.0` |
| OpenAPI `info.version` | `1.5.0` |
"""
        self.assertEqual(
            sync.parse_contract_version_table(text),
            ("contract-v1.5.0", False, None),
        )

    def test_ignores_unrelated_prose_and_tables(self) -> None:
        text = """Earlier prose mentions `contract-v1.0.0`.

| 名称 | 说明 |
|---|---|
| 契约 tag | `contract-v1.0.0` |

## 1. 当前冻结版本

| 项目 | 值 |
|---|---|
| 契约 tag（文档发布） | `contract-v1.5.1`（docs-only） |
| wire 契约基线 | `contract-v1.5.0`（OpenAPI/Schema/Go 模型无变化） |
| 产品发布基线 | `v1.0.0`（wire `contract-v1.5.0`，含 S12 BreakGlass） |
"""
        self.assertEqual(
            sync.parse_contract_version_table(text),
            ("contract-v1.5.1", True, "contract-v1.5.0"),
        )

    def test_missing_or_malformed_tag_fails(self) -> None:
        self.assertIsNone(sync.parse_contract_version_table("# no table\n"))
        malformed = """| 项目 | 值 |
|---|---|
| 契约 tag（文档发布） | `not-a-tag` |
| wire 契约基线 | `contract-v1.5.0` |
"""
        self.assertIsNone(sync.parse_contract_version_table(malformed))

    def test_conflicting_duplicate_tag_rows_fail(self) -> None:
        text = """| 项目 | 值 |
|---|---|
| 契约 tag | `contract-v1.5.0` |
| 契约 tag（文档发布） | `contract-v1.5.1`（docs-only） |
| wire 契约基线 | `contract-v1.5.0` |
"""
        self.assertIsNone(sync.parse_contract_version_table(text))


if __name__ == "__main__":
    unittest.main()
