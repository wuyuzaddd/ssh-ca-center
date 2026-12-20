#!/usr/bin/env python3
"""Regression tests for scripts/check_docs_baseline.py.

They prove the docs-only gate fails on any wire file change/addition/removal
and still passes for a pure documentation edit.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class CheckDocsBaselineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        shutil.copytree(
            ROOT,
            self.repo,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_gate(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.repo / "scripts/check_docs_baseline.py")],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_failure_mentions(self, result: subprocess.CompletedProcess[str], *needles: str) -> None:
        self.assertNotEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        combined = result.stdout + result.stderr
        for needle in needles:
            self.assertIn(needle, combined)
        self.assertIn("FAILED", combined)

    def test_baseline_passes(self) -> None:
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)

    def test_docs_only_change_passes(self) -> None:
        readme = self.repo / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8") + "\ndocs-only note\n", encoding="utf-8")
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_openapi_change_fails(self) -> None:
        path = self.repo / "api/openapi.yaml"
        path.write_text(path.read_text(encoding="utf-8") + "\n# wire change\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "api/openapi.yaml", "docs-only")

    def test_schema_change_fails(self) -> None:
        path = self.repo / "schemas/device-status.schema.json"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "schemas/device-status.schema.json")

    def test_example_change_fails(self) -> None:
        path = self.repo / "schemas/examples/device-status.json"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "schemas/examples/device-status.json")

    def test_go_model_change_fails(self) -> None:
        path = self.repo / "models/go/contracts.go"
        path.write_text(path.read_text(encoding="utf-8") + "\n// wire change\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "models/go/contracts.go")

    def test_added_schema_file_fails(self) -> None:
        (self.repo / "schemas/extra.schema.json").write_text("{}\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "unexpected extra file", "schemas/extra.schema.json")

    def test_removed_schema_file_fails(self) -> None:
        (self.repo / "schemas/local-grant.schema.json").unlink()
        self.assert_failure_mentions(self.run_gate(), "missing file", "schemas/local-grant.schema.json")

    def test_missing_zero_to_deploy_guide_fails(self) -> None:
        (self.repo / "docs/zero-to-deploy.md").unlink()
        self.assert_failure_mentions(self.run_gate(), "docs/zero-to-deploy.md")

    def test_zero_to_deploy_guide_requires_component_links_and_honesty(self) -> None:
        guide = self.repo / "docs/zero-to-deploy.md"
        guide.write_text("# zero\n\ncontract-v1.5.3\n", encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "docs/zero-to-deploy.md",
            "zero-to-deploy",
        )

    def test_deployable_code_in_contract_repo_fails(self) -> None:
        for rel in ("compose.yaml", "Dockerfile", "systemd/ssh-ca.service", "cmd/ca/main.go", "installer/app.iss"):
            path = self.repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("not allowed\n", encoding="utf-8")
            result = self.run_gate()
            self.assert_failure_mentions(result, "contract repository", rel)
            path.unlink()

    def test_committed_secret_material_in_contract_repo_fails(self) -> None:
        secret = self.repo / "certs/server.key"
        secret.parent.mkdir(parents=True, exist_ok=True)
        secret.write_text("-----BEGIN PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "contract repository", "certs/server.key")

    def test_private_key_material_in_text_file_fails(self) -> None:
        secret = self.repo / "docs/leaked-key-note.txt"
        secret.write_text("-----BEGIN PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "contract repository", "docs/leaked-key-note.txt")

    def test_generated_pycache_and_binary_artifacts_do_not_trip_scope_scan(self) -> None:
        pyc = self.repo / "scripts/__pycache__/test_fixture.cpython-313.pyc"
        pyc.parent.mkdir(parents=True, exist_ok=True)
        pyc.write_bytes(
            b"\x00\x00fixture\x00-----BEGIN PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n"
        )
        blob = self.repo / "docs/_build/sample.bin"
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_bytes(
            b"\x00binary\x00-----BEGIN PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n"
        )
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        # Real key material in tracked text still fails after skipping binaries.
        secret = self.repo / "docs/leaked-key-note.txt"
        secret.write_text("-----BEGIN PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n", encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "contract repository", "docs/leaked-key-note.txt")

    def test_zero_to_deploy_guide_rejects_placeholder_commands(self) -> None:
        guide = self.repo / "docs/zero-to-deploy.md"
        guide.write_text(
            guide.read_text(encoding="utf-8") + "\ndocker compose -p <project> up\n",
            encoding="utf-8",
        )
        self.assert_failure_mentions(self.run_gate(), "placeholder")

    def test_zero_to_deploy_guide_requires_concrete_commands(self) -> None:
        guide = self.repo / "docs/zero-to-deploy.md"
        text = guide.read_text(encoding="utf-8").replace("ca-admin key deprecate", "ca-admin")
        guide.write_text(text, encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "ca-admin key deprecate")

    def test_zero_to_deploy_guide_requires_grace_and_package_account_steps(self) -> None:
        guide = self.repo / "docs/zero-to-deploy.md"
        base = guide.read_text(encoding="utf-8")
        cases = [
            ("UPDATE ca_keys SET grace_period_ends_at", "missing deterministic grace fixture"),
            ("ErrCAKeyGraceActive", "missing grace gate explanation"),
            ("/usr/lib/sysusers.d/ssh-ca.conf", "missing sysusers account creation"),
            ("sudo id ssh-ca", "missing package account assertion"),
        ]
        for needle, label in cases:
            with self.subTest(needle=needle):
                self.assertIn(needle, base, msg=label)
                guide.write_text(base.replace(needle, "removed-wording"), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), "docs/zero-to-deploy.md", needle)
        guide.write_text(base, encoding="utf-8")

    def test_zero_to_deploy_guide_makes_rotation_contraction_paths_exclusive(self) -> None:
        guide = self.repo / "docs/zero-to-deploy.md"
        base = guide.read_text(encoding="utf-8")
        self.assertIn("ca-admin key revoke --key-id compose-dev-ca", base)
        cases = [
            ("4a 执行完即完成收缩，不要再执行 4b/4c", "after 4a do not run 4b/4c"),
            ("4b -> 4c 替代", "4b->4c replaces 4a"),
            ("仅在 4b fixture 后执行", "4c only after 4b fixture"),
        ]
        for needle, label in cases:
            with self.subTest(needle=needle):
                self.assertIn(needle, base)
                guide.write_text(base.replace(needle, "removed-wording", 1), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), "docs/zero-to-deploy.md", label)
        guide.write_text(base, encoding="utf-8")

    def test_old_contract_tag_in_version_table_fails(self) -> None:
        contract = self.repo / "docs/CONTRACT-VERSION.md"
        text = contract.read_text(encoding="utf-8")
        old_row = "| 契约 tag（文档发布） | `contract-v1.5.3`（docs-only） |"
        self.assertIn(old_row, text)
        contract.write_text(
            text.replace(old_row, "| 契约 tag（文档发布） | `contract-v1.5.2`（docs-only） |", 1),
            encoding="utf-8",
        )
        self.assert_failure_mentions(
            self.run_gate(),
            "canonical version table row for contract-v1.5.3 has unexpected value",
        )

    def test_stale_contract_v152_reference_in_active_doc_fails(self) -> None:
        readme = self.repo / "README.md"
        text = readme.read_text(encoding="utf-8")
        self.assertIn("contract-v1.5.3", text)
        readme.write_text(text.replace("contract-v1.5.3", "contract-v1.5.2", 1), encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "stale baseline reference contract-v1.5.2",
            "current docs-only tag is contract-v1.5.3",
        )

    def test_stale_contract_v151_reference_in_active_doc_fails(self) -> None:
        readme = self.repo / "README.md"
        text = readme.read_text(encoding="utf-8")
        self.assertIn("contract-v1.5.3", text)
        readme.write_text(text.replace("contract-v1.5.3", "contract-v1.5.1", 1), encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "stale baseline reference contract-v1.5.1",
            "current docs-only tag is contract-v1.5.3",
        )

    def test_missing_stage_row_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        lines = perf.read_text(encoding="utf-8").splitlines(keepends=True)
        self.assertTrue(any(line.startswith("| S1 |") for line in lines))
        perf.write_text("".join(line for line in lines if not line.startswith("| S1 |")), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "stage ladder missing row S1")

    def test_wrong_stage_threshold_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        lines = perf.read_text(encoding="utf-8").splitlines(keepends=True)
        mutated = False
        for i, line in enumerate(lines):
            if line.startswith("| S2 |"):
                self.assertIn("| 1,000 | 5,000 | 500 | 10 | 990 |", line)
                lines[i] = line.replace(
                    "| 1,000 | 5,000 | 500 | 10 | 990 |",
                    "| 900 | 5,000 | 500 | 10 | 990 |",
                    1,
                )
                mutated = True
                break
        self.assertTrue(mutated)
        perf.write_text("".join(lines), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "stage S2 ladder http mismatch")

    def test_wrong_derived_endpoint_rate_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        old = "| S0 | 2.5 | 247.5 | 75 | 75 | 37.5 | 25 | 25 | 10 |"
        self.assertIn(old, text)
        perf.write_text(
            text.replace(old, "| S0 | 2.5 | 247.5 | 75 | 75 | 30 | 25 | 25 | 10 |", 1),
            encoding="utf-8",
        )
        self.assert_failure_mentions(self.run_gate(), "derived endpoint row")

    def test_missing_mixed_load_arithmetic_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        self.assertIn("30:30:15:10:10:4", text)
        perf.write_text(text.replace("30:30:15:10:10:4", "40:40:10:5:4:1"), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "relative endpoint weight split")

    def test_missing_stage_report_section_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        start = text.index("## 5. 阶段报告")
        end = text.index("## 6. 复跑触发条件")
        perf.write_text(text[:start] + text[end:], encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "missing section heading: stage report/escalation rules section",
        )

    def test_missing_stage_report_required_field_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        self.assertIn("根因归因", text)
        perf.write_text(text.replace("根因归因", "原因说明"), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "report field: root cause attribution")

    def test_old_200k_blocking_stage_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        lines = base.splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.startswith("| S2 |"):
                self.assertIn("| 50,000 |", line)
                lines[i] = line.replace("| 50,000 |", "| 200,000 |", 1)
                break
        perf.write_text("".join(lines), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "stage S2 ladder devices mismatch")

        lines = base.splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.startswith("| S4 |"):
                self.assertIn("非阻断 stretch", line)
                lines[i] = line.replace("非阻断 stretch", "必须通过阻断", 1)
                break
        perf.write_text("".join(lines), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "stage S4 ladder role mismatch")

    def test_stale_mandatory_full_profile_wording_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        perf.write_text(
            perf.read_text(encoding="utf-8") + "\n发布前必须跑全量 profile。\n",
            encoding="utf-8",
        )
        self.assert_failure_mentions(self.run_gate(), "forbidden stale wording")

    def test_mandatory_nas_requirement_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        self.assertIn("不使用 NAS", text)
        perf.write_text(text.replace("不使用 NAS", "必须使用 NAS"), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "mandatory NAS requirement")

    def test_zfs_threshold_relaxation_is_rejected(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        self.assertIn("不得因此放宽", text)
        text = text.replace("不得因虚拟化、存储类型（包括 legacy ZFS）或其他环境偏差放宽", "虚拟化与 ZFS 可放宽")
        text = text.replace("不得因此放宽", "可放宽")
        text = text.replace("不因 ZFS 放宽", "可因 ZFS 放宽")
        perf.write_text(text, encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "ZFS")


    def test_wrong_ci_derived_endpoint_rates_fail(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        old = "75 / 75 / 37.5 / 25 / 25 / 10 req/s"
        self.assertIn(old, text)
        perf.write_text(
            text.replace(old, "74.25 / 74.25 / 37.125 / 24.75 / 24.75 / 9.9 req/s", 1),
            encoding="utf-8",
        )
        self.assert_failure_mentions(self.run_gate(), "CI derived endpoint rates")

    def test_negated_nas_statement_passes(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        perf.write_text(
            perf.read_text(encoding="utf-8") + "\n不需要使用 NAS；不得要求使用 NAS。\n",
            encoding="utf-8",
        )
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_old_200k_blocking_prose_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        perf.write_text(
            perf.read_text(encoding="utf-8") + "\n200,000 设备是发布阻断门槛。\n",
            encoding="utf-8",
        )
        self.assert_failure_mentions(self.run_gate(), "stale 200k blocking prose")

    def test_negated_200k_prose_passes(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        perf.write_text(
            perf.read_text(encoding="utf-8")
            + "\n不得要求 200,000 设备必须通过；200,000 设备不是阻断门槛。\n",
            encoding="utf-8",
        )
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_old_ci_200k_profile_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        text = perf.read_text(encoding="utf-8")
        self.assertIn("**50,000 设备**数据规模", text)
        perf.write_text(
            text.replace("**50,000 设备**数据规模", "**200,000 设备**数据规模", 1),
            encoding="utf-8",
        )
        self.assert_failure_mentions(
            self.run_gate(),
            "CI scale profile must not use stale 200,000-device scale",
        )


    def test_v153_vm_reference_environment_and_exact_budgets_present(self) -> None:
        perf = (self.repo / "docs/performance-baseline.md").read_text(encoding="utf-8")
        for needle in (
            "contract-v1.5.3",
            "VMware Workstation",
            "testVM",
            "VMware 25",
            "16 个逻辑 x86_64 vCPU",
            "16 GiB RAM",
            "无 swap",
            "ext4 单文件 VMware VMDK",
            "≥ 20 GiB",
            "i9-13900HX",
            "15,961 MiB",
            "94.9 GiB",
            "0.627 ms",
            "703.7 MiB/s",
            "3.5 GiB RSS",
            "3,758,096,384",
            "5 CPU / 9.0 GiB",
            "6 GiB（6,442,450,944 B）",
            "7 GiB（7,516,192,768 B）",
            "2.5 GiB",
            "PR CI 轻量 smoke | 本地峰值 **≤ 0.5 GiB**",
            "legacy `/data` 本地 ZFS",
        ):
            self.assertIn(needle, perf)
        contract = (self.repo / "docs/CONTRACT-VERSION.md").read_text(encoding="utf-8")
        for needle in (
            "`contract-v1.5.3`（docs-only）",
            "testVM",
            "VMware 25",
            "wire 契约基线 | `contract-v1.5.0`",
            "2026-12-20",
            "wuyuzaddd/ssh-ca-center#187",
            "3,758,096,384",
            "6,442,450,944",
            "7,516,192,768",
        ):
            self.assertIn(needle, contract)
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_v153_summary_requires_approved_vm_identity_and_version(self) -> None:
        contract = self.repo / "docs/CONTRACT-VERSION.md"
        base = contract.read_text(encoding="utf-8")
        cases = [
            ("testVM", "otherVM", "v1.5.3 approved test VM identity testVM"),
            ("VMware 25", "VMware 24", "v1.5.3 VMware version 25"),
        ]
        for old, new, expected in cases:
            with self.subTest(old=old):
                self.assertIn(old, base)
                contract.write_text(base.replace(old, new), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), expected)
        contract.write_text(base, encoding="utf-8")

    def test_table_column_count_and_delimiter_validation_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        header = "| 阶段 | 定位/门禁 | 已注册设备 | 至少 Subject | 至少 Target | 总 HTTP req/s | 审计 events/s | 批次大小 | 审计 POST req/s | 交互总 req/s | 交互端点速率（30:30:15:10:10:4） | Warmup | 测量 | 轮次 |"
        delimiter = "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|"
        self.assertIn(header, base)
        self.assertIn(delimiter, base)
        cases = [
            (
                delimiter,
                delimiter.replace("|---:|---:|", "|---:|", 1),
                "table delimiter has 13 columns, expected 14",
            ),
            (
                delimiter,
                delimiter.replace("|---|", "|--x|", 1),
                "malformed or missing table delimiter row",
            ),
            (
                "| 30 s | 120 s | 1 |",
                "| 30 s | 120 s |",
                "table row has 13 columns, expected 14",
            ),
            (
                " | 测量 | 轮次 |",
                " | 轮次 |",
                "table delimiter has 14 columns, expected 13",
            ),
        ]
        for old, new, expected in cases:
            with self.subTest(expected=expected):
                self.assertIn(old, base)
                perf.write_text(base.replace(old, new, 1), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), expected)
        perf.write_text(base, encoding="utf-8")

    def test_legacy_data_zfs_compatibility_accepted(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        perf.write_text(
            perf.read_text(encoding="utf-8")
            + "\n兼容说明：legacy `/data` 本地 ZFS 卷继续作为兼容环境被接受，不因 ZFS 放宽阈值。\n",
            encoding="utf-8",
        )
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_historical_v151_v152_changelog_refs_allowed(self) -> None:
        contract = (self.repo / "docs/CONTRACT-VERSION.md").read_text(encoding="utf-8")
        self.assertIn("### v1.5.2（docs-only）", contract)
        self.assertIn("### v1.5.1（docs-only）", contract)
        self.assertIn("contract-v1.5.2", contract)
        self.assertIn("contract-v1.5.1", contract)
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_missing_or_wrong_vm_environment_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        cases = [
            ("VMware Workstation", "KVM", "VMware Workstation reference VM"),
            ("testVM", "otherVM", "approved test VM identity testVM"),
            ("VMware 25", "VMware 24", "VMware version 25"),
            ("16 GiB RAM", "32 GiB RAM", "16 GiB RAM"),
            ("无 swap", "启用 swap", "no swap"),
            ("0.627 ms", "9.999 ms", "IO probe 4 KiB fsync p50"),
            ("15,961 MiB", "32 GiB", "actual VM RAM fact"),
        ]
        for old, new, expected in cases:
            with self.subTest(old=old):
                self.assertIn(old, base)
                perf.write_text(base.replace(old, new), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), expected)
        # Removing all ext4 wording must fail.
        perf.write_text(base.replace("ext4", "xfs"), encoding="utf-8")
        self.assert_failure_mentions(self.run_gate(), "ext4")

    def test_wrong_or_missing_exact_budget_values_fail(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        cases = [
            ("3,758,096,384", "3,221,225,472", "3,758,096,384"),
            ("6,442,450,944", "4,294,967,296", "6,442,450,944"),
            ("7,516,192,768", "5,368,709,120", "7,516,192,768"),
            ("3.5 GiB RSS", "3.0 GiB RSS", "forbidden stale old-environment/budget mandate"),
            ("6 GiB（6,442,450,944 B）", "4 GiB（6,442,450,944 B）", "reference Postgres data+WAL <= 6 GiB"),
            ("7 GiB（7,516,192,768 B）", "5 GiB（7,516,192,768 B）", "reference local total peak <= 7 GiB"),
            ("PR CI 轻量 smoke | 本地峰值 **≤ 0.5 GiB**", "PR CI 轻量 smoke | 本地峰值 **≤ 1.0 GiB**", "PR smoke row missing"),
            ("2.5 GiB", "3.0 GiB", "CI derived total <= 2.5 GiB"),
        ]
        for old, new, expected in cases:
            with self.subTest(old=old):
                self.assertIn(old, base)
                perf.write_text(base.replace(old, new), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), expected)

    def test_ci_and_smoke_storage_budget_mutations_fail(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        ci_row = "| CI 规模 profile（50,000 设备中等负载） | Postgres 数据+WAL **≤ 2 GiB**；临时文件 **≤ 0.5 GiB**；派生合计峰值 **≤ 2.5 GiB** |"
        self.assertIn(ci_row, base)
        cases = [
            (ci_row.replace("≤ 2 GiB", "≤ 4 GiB"), "CI Postgres <= 2 GiB"),
            (ci_row.replace("≤ 0.5 GiB", "≤ 1.5 GiB"), "CI temp <= 0.5 GiB"),
            (ci_row.replace("≤ 2.5 GiB", "≤ 3.0 GiB"), "CI derived total <= 2.5 GiB"),
        ]
        for mutated, expected in cases:
            with self.subTest(expected=expected):
                perf.write_text(base.replace(ci_row, mutated), encoding="utf-8")
                self.assert_failure_mentions(self.run_gate(), expected)
        smoke_row = "| PR CI 轻量 smoke | 本地峰值 **≤ 0.5 GiB** | 结束后清理临时 DB/密钥/日志 |"
        self.assertIn(smoke_row, base)
        perf.write_text(
            base.replace(smoke_row, smoke_row.replace("≤ 0.5 GiB", "≤ 1.5 GiB")),
            encoding="utf-8",
        )
        self.assert_failure_mentions(self.run_gate(), "PR smoke row missing")

    def test_active_old_environment_and_budget_mandates_fail(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        cases = [
            ("\n当前本地验收环境为 12 vCPU / 8 GiB RAM / 无 swap。\n", "old 12 vCPU"),
            ("\nPostgres RSS 预算为 3 GiB RSS。\n", "old 3 GiB Postgres RSS budget"),
            ("\nPostgres 数据+WAL ≤ 4 GiB。\n", "old 4 GiB storage budget"),
            ("\n本地总峰值 ≤ 5 GiB。\n", "old 5 GiB local peak budget"),
            ("\n总内存预算 = 8.0 GiB。\n", "old 8 GiB total memory budget"),
        ]
        for added, expected in cases:
            with self.subTest(expected=expected):
                perf.write_text(base + added, encoding="utf-8")
                self.assert_failure_mentions(
                    self.run_gate(),
                    "forbidden stale old-environment/budget mandate",
                    expected,
                )

    def test_legacy_zfs_compatibility_rejection_fails(self) -> None:
        perf = self.repo / "docs/performance-baseline.md"
        base = perf.read_text(encoding="utf-8")
        self.assertIn("兼容接受", base)
        perf.write_text(base.replace("兼容接受", "拒绝兼容", 1), encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "legacy /data ZFS row must remain accepted compatibility",
        )

    def test_wire_byte_mismatch_reports_sha256_baseline_failure(self) -> None:
        path = self.repo / "api/openapi.yaml"
        path.write_text(path.read_text(encoding="utf-8") + "\n# changed wire bytes\n", encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "wire baseline contract-v1.5.0",
            "api/openapi.yaml changed",
            "sha256",
            "docs-only releases must not alter wire files",
        )

    def test_zero_to_deploy_guide_links_must_resolve(self) -> None:
        guide = self.repo / "docs/zero-to-deploy.md"
        guide.write_text(
            guide.read_text(encoding="utf-8") + "\n[broken](missing-release-doc.md)\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            [sys.executable, str(self.repo / "scripts/check_links.py")],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("missing-release-doc.md", result.stderr)


if __name__ == "__main__":
    unittest.main()
