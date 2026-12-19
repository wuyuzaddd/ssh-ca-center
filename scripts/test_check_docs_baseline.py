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
        guide.write_text("# zero\n\ncontract-v1.5.2\n", encoding="utf-8")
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
        old_row = "| 契约 tag（文档发布） | `contract-v1.5.2`（docs-only） |"
        self.assertIn(old_row, text)
        contract.write_text(
            text.replace(old_row, "| 契约 tag（文档发布） | `contract-v1.5.1`（docs-only） |", 1),
            encoding="utf-8",
        )
        self.assert_failure_mentions(
            self.run_gate(),
            "canonical version table row for contract-v1.5.2 has unexpected value",
        )

    def test_stale_contract_v151_reference_in_active_doc_fails(self) -> None:
        readme = self.repo / "README.md"
        text = readme.read_text(encoding="utf-8")
        self.assertIn("contract-v1.5.2", text)
        readme.write_text(text.replace("contract-v1.5.2", "contract-v1.5.1", 1), encoding="utf-8")
        self.assert_failure_mentions(
            self.run_gate(),
            "stale baseline reference contract-v1.5.1",
            "current docs-only tag is contract-v1.5.2",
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
        self.assertIn("不得因 ZFS 放宽", text)
        text = text.replace("不得因 ZFS 放宽", "ZFS 可放宽")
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
