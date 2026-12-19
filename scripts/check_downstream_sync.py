#!/usr/bin/env python3
"""Check downstream contract copies, CI pins and shared golden fixtures.

Intended for local cross-repo validation (default repos root is the parent of
this contract repository). Public client CI runs a repo-local copy of the
relevant subset because `ssh-ca-linux` is private.

Checks:
  1. contract version tag from docs/CONTRACT-VERSION.md;
  2. Linux/Bwssh contract schema/example copies are byte-identical;
  3. Linux/Bwssh/CA CI workflows pin contract-vX.Y.Z to the current tag;
  4. Linux/Bwssh shared client-audit-fields.json files are byte-identical
     and every field name exists in schemas/audit-event.schema.json,
     with the expected independent BreakGlass activation golden lists.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_TAG_RE = re.compile(r"`?(contract-v[0-9]+\.[0-9]+\.[0-9]+)`?")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
TABLE_SEPARATOR_CELL_RE = re.compile(r"^:?-{3,}:?$")
REF_RE = re.compile(
    r"repository:\s*wuyuzaddd/ssh-ca-center\b[\s\S]{0,220}?\bref:\s*([A-Za-z0-9._:-]+)"
)
GOLDEN_KEYS = (
    "break_glass_activation_succeeded_fields",
    "break_glass_activation_failed_fields",
)


def plain(cell: str) -> str:
    return re.sub(r"[`*]", "", cell).strip()


def parse_tables(text: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    current: list[list[str]] | None = None
    for line in text.splitlines():
        if not TABLE_ROW_RE.match(line):
            current = None
            continue
        cells = [cell.strip() for cell in line.strip()[1:-1].split("|")]
        normalized = [cell.replace(" ", "") for cell in cells]
        if any(normalized) and all(
            TABLE_SEPARATOR_CELL_RE.match(cell) for cell in normalized if cell
        ):
            continue
        if current is None:
            current = []
            tables.append(current)
        current.append(cells)
    return tables


def single_contract_tag(raw_value: str) -> str | None:
    """Return the sole contract tag in a cell, rejecting contradictory tags."""
    matches = CONTRACT_TAG_RE.findall(raw_value)
    if not matches or len(set(matches)) != 1:
        return None
    return matches[0]


def parse_contract_version_table(
    text: str,
) -> tuple[str, bool, str | None] | None:
    """Read the canonical 项目/值 table from docs/CONTRACT-VERSION.md.

    Returns (contract tag, docs-only marker, wire baseline tag). Both the
    legacy `契约 tag` row and the docs-only `契约 tag（文档发布）` row are
    accepted; unrelated prose/tag mentions are ignored. Rows containing
    contradictory contract tags are rejected.
    """
    table: list[list[str]] | None = None
    for candidate in parse_tables(text):
        if not candidate:
            continue
        header = [plain(cell).lower() for cell in candidate[0]]
        if "项目" in header and "值" in header:
            table = candidate
            break
    if table is None:
        return None

    tag: str | None = None
    docs_only = False
    wire_baseline: str | None = None
    for row in table[1:]:
        if len(row) < 2:
            continue
        key = plain(row[0])
        raw_value = row[1]
        value = plain(raw_value)
        if re.search(r"契约\s*tag", key):
            row_tag = single_contract_tag(raw_value)
            if row_tag is None or (tag is not None and tag != row_tag):
                return None
            tag = row_tag
            if "文档发布" in key or re.search(
                r"(?<![A-Za-z0-9-])docs-only(?![A-Za-z0-9-])", value
            ):
                docs_only = True
        elif re.search(r"wire\s*契约基线", key):
            row_baseline = single_contract_tag(raw_value)
            if row_baseline is None or (
                wire_baseline is not None and wire_baseline != row_baseline
            ):
                return None
            wire_baseline = row_baseline
    if tag is None:
        return None
    return tag, docs_only, wire_baseline


def fail(failures: list[str], message: str) -> None:
    failures.append(message)


def read(path: Path) -> bytes:
    return path.read_bytes()


def compare_tree(
    failures: list[str],
    label: str,
    expected: dict[str, bytes],
    actual_root: Path,
    allow_extra: set[str] | None = None,
    flat: bool = False,
) -> None:
    if not actual_root.is_dir():
        fail(failures, f"{label}: missing directory {actual_root}")
        return
    if flat:
        actual = {
            p.name: read(p)
            for p in sorted(actual_root.iterdir())
            if p.is_file()
        }
    else:
        actual = {
            p.relative_to(actual_root).as_posix(): read(p)
            for p in actual_root.rglob("*")
            if p.is_file()
        }
    for rel, data in sorted(expected.items()):
        if rel not in actual:
            fail(failures, f"{label}: missing {rel}")
        elif actual[rel] != data:
            fail(failures, f"{label}: content differs for {rel}")
    extras = sorted(set(actual) - set(expected) - (allow_extra or set()))
    for rel in extras:
        fail(failures, f"{label}: unexpected extra file {rel}")
    if not any(label in f for f in failures):
        print(f"PASS  {label} ({len(expected)} files)")


def schema_and_examples(contract: Path) -> tuple[dict[str, bytes], dict[str, bytes]]:
    schemas_dir = contract / "schemas"
    examples_dir = schemas_dir / "examples"
    schemas = {
        p.name: read(p)
        for p in sorted(schemas_dir.glob("*.schema.json"))
    }
    examples = {
        p.relative_to(examples_dir).as_posix(): read(p)
        for p in sorted(examples_dir.rglob("*"))
        if p.is_file()
    }
    return schemas, examples


def check_workflow_pin(
    failures: list[str], repo: Path, label: str, tag: str
) -> None:
    workflows = repo / ".github" / "workflows"
    if not workflows.is_dir():
        fail(failures, f"{label}: no .github/workflows")
        return
    found = False
    for path in sorted(workflows.glob("*.yml")) + sorted(workflows.glob("*.yaml")):
        refs = REF_RE.findall(path.read_text(encoding="utf-8"))
        for ref in refs:
            found = True
            if ref != tag:
                fail(failures, f"{label}: {path.name} pins contract ref {ref!r}, want {tag!r}")
    if not found:
        fail(failures, f"{label}: no workflow contract checkout pin found")
    elif not any(label in f for f in failures):
        print(f"PASS  {label} contract pin {tag}")


def check_golden(
    failures: list[str],
    contract: Path,
    linux: Path | None,
    bwssh: Path | None,
) -> None:
    paths = []
    if linux is not None:
        paths.append(("linux", linux / "internal/testcontract/testdata/golden/client-audit-fields.json"))
    if bwssh is not None:
        paths.append(("bwssh", bwssh / "tests/BwSshAgent.Core.Tests/golden/client-audit-fields.json"))
    for label, path in paths:
        if not path.is_file():
            fail(failures, f"golden: {label} missing {path}")
    if len(paths) == 2 and all(path.is_file() for _, path in paths):
        if read(paths[0][1]) != read(paths[1][1]):
            fail(failures, "golden: Linux and bwssh client-audit-fields.json differ")
        else:
            print("PASS  Linux/bwssh golden parity")
    schema = json.loads((contract / "schemas/audit-event.schema.json").read_text(encoding="utf-8"))
    props = set(schema.get("properties", {}))
    for label, path in paths:
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for key in GOLDEN_KEYS:
            values = data.get(key)
            if not isinstance(values, list) or not values:
                fail(failures, f"golden: {label} missing/empty {key}")
                continue
            if values != sorted(values) or len(values) != len(set(values)):
                fail(failures, f"golden: {label} {key} is not strictly sorted/unique")
            unknown = sorted(set(values) - props)
            if unknown:
                fail(failures, f"golden: {label} {key} has fields absent from AuditEvent schema: {unknown}")
        for key, values in data.items():
            if isinstance(values, list):
                unknown = sorted(set(values) - props)
                if unknown:
                    fail(failures, f"golden: {label} {key} has fields absent from AuditEvent schema: {unknown}")
    if not any("golden:" in f for f in failures):
        print("PASS  golden lists validated against AuditEvent schema")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos-root", type=Path, default=ROOT.parent)
    parser.add_argument("--require-all", action="store_true")
    args = parser.parse_args()

    failures: list[str] = []
    version_text = (ROOT / "docs/CONTRACT-VERSION.md").read_text(encoding="utf-8")
    parsed = parse_contract_version_table(version_text)
    if parsed is None:
        print("FAILED: cannot read 契约 tag from docs/CONTRACT-VERSION.md", file=sys.stderr)
        return 1
    tag, docs_only, wire_baseline = parsed
    if docs_only and wire_baseline is None:
        print(
            "FAILED: docs-only 契约 tag row requires wire 契约基线 row in "
            "docs/CONTRACT-VERSION.md",
            file=sys.stderr,
        )
        return 1
    if docs_only and wire_baseline == tag:
        print(
            "FAILED: docs-only 契约 tag must not equal wire 契约基线 in "
            "docs/CONTRACT-VERSION.md",
            file=sys.stderr,
        )
        return 1
    print(f"Contract tag: {tag}{' (docs-only)' if docs_only else ''}")
    if wire_baseline is not None:
        print(f"Wire baseline: {wire_baseline}")

    schemas, examples = schema_and_examples(ROOT)
    repos_root = args.repos_root.resolve()
    linux = repos_root / "ssh-ca-linux"
    bwssh = repos_root / "bwssh"
    ca = repos_root / "ssh-cert-authority"

    if linux.is_dir():
        compare_tree(
            failures,
            "linux schemas copy",
            schemas,
            linux / "internal/testcontract/testdata/schemas",
            flat=True,
        )
        compare_tree(
            failures,
            "linux examples copy",
            examples,
            linux / "internal/testcontract/testdata/examples",
        )
        agents = linux / "AGENTS.md"
        if agents.is_file():
            baseline = re.search(r"Contract baseline:\s*`?(contract-v[0-9.]+)`?", agents.read_text(encoding="utf-8"))
            if not baseline or baseline.group(1) != tag:
                fail(failures, f"linux: AGENTS.md Contract baseline does not match {tag}")
        else:
            fail(failures, "linux: missing AGENTS.md")
        check_workflow_pin(failures, linux, "linux", tag)
    elif args.require_all:
        fail(failures, f"linux repo missing at {linux}")
    else:
        print(f"SKIP  linux repo missing at {linux}")

    if bwssh.is_dir():
        compare_tree(
            failures,
            "bwssh schemas copy",
            schemas,
            bwssh / "tests/BwSshAgent.Core.Tests/contract-schemas",
            allow_extra={"README.md"},
            flat=True,
        )
        compare_tree(
            failures,
            "bwssh examples copy",
            examples,
            bwssh / "tests/BwSshAgent.Core.Tests/contract-schemas/examples",
        )
        readme = bwssh / "tests/BwSshAgent.Core.Tests/contract-schemas/README.md"
        if not readme.is_file() or tag not in readme.read_text(encoding="utf-8"):
            fail(failures, f"bwssh: contract-schemas/README.md does not mention {tag}")
        agents = bwssh / "AGENTS.md"
        if not agents.is_file() or tag not in agents.read_text(encoding="utf-8"):
            fail(failures, f"bwssh: AGENTS.md missing or does not mention {tag}")
        check_workflow_pin(failures, bwssh, "bwssh", tag)
    elif args.require_all:
        fail(failures, f"bwssh repo missing at {bwssh}")
    else:
        print(f"SKIP  bwssh repo missing at {bwssh}")

    if ca.is_dir():
        check_workflow_pin(failures, ca, "ssh-cert-authority", tag)
    elif args.require_all:
        fail(failures, f"CA repo missing at {ca}")
    else:
        print(f"SKIP  CA repo missing at {ca}")

    check_golden(
        failures,
        ROOT,
        linux if linux.is_dir() else None,
        bwssh if bwssh.is_dir() else None,
    )

    if failures:
        print("\nFAILED", file=sys.stderr)
        for message in failures:
            print(f"  {message}", file=sys.stderr)
        return 1
    print("\nDownstream contract sync checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
