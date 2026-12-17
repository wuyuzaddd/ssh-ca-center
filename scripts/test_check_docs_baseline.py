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
        guide.write_text("# zero\n\ncontract-v1.5.1\n", encoding="utf-8")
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
