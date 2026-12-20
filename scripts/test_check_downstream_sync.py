#!/usr/bin/env python3
"""Regression tests for scripts/check_downstream_sync.py version-table parsing."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_downstream_sync as sync

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_TAG_RE = re.compile(r"^contract-v[0-9]+\.[0-9]+\.[0-9]+$")
DOCS_ONLY_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9-])docs-only(?![A-Za-z0-9-])")


def write_version_table(repo: Path, rows: str) -> None:
    (repo / "docs/CONTRACT-VERSION.md").write_text(
        "# 契约版本\n\n## 1. 当前冻结版本\n\n"
        "| 项目 | 值 |\n|---|---|\n" + rows,
        encoding="utf-8",
    )


class ParseContractVersionTableTest(unittest.TestCase):
    def test_current_docs_only_table(self) -> None:
        text = (ROOT / "docs/CONTRACT-VERSION.md").read_text(encoding="utf-8")
        parsed = sync.parse_contract_version_table(text)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        tag, docs_only, wire_baseline = parsed
        self.assertRegex(tag, CONTRACT_TAG_RE)
        tag_rows = [
            line
            for line in text.splitlines()
            if "|" in line and re.search(r"契约\s*tag", line.split("|")[1])
        ]
        self.assertTrue(tag_rows)
        row_says_docs_only = any(
            "文档发布" in line or DOCS_ONLY_TOKEN_RE.search(line) for line in tag_rows
        )
        self.assertEqual(docs_only, row_says_docs_only)
        if wire_baseline is not None:
            self.assertRegex(wire_baseline, CONTRACT_TAG_RE)
        if docs_only:
            self.assertIsNotNone(wire_baseline)
            assert wire_baseline is not None
            self.assertNotEqual(wire_baseline, tag)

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
| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |
| wire 契约基线 | `contract-v1.5.0`（OpenAPI/Schema/Go 模型无变化） |
| 产品发布基线 | `v1.0.0`（wire `contract-v1.5.0`，含 S12 BreakGlass） |
"""
        self.assertEqual(
            sync.parse_contract_version_table(text),
            ("contract-v1.5.3", True, "contract-v1.5.0"),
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
| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |
| wire 契约基线 | `contract-v1.5.0` |
"""
        self.assertIsNone(sync.parse_contract_version_table(text))

    def test_contradictory_extra_tag_in_tag_cell_fails(self) -> None:
        text = """| 项目 | 值 |
|---|---|
| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only，替代 `contract-v1.5.4`） |
| wire 契约基线 | `contract-v1.5.0` |
"""
        self.assertIsNone(sync.parse_contract_version_table(text))

    def test_contradictory_extra_tag_in_wire_baseline_cell_fails(self) -> None:
        text = """| 项目 | 值 |
|---|---|
| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |
| wire 契约基线 | `contract-v1.5.0`（非 `contract-v1.4.0`） |
"""
        self.assertIsNone(sync.parse_contract_version_table(text))

    def test_repeated_identical_tag_in_same_cell_parses(self) -> None:
        text = """| 项目 | 值 |
|---|---|
| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only，wire 仍为 `contract-v1.5.3`） |
| wire 契约基线 | `contract-v1.5.3` |
"""
        self.assertEqual(
            sync.parse_contract_version_table(text),
            ("contract-v1.5.3", True, "contract-v1.5.3"),
        )


class MainFailClosedTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        scripts = self.repo / "scripts"
        scripts.mkdir(parents=True)
        shutil.copy2(
            ROOT / "scripts/check_downstream_sync.py",
            scripts / "check_downstream_sync.py",
        )
        (self.repo / "docs").mkdir()
        (self.repo / "schemas").symlink_to(ROOT / "schemas")
        self.repos_root = Path(self.tmp.name) / "repos"
        self.repos_root.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_checker(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(self.repo / "scripts/check_downstream_sync.py"),
                "--repos-root",
                str(self.repos_root),
            ],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_docs_only_without_wire_baseline_fails(self) -> None:
        write_version_table(
            self.repo,
            "| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |\n",
        )
        result = self.run_checker()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires wire 契约基线 row", result.stderr)

    def test_docs_only_equal_to_wire_baseline_fails(self) -> None:
        write_version_table(
            self.repo,
            "| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |\n"
            "| wire 契约基线 | `contract-v1.5.3` |\n",
        )
        result = self.run_checker()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must not equal wire 契约基线", result.stderr)


if __name__ == "__main__":
    unittest.main()
