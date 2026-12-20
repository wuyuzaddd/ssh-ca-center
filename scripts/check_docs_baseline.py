#!/usr/bin/env python3
"""Validate the docs-only contract-v1.5.3 release baseline and normative docs.

This gate complements validate_contract.py / check_links.py. It checks:
  1. docs/CONTRACT-VERSION.md §1 declares the canonical version table
     (docs-only tag contract-v1.5.3, wire baseline contract-v1.5.0, product
     baseline v1.0.0, OpenAPI 1.5.0) and indexes point to that canonical table;
  2. wire files (api/openapi.yaml, every file under schemas/ including
     examples/, and models/go/contracts.go) are byte-identical to the
     contract-v1.5.0 baseline via an embedded SHA-256 manifest (no git tags or
     history needed, so it is robust in shallow CI checkouts);
  3. the cross-component normative docs contain the required structured
     sections, tables and identifiers for audit chain/export, security,
     performance (S0–S4 staged ladder, current S2 target, explicit mixed-load
     arithmetic, VMware Linux VM reference environment with exact byte
     budgets and legacy /data ZFS compatibility, no-NAS/path rules, normative
     stage report / escalation rules) and release/deployment;
  4. the deprecated "S12 as v1.1" ambiguity is not reintroduced, v1.1 is
     explicitly a product milestone rather than a contract version, active
     docs do not point at stale docs-only contract-v1.5.1/contract-v1.5.2
     baselines, and active performance docs do not mandate the old
     12 vCPU / 8 GiB / 3 GiB RSS / 4 GiB / 5 GiB budgets.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WIRE_BASELINE_TAG = "contract-v1.5.0"
CURRENT_DOCS_TAG = "contract-v1.5.3"
STALE_DOCS_TAGS = ("contract-v1.5.1", "contract-v1.5.2")

# Current-facing docs that must not keep referencing the stale docs-only tag.
# CONTRACT-VERSION.md §6, AGENTS.md and TODO.md retain historical entries that
# mention earlier tags, so they are intentionally excluded from this scan.
ACTIVE_VERSION_DOCS = [
    "README.md",
    "docs/README.md",
    "docs/performance-baseline.md",
    "docs/release-and-deployment.md",
    "docs/zero-to-deploy.md",
    "docs/security-baseline.md",
    "docs/security-checklist-evidence.md",
    "docs/audit-chain-and-export.md",
    "docs/architecture.md",
    "specs/000-project-overall.md",
]

# SHA-256 of every wire file at contract-v1.5.0. Generated from
# `git ls-tree -r --name-only contract-v1.5.0` for api/openapi.yaml,
# models/go/contracts.go and all files under schemas/.
WIRE_BASELINE_SHA256 = {
    "api/openapi.yaml": "efc5ce6853390560cf72c0d6c5603f864475c1906a76491d2693036bd85c00e3",
    "models/go/contracts.go": "26f6bd31ef102ff784d3d68d41423ddfacda346ba53ad30936d718f94bf71600",
    "schemas/approval-decision.schema.json": "853f830b31ea6c146b01d2cd4cf5e5d46b3feefdbdc4e6da058bd99b027c4a01",
    "schemas/audit-batch.schema.json": "06c16c4a15a2aa2c23d481e63130bf1d1d74e1f87d8e8fb93c3a476e2f9bfa38",
    "schemas/audit-context.schema.json": "bc5b182ce2f4180ed22af9de0e6c5652ad2be2deae047f65e83157481dd5a615",
    "schemas/audit-event.schema.json": "e0ee00d96fc1cc8eff1eb345aa2fd04157e52e634cd77f4a24c840ffaba46eef",
    "schemas/break-glass-entitlement.schema.json": "248f33f8edfa03da073820b027b35075068f3995749e3c06b4fac10af14a8429",
    "schemas/ca-public-key.schema.json": "d15cd4fb952ed700e7c146f3f719cb8bd291bbfa3a29c9c3ef7a930633711181",
    "schemas/certificate-request.schema.json": "40814f5fc463029edd0dd40bc52706389f019e9d379d69998445478b3296cbc2",
    "schemas/certificate-status.schema.json": "a59887dd948ccb6838029f8ed34adade13ab5bdcc9666a85791ca30daaea46d3",
    "schemas/common.schema.json": "0555e7e33cd6d817af581f5d74f32d02985ad8796b0562abde14089a5d0fe917",
    "schemas/device-enrollment.schema.json": "2e149da4e456e3993fa75ca06e6c637a3f7c62a4c93f8fd3bb5667af1e53c6c9",
    "schemas/device-lifecycle-event.schema.json": "862b509fdc5492d6920c5443f44e30f892c8be21ac4575707ffac5b0566045be",
    "schemas/device-status.schema.json": "38480db55b3e10a384aeba4b7424e6a51eab967ce13106bbf97069849364d1a5",
    "schemas/examples/approval-decision.json": "731320268fecaf5664c94c6232fa70f5bcdba243615a14921aef01422952f1b0",
    "schemas/examples/audit-batch.break-glass.json": "0f82c461d1a0cbda0ac05c368d4e9fd3183c04325cd7d4cbf3c371861a6730f9",
    "schemas/examples/audit-batch.json": "7dd877a244581fedb0931389b162249c6df627b388ab0ac26f3130a9201c4a1a",
    "schemas/examples/audit-event.break-glass-activation-failed.json": "c554005e71f82b58179a5c840c93a6ac5430b1858f59f949f6dce129b57dfe1d",
    "schemas/examples/audit-event.break-glass-activation-succeeded.json": "18d6e36d9eec7b9f40825d0bd87d29b77e77b4fbf06cf92eee31503bb296daf5",
    "schemas/examples/audit-event.issued.json": "0447dd458216997d6f329e07422845713a3d7f147246058d7f961f8aaea17868",
    "schemas/examples/audit-event.local-grant.json": "1814ebf8a03d48cf50e9e346bb180e9655137523acbc0e4ef34499dbe7e57e1b",
    "schemas/examples/audit-event.routing-denied.json": "b2df37ed026b1475f89706ac8d17ec648090046993214bf613f57f86495e9aeb",
    "schemas/examples/break-glass-entitlement.create.json": "c08d5c4ae58b8dd4e55c5354031819bd6f4a6ab5e697bbf8d13600dc4ed5fed1",
    "schemas/examples/break-glass-entitlement.json": "f6b6887da6b0f88b694e6db8c0c74e96752d4609c2370325ce6f2c73b88ed6c0",
    "schemas/examples/break-glass-entitlement.revocation-response.json": "22d206783442323aa5b9dbfbea53d8b517144aa67260d51b38ce0b6f23031a4c",
    "schemas/examples/break-glass-entitlement.revoke.json": "3456b1cc2b1a04a6ae5a2b0b8fc3a37548545bb2fd9bc24fef1a70b14162bdd2",
    "schemas/examples/ca-public-key-bundle.json": "15d6c7193bd060e99adeb8734a662c090484d967da772beb993ce017b0985422",
    "schemas/examples/certificate-request.break-glass-cache.json": "ab70f69aa95381f4aa6b0f8af800e49d2a15104a155a54c0752a9018c3088d49",
    "schemas/examples/certificate-request.direct.json": "ff65f4cc640f9333ece4d1db983de8ff2b7cd1e3b4690ea4b345ff5a1552ae85",
    "schemas/examples/certificate-request.local-grant.json": "e7c278731387b1dfbe33d97af2bbaf8b215d7535c7ab2b46c3c0b09205592036",
    "schemas/examples/certificate-request.transport-hop.json": "35c5109ac9fa59c9e779edecd4e4202c9668d514ff2701b80db9bdb11ab3d115",
    "schemas/examples/certificate-status.break-glass.json": "d3cd97401169a69b81888228a77f410836d0a0c000691a6a4e9cffb5c67529bf",
    "schemas/examples/certificate-status.issued.json": "0d686f510581ef0da7f2262a68b0beaad4c9febc144d4cc9e840628ca86ef286",
    "schemas/examples/certificate-status.pending.json": "4e952d7431003e9bbdecdf3f415716b82bb69f37ec9f7a0bd875a1a4be4992ee",
    "schemas/examples/device-enrollment.json": "58b4341f85a56c035a99342da0d87010fddda952a551c98667a08ac5a63c5c34",
    "schemas/examples/device-lifecycle-event.json": "1848bf831a11d6251e1686e1859b36e357bd8d9e5b36348a0f5f7cf5cc21f2f5",
    "schemas/examples/device-lifecycle-event.list.json": "922337ecbe089bfec2d06a8a65344e4210a1af23cc6d88c8935503cf2f6c09e3",
    "schemas/examples/device-status.json": "cc9d458501b22f41131bd3a732e151a3bbcac1a60f05caddb38487d0a22ae807",
    "schemas/examples/invalid/audit-batch.break-glass-recorded-after-sent.json": "0811b31e719b286b0a739e2fcb14dd80c8e778a9e0f11655481b9ac4cef9c9cf",
    "schemas/examples/invalid/audit-event.auto-sign-without-grant.json": "4319382854bf6337c0bd25c2839a229c47839c20f0ceaaffc8af6a8b56e7a84d",
    "schemas/examples/invalid/audit-event.break-glass-certificate-serial.json": "36527168ee7a19f41f50ac5a5989ecb6247583c3693c2b99d0202f183b08941f",
    "schemas/examples/invalid/audit-event.break-glass-event-time-after-recorded.json": "c33853e8dcf5c4abd3d9f96ea4d98370e4759f7b40a2abbc466c2828684dd438",
    "schemas/examples/invalid/audit-event.break-glass-failed-reauth-without-method.json": "f67e959863a9e87f4b9d0a5f146f4b9c0684b2b5e7637c36a434da7751ed2f4d",
    "schemas/examples/invalid/audit-event.break-glass-failed-without-failure-reason.json": "3589494188c781466eb6f8b93e4eff81ed2bd480ba91b16c460e85e1b915dd63",
    "schemas/examples/invalid/audit-event.break-glass-field-outside-activation.json": "bc2a88d8af049d67438ccec3bdd09194164925ec4f98a85f7d75af63cdcd0728",
    "schemas/examples/invalid/audit-event.break-glass-local-grant-reauth.json": "7027d46dca38193c6bac747a5828eb0c0a307916787e6b17b11738435adbbb6d",
    "schemas/examples/invalid/audit-event.break-glass-non-strict-timestamp.json": "fe6fb6ba979fa1ae5cb9d7905e648196315f1486ae9ccd797c43867701ee6fff",
    "schemas/examples/invalid/audit-event.break-glass-origin-outside-activation.json": "4361cc8f88ac2a4da009754ade1aac991305a8d4a1af1555352d3a724e2725a3",
    "schemas/examples/invalid/audit-event.break-glass-succeeded-not-reauthenticated.json": "bd3b5073af9d6a54a2577c87580d4fd0f2640d3cb7e76faa264e15cb23605f68",
    "schemas/examples/invalid/audit-event.break-glass-succeeded-with-failure-reason.json": "6ed8f7d0e509295e67e27f4903bb4b967fd57c7f5103c639b289c7a026a8613f",
    "schemas/examples/invalid/audit-event.rejected-grant-approved.json": "fb235430e8ab216c6e662b053b852b8dfc4c113e314b949ae3e3385bdb477ec0",
    "schemas/examples/invalid/audit-event.rejected-grant-missing-grant-id.json": "32a581b8573ee9ff202c23b2e61706d72107f3b396b3590182f506ae148650fa",
    "schemas/examples/invalid/audit-event.routing-denied-approved-at.json": "8368451bf57e003ee9da3eeb349e8a663c58ca601596d5d95261d181b08957e0",
    "schemas/examples/invalid/audit-event.routing-denied-missing-attempt.json": "4cd0e0cf5be3bf67702b4875f1149dc4391aae0dce76833a183c201f8b8e777b",
    "schemas/examples/invalid/break-glass-entitlement.revoked-missing-reason.json": "695d201bef6f61e9bc7fd3ac604be22444bcd0ef427f1516a58de7debd03a5fd",
    "schemas/examples/invalid/break-glass-entitlement.revoked-missing-revocation-reason.json": "2ec891ce166cdb782f05c2fbe048fdaeb1c08d6a7c550869acf241d4f4251477",
    "schemas/examples/invalid/break-glass-entitlement.too-many-targets.json": "2146c08160d7e670ab8f84ca1c1756a969d47fe66b1bab0512bbc573665e465c",
    "schemas/examples/invalid/break-glass-entitlement.window-inverted.json": "b2d1dabbbd29d6c574178b731fd191d29823fa82c59211d5cd8d067ff1aa4fb8",
    "schemas/examples/invalid/break-glass-entitlement.window-non-strict-timestamp.json": "d1e520f540f39e6ce1dba986dc9dcba689cfcf6659921fe079b2c7b57aa39414",
    "schemas/examples/invalid/break-glass-entitlement.window-too-long.json": "a201c7b5e9c169f7b98bcb200a9ef0b6a6b9ca1f40b76f9f99dc163170170eb7",
    "schemas/examples/invalid/certificate-request.local-grant-wrong-target.json": "32d6fe707f54bd2987c0ccadc44be140502f13103c7c65fc24488f41fd0e2b22",
    "schemas/examples/invalid/certificate-request.uuid-principal.json": "be8198a15c9503cb4d076418ca63a24e5eacf47870a2b432c55a6c3a47d07f12",
    "schemas/examples/invalid/certificate-status.break-glass-missing-entitlement-id.json": "9eb6355957a63edb99c58e3c8ba5c5b3c3ec9b080f53f5a763dac626bd56bae8",
    "schemas/examples/invalid/certificate-status.standard-with-entitlement-id.json": "565761212201913fdb8b2769c11f7442a1bb1684fdbbb1fe334ed3ac4aa61646",
    "schemas/examples/invalid/local-grant.expired.json": "d778cc47e46e5e2059c52d357c6fbf8f36c07cddd5004d122a6bdc93945620b8",
    "schemas/examples/invalid/local-grant.missing-target.json": "563129696c609e32367fb03973f0289ec84b15e94144c315e96f00b34dd6e79e",
    "schemas/examples/local-grant.json": "66eaa0352a08d525aab03b32f9a6303db4c04c30d00007362e1d549e7ab683e7",
    "schemas/examples/pending-approval.list.json": "77f62a46f44884c4036d70af8c88a2dbd1ef8b90d753d81b1fabdccf2d36d1f8",
    "schemas/local-grant.schema.json": "86b66b1adeca7661c2cf505d23dcd240dbf0a288f7c2ccb35936ce6cf66fbe6c",
    "schemas/pending-approval.schema.json": "10cc7ae467e6907eaeb1fc88530da22c1552206f95926927da649cc26ccd641a",
    "schemas/problem.schema.json": "7ba66530431bd32bbd5686df7e9d9dc62802bb1f65edcd22c5071b803b142781",
}

REQUIRED_DOCS = [
    "README.md",
    "docs/README.md",
    "docs/CONTRACT-VERSION.md",
    "docs/audit-chain-and-export.md",
    "docs/security-baseline.md",
    "docs/performance-baseline.md",
    "docs/release-and-deployment.md",
    "docs/zero-to-deploy.md",
]

BASELINE_LINK_DOCS = [
    "README.md",
    "docs/README.md",
    "docs/audit-chain-and-export.md",
    "docs/security-baseline.md",
    "docs/performance-baseline.md",
    "docs/release-and-deployment.md",
    "docs/zero-to-deploy.md",
    "specs/000-project-overall.md",
]

INDEX_LINKS = {
    "README.md": [
        "docs/audit-chain-and-export.md",
        "docs/security-baseline.md",
        "docs/performance-baseline.md",
        "docs/release-and-deployment.md",
        "docs/zero-to-deploy.md",
        "docs/README.md",
    ],
    "docs/README.md": [
        "audit-chain-and-export.md",
        "security-baseline.md",
        "performance-baseline.md",
        "release-and-deployment.md",
        "zero-to-deploy.md",
    ],
}

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")


def fail(failures: list[str], message: str) -> None:
    failures.append(message)


def read_text(root: Path, rel: str, failures: list[str]) -> str | None:
    path = root / rel
    if not path.is_file():
        fail(failures, f"missing required document: {rel}")
        return None
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        fail(failures, f"required document is empty: {rel}")
        return ""
    return text


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_wire_baseline(root: Path) -> list[str]:
    """Verify wire files are byte-identical to the contract-v1.5.0 manifest."""
    failures: list[str] = []
    actual: dict[str, str] = {}
    fixed = ("api/openapi.yaml", "models/go/contracts.go")
    for rel in fixed:
        path = root / rel
        if path.is_symlink():
            fail(failures, f"wire baseline {WIRE_BASELINE_TAG}: {rel} must not be a symlink")
        elif path.is_file():
            actual[rel] = sha256_file(path)
    schemas = root / "schemas"
    if schemas.is_symlink():
        fail(failures, f"wire baseline {WIRE_BASELINE_TAG}: schemas must not be a symlink")
    elif schemas.is_dir():
        for path in sorted(schemas.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                fail(failures, f"wire baseline {WIRE_BASELINE_TAG}: {rel} must not be a symlink")
            elif path.is_file():
                actual[rel] = sha256_file(path)

    for rel in sorted(set(WIRE_BASELINE_SHA256) - set(actual)):
        fail(failures, f"wire baseline {WIRE_BASELINE_TAG}: missing file {rel}")
    for rel in sorted(set(actual) - set(WIRE_BASELINE_SHA256)):
        fail(failures, f"wire baseline {WIRE_BASELINE_TAG}: unexpected extra file {rel}")
    for rel in sorted(set(WIRE_BASELINE_SHA256) & set(actual)):
        expected = WIRE_BASELINE_SHA256[rel]
        if actual[rel] != expected:
            fail(
                failures,
                f"wire baseline {WIRE_BASELINE_TAG}: {rel} changed "
                f"(sha256 {actual[rel]} != {expected}); docs-only releases must not alter wire files",
            )
    return failures


def iter_sections(text: str):
    lines = text.splitlines()
    indexes: list[tuple[int, int, str]] = []
    for i, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if match:
            indexes.append((i, len(match.group(1)), match.group(2).strip()))
    for pos, (line_no, level, heading) in enumerate(indexes):
        end = len(lines)
        for next_no, next_level, _ in indexes[pos + 1 :]:
            if next_level <= level:
                end = next_no
                break
        yield level, heading, "\n".join(lines[line_no + 1 : end])


def has_heading(text: str, pattern: str) -> bool:
    return any(re.search(pattern, heading) for _, heading, _ in iter_sections(text))


def section_body(text: str, heading_pattern: str) -> str | None:
    for _, heading, body in iter_sections(text):
        if re.search(heading_pattern, heading):
            return body
    return None


def split_table_cells(line: str) -> list[str]:
    stripped = line.strip()
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", stripped[1:-1])]


def is_separator_cells(cells: list[str]) -> bool:
    normalized = [cell.replace(" ", "") for cell in cells]
    return bool(normalized) and all(
        cell and SEP_CELL_RE.match(cell) for cell in normalized
    )


def parse_tables(text: str) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    current: list[list[str]] | None = None
    for line in text.splitlines():
        if not TABLE_ROW_RE.match(line):
            current = None
            continue
        cells = split_table_cells(line)
        if is_separator_cells(cells):
            continue
        if current is None:
            current = []
            tables.append(current)
        current.append(cells)
    return tables


def validate_tables(rel: str, text: str, failures: list[str]) -> None:
    """Every Markdown table must have matching header/delimiter/data cell counts."""
    lines = text.splitlines()
    index = 0
    in_fence = False
    while index < len(lines):
        stripped = lines[index].strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            index += 1
            continue
        if in_fence or not TABLE_ROW_RE.match(lines[index]):
            index += 1
            continue
        start = index
        block: list[tuple[int, str]] = []
        while index < len(lines) and TABLE_ROW_RE.match(lines[index]):
            block.append((index + 1, lines[index]))
            index += 1
        if len(block) < 2:
            fail(
                failures,
                f"{rel}:{start + 1}: table missing header/delimiter rows",
            )
            continue
        header_no, header_line = block[0]
        delimiter_no, delimiter_line = block[1]
        header_cells = split_table_cells(header_line)
        delimiter_cells = split_table_cells(delimiter_line)
        if not is_separator_cells(delimiter_cells):
            fail(
                failures,
                f"{rel}:{delimiter_no}: malformed or missing table delimiter row "
                f"(header at line {header_no})",
            )
            continue
        if len(delimiter_cells) != len(header_cells):
            fail(
                failures,
                f"{rel}:{delimiter_no}: table delimiter has {len(delimiter_cells)} "
                f"columns, expected {len(header_cells)} (header at line {header_no})",
            )
        for row_no, row_line in block[2:]:
            row_cells = split_table_cells(row_line)
            if len(row_cells) != len(header_cells):
                fail(
                    failures,
                    f"{rel}:{row_no}: table row has {len(row_cells)} columns, "
                    f"expected {len(header_cells)} (header at line {header_no})",
                )


def find_table(text: str, required_headers: tuple[str, ...]) -> list[list[str]] | None:
    for table in parse_tables(text):
        if not table:
            continue
        header = " ".join(table[0]).lower()
        if all(term.lower() in header for term in required_headers):
            return table
    return None


def find_row(table: list[list[str]], first_cell_pattern: str) -> list[str] | None:
    for row in table[1:]:
        if row and re.search(first_cell_pattern, plain(row[0])):
            return row
    return None


def plain(cell: str) -> str:
    return re.sub(r"[`*]", "", cell).strip()


def require_regex(
    failures: list[str],
    rel: str,
    text: str | None,
    pattern: str,
    label: str,
    flags: int = 0,
) -> None:
    if text is not None and not re.search(pattern, text, flags):
        fail(failures, f"{rel}: missing structured content: {label}")


def require_identifier(failures: list[str], rel: str, text: str | None, ident: str) -> None:
    if text is None:
        return
    pattern = rf"(?<![A-Za-z0-9_]){re.escape(ident)}(?![A-Za-z0-9_])"
    if not re.search(pattern, text):
        fail(failures, f"{rel}: missing required normative identifier {ident!r}")


def require_link(failures: list[str], rel: str, text: str | None, target: str) -> None:
    if text is None:
        return
    pattern = rf"\]\([^)]*{re.escape(target)}[^)]*\)"
    if not re.search(pattern, text):
        fail(failures, f"{rel}: missing Markdown link to {target!r}")


def check_canonical_baseline(contract_text: str, failures: list[str]) -> None:
    rel = "docs/CONTRACT-VERSION.md"
    table = find_table(contract_text, ("项目", "值"))
    if table is None:
        fail(failures, f"{rel}: missing canonical version table (项目/值)")
        return
    expected_rows = [
        (r"契约 tag.*文档发布", r"contract-v1\.5\.3", "contract-v1.5.3"),
        (r"契约 tag.*文档发布", r"docs-only", "docs-only tag marker"),
        (r"wire\s*契约基线", r"contract-v1\.5\.0", "wire baseline contract-v1.5.0"),
        (r"产品发布基线", r"v1\.0\.0", "product baseline v1.0.0"),
        (r"OpenAPI.*info\.version", r"1\.5\.0", "OpenAPI info.version 1.5.0"),
    ]
    for first_cell, value_pattern, label in expected_rows:
        row = find_row(table, first_cell)
        if row is None:
            fail(failures, f"{rel}: canonical version table missing row {label}")
        elif not re.search(value_pattern, " ".join(row[1:])):
            fail(failures, f"{rel}: canonical version table row for {label} has unexpected value")

    require_regex(
        failures,
        rel,
        contract_text,
        r"唯一.*(?:规范)?事实源",
        "canonical baseline table ownership note",
    )
    require_regex(
        failures,
        rel,
        contract_text,
        r"v1\.1[^\n]*产品里程碑",
        "v1.1 product milestone clarification",
    )
    require_regex(
        failures,
        rel,
        contract_text,
        r"v1\.1[^\n]*(?:不是|非)\s*契约版本号",
        "v1.1 is not a contract version",
    )

    v153_body = section_body(contract_text, r"^v1\.5\.3（docs-only）$")
    if v153_body is None:
        fail(failures, f"{rel}: missing ### v1.5.3（docs-only） change summary")
    else:
        for ident in (
            "api/openapi.yaml",
            "schemas/*.schema.json",
            "models/go/contracts.go",
            "schemas/examples/",
        ):
            require_identifier(failures, rel, v153_body, ident)
        for pattern, label in [
            (r"contract-v1\.5\.0", "v1.5.3 wire baseline contract-v1.5.0"),
            (r"2026-12-20", "v1.5.3 approval date 2026-12-20"),
            (r"wuyuzaddd/ssh-ca-center#187|T167", "v1.5.3 authorization ticket"),
            (r"wuyuzaddd/ssh-ca-center#188|T168", "v1.5.3 downstream sync ticket"),
            (r"VMware", "v1.5.3 VMware reference VM"),
            (r"testVM", "v1.5.3 approved test VM identity testVM"),
            (r"VMware(?:\s+Workstation)?\s+25", "v1.5.3 VMware version 25"),
            (r"16\s*(?:个)?\s*(?:逻辑\s*)?(?:x86_64\s*)?vCPU|16\s*vCPU", "v1.5.3 16 vCPU reference"),
            (r"16\s*GiB", "v1.5.3 16 GiB reference RAM"),
            (r"无\s*swap", "v1.5.3 no-swap reference"),
            (r"ext4", "v1.5.3 local ext4 storage"),
            (r"/data", "v1.5.3 legacy /data compatibility"),
            (r"ZFS", "v1.5.3 legacy ZFS compatibility"),
            (r"3\.5\s*GiB", "v1.5.3 Postgres 3.5 GiB RSS"),
            (r"3,758,096,384", "v1.5.3 Postgres RSS byte budget"),
            (r"9\.0\s*GiB", "v1.5.3 OS/headroom 9.0 GiB"),
            (r"6\s*GiB", "v1.5.3 6 GiB Postgres data+WAL budget"),
            (r"6,442,450,944", "v1.5.3 6 GiB byte budget"),
            (r"7\s*GiB", "v1.5.3 7 GiB local peak budget"),
            (r"7,516,192,768", "v1.5.3 7 GiB byte budget"),
            (r"4\s*GiB", "v1.5.3 old 4 GiB value recorded"),
            (r"5\s*GiB", "v1.5.3 old 5 GiB value recorded"),
            (r"2\.5\s*GiB", "v1.5.3 CI derived total budget"),
            (r"0\.5\s*GiB", "v1.5.3 PR smoke / CI temp budget"),
            (r"S0", "v1.5.3 stage S0 unchanged"),
            (r"S1", "v1.5.3 stage S1 unchanged"),
            (r"S2", "v1.5.3 stage S2 unchanged"),
            (r"S3", "v1.5.3 stage S3 unchanged"),
            (r"S4", "v1.5.3 stage S4 unchanged"),
            (r"500", "v1.5.3 batch 500 unchanged"),
            (r"250\s*ms", "v1.5.3 interactive p95 unchanged"),
            (r"1,000\s*ms", "v1.5.3 audit p99 unchanged"),
            (r"99\.9%", "v1.5.3 success rate unchanged"),
            (r"synchronous_commit=on", "v1.5.3 durability unchanged"),
            (r"阶段报告", "v1.5.3 stage report rule unchanged"),
            (r"阈值", "v1.5.3 threshold rule unchanged"),
            (r"contract-v1\.5\.3", "v1.5.3 tag creation note"),
        ]:
            require_regex(failures, rel, v153_body, pattern, label)

    v152_body = section_body(contract_text, r"^v1\.5\.2（docs-only）$")
    if v152_body is None:
        fail(failures, f"{rel}: missing ### v1.5.2（docs-only） change summary")
    else:
        for ident in (
            "api/openapi.yaml",
            "schemas/*.schema.json",
            "models/go/contracts.go",
            "schemas/examples/",
        ):
            require_identifier(failures, rel, v152_body, ident)
        for pattern, label in [
            (r"contract-v1\.5\.0", "v1.5.2 wire baseline contract-v1.5.0"),
            (r"2026-12-19", "v1.5.2 approval date 2026-12-19"),
            (r"wuyuzaddd/ssh-ca-center#178|T158", "v1.5.2 authorization ticket"),
            (r"S0", "v1.5.2 stage S0"),
            (r"S1", "v1.5.2 stage S1"),
            (r"S2", "v1.5.2 stage S2"),
            (r"S3", "v1.5.2 stage S3"),
            (r"S4", "v1.5.2 stage S4"),
            (r"50,000", "v1.5.2 current 50,000-device target"),
            (r"100,000", "v1.5.2 gated 100,000 stage"),
            (r"200,000", "v1.5.2 legacy 200,000 stretch"),
            (r"非阻断", "v1.5.2 non-blocking S4"),
            (r"ZFS", "v1.5.2 ZFS environment rule"),
            (r"/data/sshca-loadtest", "v1.5.2 /data evidence paths"),
            (r"不使用\s*NAS", "v1.5.2 no NAS rule"),
            (r"阶段报告", "v1.5.2 stage report rule"),
            (r"阈值", "v1.5.2 threshold rule"),
        ]:
            require_regex(failures, rel, v152_body, pattern, label)

    v151_body = section_body(contract_text, r"^v1\.5\.1（docs-only）$")
    if v151_body is None:
        fail(failures, f"{rel}: missing historical ### v1.5.1（docs-only） change summary")
    else:
        for ident in (
            "api/openapi.yaml",
            "schemas/*.schema.json",
            "models/go/contracts.go",
            "schemas/examples/",
        ):
            require_identifier(failures, rel, v151_body, ident)
        if re.search(r"(?<![A-Za-z0-9_])GLOSSARY(?![A-Za-z0-9_])", v151_body):
            fail(failures, f"{rel}: v1.5.1 change summary must not claim a GLOSSARY update")

    for line in contract_text.splitlines():
        if "S12 可作为 v1.1" in line and "废弃" not in line:
            fail(failures, f"{rel}: stale S12/v1.1 ambiguity without deprecation note")


def check_audit_doc(text: str, failures: list[str]) -> None:
    rel = "docs/audit-chain-and-export.md"
    for pattern, label in [
        (r"Record_Hash.*预像", "Record_Hash preimage section"),
        (r"投影版本", "projection version section"),
        (r"WORM\s*导出|导出目录与文件格式", "WORM export format section"),
        (r"批次成员完整性", "batch member integrity section"),
        (r"离线验证器", "offline verifier section"),
    ]:
        if not has_heading(text, pattern):
            fail(failures, f"{rel}: missing section heading: {label}")

    for ident in (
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
        "ca-audit-verify",
        "batch_hash",
        "LEGACY_BATCH",
        "服务端生成字段",
    ):
        require_identifier(failures, rel, text, ident)

    require_regex(
        failures,
        rel,
        text,
        r"record_hash\s*=\s*lowercase_hex\(SHA256\(canonical_bytes",
        "Record_Hash preimage formula",
    )
    require_regex(failures, rel, text, r"0{64}", "all-zero genesis hash")

    projection = find_table(text, ("projection_version", "allowlist"))
    if projection is None:
        fail(failures, f"{rel}: missing projection_version table")
    else:
        for version, baseline in (("1", "v1.3.0"), ("2", "v1.4.0"), ("3", "v1.5.0")):
            row = find_row(projection, rf"^{version}$")
            if row is None:
                fail(failures, f"{rel}: projection_version table missing row {version}")
            elif baseline not in " ".join(row[1:]):
                fail(failures, f"{rel}: projection_version {version} row missing baseline {baseline}")


def check_security_doc(text: str, failures: list[str]) -> None:
    rel = "docs/security-baseline.md"
    for pattern, label in [
        (r"传输与认证边界", "transport/auth boundary section"),
        (r"Token 模型", "token model section"),
        (r"非浏览器客户端与 CSRF", "non-browser CSRF section"),
        (r"私钥.*日志", "private key/log redaction section"),
        (r"Fail-closed", "fail-closed section"),
        (r"安全核对项", "security checklist section"),
    ]:
        if not has_heading(text, pattern):
            fail(failures, f"{rel}: missing section heading: {label}")

    require_regex(failures, rel, text, r"POST\s+/v1/devices/enroll", "enroll endpoint exception")
    require_regex(failures, rel, text, r"enrollmentToken[^\n]*opaque", "enrollmentToken opaque format")
    require_regex(failures, rel, text, r"enrollmentToken[\s\S]{0,240}不是\s*JWT", "enrollmentToken is not a JWT")

    token_section = section_body(text, r"Token 模型")
    if token_section is None:
        token_section = text
    if re.search(r"所有\s*bearer\s*token[^\n]*JWT", token_section):
        fail(failures, f"{rel}: JWT wording must explicitly exclude enrollmentToken")

    token_table = find_table(text, ("Token", "claims"))
    if token_table is None:
        fail(failures, f"{rel}: missing token claims table")
    else:
        row_specs = [
            ("adminToken", [r"mTLS", r"exp", r"sub", r"role", r"aud"], "adminToken"),
            ("deviceToken", [r"mTLS", r"exp", r"role\s*=\s*`?cli`?", r"sub"], "deviceToken"),
            ("approverToken", [r"mTLS", r"exp", r"amr", r"auth_time"], "approverToken"),
        ]
        for name, patterns, label in row_specs:
            row = find_row(token_table, rf"^{name}$")
            if row is None:
                fail(failures, f"{rel}: token table missing {label} row")
                continue
            row_text = " ".join(row)
            for pattern in patterns:
                if not re.search(pattern, row_text):
                    fail(failures, f"{rel}: {label} row missing required semantic {pattern!r}")
        device_row = find_row(token_table, r"^deviceToken$")
        if device_row is not None and "部署必须选定" in " ".join(device_row):
            fail(failures, f"{rel}: deviceToken role must be authoritative role=cli, not deployment-selected")

    fail_closed = section_body(text, r"Fail-closed")
    if fail_closed is not None:
        for endpoint in ("/healthz", "/readyz", "/metrics"):
            require_identifier(failures, rel, fail_closed, endpoint)

    checklist = find_table(text, ("ID", "核对项"))
    if checklist is None:
        fail(failures, f"{rel}: missing security checklist table")
    else:
        ids = {plain(row[0]) for row in checklist[1:] if row}
        missing = [f"SEC-{n:02d}" for n in range(1, 13) if f"SEC-{n:02d}" not in ids]
        if missing:
            fail(failures, f"{rel}: security checklist missing entries: {', '.join(missing)}")


def check_performance_doc(text: str, failures: list[str]) -> None:
    rel = "docs/performance-baseline.md"
    for pattern, label in [
        (r"数据规模", "data scale/stage ladder section"),
        (r"参考部署环境", "reference environment section"),
        (r"固定负载 profile", "fixed load profile section"),
        (r"测量方法", "measurement method section"),
        (r"通过 / 失败阈值", "pass/fail thresholds section"),
        (r"阶段报告", "stage report/escalation rules section"),
        (r"复跑触发条件", "rerun trigger section"),
    ]:
        if not has_heading(text, pattern):
            fail(failures, f"{rel}: missing section heading: {label}")

    require_regex(failures, rel, text, r"contract-v1\.5\.3", "docs-only contract-v1.5.3 baseline marker")
    require_regex(failures, rel, text, r"contract-v1\.5\.0", "unchanged wire contract-v1.5.0 marker")

    # S0–S4 fixed stage ladder table.
    ladder = find_table(text, ("阶段", "定位/门禁", "已注册设备"))
    if ladder is None:
        fail(failures, f"{rel}: missing S0–S4 stage ladder table")
    else:
        common_s2 = {
            "batch": r"^500$",
            "post": r"^10$",
            "interactive": r"^990$",
            "rates": r"^300\s*/\s*300\s*/\s*150\s*/\s*100\s*/\s*100\s*/\s*40$",
            "warmup": r"^60\s*s$",
            "measure": r"^300\s*s$",
            "rounds": r"^3$",
        }
        expected_stages: dict[str, dict[str, str]] = {
            "S0": {
                "role": r"起步|回归",
                "devices": r"^5,000$",
                "subjects": r"≥\s*500$",
                "targets": r"≥\s*250$",
                "http": r"^250$",
                "events": r"^1,250$",
                "batch": r"^500$",
                "post": r"^2\.5$",
                "interactive": r"^247\.5$",
                "rates": r"^75\s*/\s*75\s*/\s*37\.5\s*/\s*25\s*/\s*25\s*/\s*10$",
                "warmup": r"^30\s*s$",
                "measure": r"^120\s*s$",
                "rounds": r"^1$",
            },
            "S1": {
                "role": r"中间",
                "devices": r"^20,000$",
                "subjects": r"≥\s*2,000$",
                "targets": r"≥\s*1,000$",
                "http": r"^500$",
                "events": r"^2,500$",
                "batch": r"^500$",
                "post": r"^5$",
                "interactive": r"^495$",
                "rates": r"^150\s*/\s*150\s*/\s*75\s*/\s*50\s*/\s*50\s*/\s*20$",
                "warmup": r"^30\s*s$",
                "measure": r"^120\s*s$",
                "rounds": r"^1$",
            },
            "S2": {
                "role": r"当前.*目标",
                "devices": r"^50,000$",
                "subjects": r"≥\s*5,000$",
                "targets": r"≥\s*2,500$",
                "http": r"^1,000$",
                "events": r"^5,000$",
                **common_s2,
            },
            "S3": {
                "role": r"S2.*用户.*确认",
                "devices": r"^100,000$",
                "subjects": r"≥\s*10,000$",
                "targets": r"≥\s*5,000$",
                "http": r"^1,000$",
                "events": r"^5,000$",
                **common_s2,
            },
            "S4": {
                "role": r"非阻断|stretch",
                "devices": r"^200,000$",
                "subjects": r"≥\s*20,000$",
                "targets": r"≥\s*10,000$",
                "http": r"^1,000$",
                "events": r"^5,000$",
                **common_s2,
            },
        }
        field_index = {
            "role": 1,
            "devices": 2,
            "subjects": 3,
            "targets": 4,
            "http": 5,
            "events": 6,
            "batch": 7,
            "post": 8,
            "interactive": 9,
            "rates": 10,
            "warmup": 11,
            "measure": 12,
            "rounds": 13,
        }
        for stage, fields in expected_stages.items():
            row = find_row(ladder, rf"^{stage}$")
            if row is None:
                fail(failures, f"{rel}: stage ladder missing row {stage}")
                continue
            if len(row) < 14:
                fail(failures, f"{rel}: stage {stage} ladder row has {len(row)} cells, expected 14")
                continue
            for field, pattern in fields.items():
                cell = plain(row[field_index[field]])
                if not re.search(pattern, cell):
                    fail(
                        failures,
                        f"{rel}: stage {stage} ladder {field} mismatch "
                        f"(expected {pattern!r}, got {cell!r})",
                    )

    require_regex(
        failures,
        rel,
        text,
        r"当前[^\n]{0,20}(?:验收)?目标[^\n]{0,20}S2",
        "current acceptance target S2 statement",
    )
    require_regex(
        failures,
        rel,
        text,
        r"S3[^\n]{0,160}S2[\s\S]{0,120}用户[^\n]{0,20}确认",
        "S3 requires S2 smooth pass and user confirmation",
    )
    require_regex(failures, rel, text, r"S4[^\n]{0,160}非阻断", "S4 non-blocking stretch statement")

    # Explicit mixed-workload arithmetic and derived endpoint rates.
    require_regex(
        failures,
        rel,
        text,
        r"audit POST rate\s*=\s*audit_events_per_sec\s*/\s*batch_size",
        "audit POST rate arithmetic",
    )
    require_regex(
        failures,
        rel,
        text,
        r"interactive 总 rate\s*=\s*总 HTTP rate\s*[−-]\s*audit POST rate",
        "interactive total arithmetic",
    )
    require_regex(failures, rel, text, r"30:30:15:10:10:4", "relative endpoint weight split")
    derived = find_table(text, ("阶段", "审计 POST req/s", "interactive 总 req/s"))
    if derived is None:
        fail(failures, f"{rel}: missing derived per-endpoint rate table")
    else:
        derived_specs = [
            (r"^S0$", ["2.5", "247.5", "75", "75", "37.5", "25", "25", "10"]),
            (r"^S1$", ["5", "495", "150", "150", "75", "50", "50", "20"]),
            (r"^S2\s*/\s*S3\s*/\s*S4$", ["10", "990", "300", "300", "150", "100", "100", "40"]),
        ]
        for row_pattern, values in derived_specs:
            row = find_row(derived, row_pattern)
            if row is None:
                fail(failures, f"{rel}: derived endpoint table missing row {row_pattern}")
                continue
            for index, expected in enumerate(values, start=1):
                cell = plain(row[index]) if index < len(row) else ""
                if not re.search(rf"^{re.escape(expected)}$", cell):
                    fail(
                        failures,
                        f"{rel}: derived endpoint row {row_pattern} cell {index} "
                        f"expected {expected!r}, got {cell!r}",
                    )

    mix = find_table(text, ("相对权重", "请求类型", "负载构造"))
    if mix is None:
        fail(failures, f"{rel}: missing mixed load endpoint table")
    else:
        endpoint_specs = [
            ("30", "POST /v1/certificates"),
            ("30", "GET /v1/certificates/{request_id}"),
            ("15", "GET /v1/approvals/pending"),
            ("10", "POST /v1/approvals/{request_id}/decision"),
            ("10", "GET /v1/ca/public-keys"),
            ("4", "GET /v1/revocations/krl"),
        ]
        actual_pairs: list[tuple[str, str]] = []
        for row in mix[1:]:
            if len(row) < 2:
                continue
            weight = plain(row[0])
            endpoint = plain(row[1])
            if re.fullmatch(r"\d+(?:\.\d+)?", weight):
                actual_pairs.append((weight, endpoint))
        if actual_pairs != endpoint_specs:
            fail(
                failures,
                f"{rel}: mixed load endpoint rows/weights mismatch "
                f"(expected {endpoint_specs}, got {actual_pairs})",
            )
        if "POST /v1/audit/events" not in text:
            fail(failures, f"{rel}: missing audit batch endpoint POST /v1/audit/events")

    # Reference environment (VMware Linux VM), exact budgets, path rules, legacy ZFS compatibility.
    env = section_body(text, r"参考部署环境")
    if env is None:
        fail(failures, f"{rel}: missing reference environment section")
    else:
        for pattern, label in [
            (r"VMware\s*Workstation", "VMware Workstation reference VM"),
            (r"testVM", "approved test VM identity testVM"),
            (r"VMware(?:\s+Workstation)?\s+25", "VMware version 25"),
            (r"16\s*(?:个)?\s*(?:逻辑\s*)?(?:x86_64\s*)?vCPU", "16 logical x86_64 vCPU"),
            (r"16\s*GiB\s*RAM", "16 GiB RAM"),
            (r"无\s*swap", "no swap"),
            (r"ext4", "local ext4 storage"),
            (r"单文件[^\n]{0,30}VMDK|VMDK[^\n]{0,30}单文件", "single-file VMware VMDK"),
            (r"≥\s*20\s*GiB|至少[^\n]{0,20}20\s*GiB", "VMDK >=20 GiB available"),
            (r"桥接|bridged", "bridged network"),
            (r"低延迟|low-latency", "low-latency network"),
            (r"i9-13900HX", "actual VM CPU fact"),
            (r"15,961\s*MiB", "actual VM RAM fact"),
            (r"swap\s*0", "actual VM swap fact"),
            (r"94\.9\s*GiB", "actual VM disk capacity fact"),
            (r"/dev/sda1", "actual VM root device fact"),
            (r"86[–-]87\s*GiB", "actual VM free-space fact"),
            (r"0\.627\s*ms", "IO probe 4 KiB fsync p50"),
            (r"1\.75\s*ms", "IO probe 4 KiB fsync p95"),
            (r"2\.853\s*ms", "IO probe 4 KiB fsync max"),
            (r"703\.7\s*MiB/s", "IO probe 256 MiB fdatasync"),
            (r"834\.4\s*MiB/s", "IO probe 4x64 MiB concurrent"),
            (r"1,033\.3\s*MiB/s", "IO probe 8x64 MiB concurrent"),
            (r"路径可配置|可配置[^\n]{0,20}路径", "configurable local path"),
            (r"/home/", "configurable /home local path example"),
            (r"legacy[^\n]{0,30}/data[^\n]{0,30}ZFS|legacy[^\n]{0,30}ZFS", "legacy /data ZFS compatibility"),
            (r"兼容", "legacy ZFS accepted compatibility"),
            (r"禁止[^\n]{0,80}/var/tmp|不得使用[^\n]{0,30}/var/tmp", "forbid /var/tmp for data/work/evidence"),
            (r"NAS/SMB|SMB[^\n]{0,20}NAS", "forbid NAS/SMB"),
            (r"网络文件系统", "forbid network filesystems"),
            (r"/mnt/sshca-nas", "forbid /mnt/sshca-nas"),
            (r"证据[^\n]{0,20}本地", "evidence stored locally"),
            (r"SHA-256", "evidence SHA-256 hashes"),
            (r"解析后的[^\n]{0,10}路径", "record resolved local path"),
            (r"文件系统类型", "record filesystem type"),
            (r"容量", "record capacity"),
            (r"可用空间", "record free space"),
            (r"IO\s*探测", "record IO probe"),
            (r"偏差", "record VM/storage deviation"),
            (r"不得因[^\n]{0,80}放宽", "no threshold relaxation for VM/storage deviation"),
        ]:
            require_regex(failures, rel, env, pattern, label)

        component_budget = find_table(env, ("组件", "资源预算"))
        if component_budget is None:
            fail(failures, f"{rel}: missing component resource budget table")
        else:
            component_specs = [
                (r"^Postgres$", [r"4\s*CPU", r"3\.5\s*GiB\s*RSS", r"3,758,096,384\s*B"], "Postgres 4 CPU/3.5 GiB RSS"),
                (r"^CA 服务", [r"4\s*CPU", r"1\.5\s*GiB\s*RSS"], "CA 4 CPU/1.5 GiB RSS"),
                (r"^mock 服务", [r"1\s*CPU", r"0\.5\s*GiB\s*RSS"], "mocks 1 CPU/0.5 GiB RSS"),
                (r"^压测\s*harness$", [r"2\s*CPU", r"1\.5\s*GiB\s*RSS"], "harness 2 CPU/1.5 GiB RSS"),
                (r"^OS 与余量", [r"5\s*CPU", r"9\.0\s*GiB\s*RSS", r"16\.0\s*GiB"], "OS/headroom 5 CPU/9.0 GiB"),
                (r"^合计$", [r"16\s*vCPU", r"16\.0\s*GiB"], "total 16 vCPU/16 GiB"),
            ]
            for row_pattern, patterns, label in component_specs:
                row = find_row(component_budget, row_pattern)
                if row is None:
                    fail(failures, f"{rel}: component budget table missing {label} row")
                    continue
                row_text = " ".join(row)
                for pattern in patterns:
                    if not re.search(pattern, row_text):
                        fail(failures, f"{rel}: component budget row {label} missing {pattern!r}")
        for literal, label in (
            ("3,758,096,384", "Postgres 3.5 GiB RSS byte budget"),
            ("6,442,450,944", "6 GiB Postgres data+WAL byte budget"),
            ("7,516,192,768", "7 GiB local total peak byte budget"),
        ):
            require_identifier(failures, rel, env, literal)

        storage = find_table(env, ("执行环境", "本地存储要求"))
        if storage is None:
            fail(failures, f"{rel}: missing storage budget table")
        else:
            ref_row = find_row(storage, r"当前参考验收环境|VMware")
            if ref_row is None:
                fail(failures, f"{rel}: storage budget table missing current VMware/ext4 reference row")
            else:
                ref_text = " ".join(ref_row)
                for pattern, label in [
                    (r"(?<![\d.,])6\s*GiB", "reference Postgres data+WAL <= 6 GiB"),
                    (r"6,442,450,944", "reference 6 GiB exact byte budget"),
                    (r"(?<![\d.,])1\s*GiB", "reference temp <= 1 GiB"),
                    (r"(?<![\d.,])7\s*GiB", "reference local total peak <= 7 GiB"),
                    (r"7,516,192,768", "reference 7 GiB exact byte budget"),
                    (r"≥\s*2\s*GiB", "reference headroom >= 2 GiB"),
                    (r"ext4", "reference ext4 storage label"),
                    (r"/home/", "configurable local /home path"),
                    (r"解析", "record resolved path"),
                    (r"禁止", "forbid /var/tmp/NAS/network filesystems"),
                    (r"NAS|网络文件系统", "no NAS/network filesystem"),
                ]:
                    if not re.search(pattern, ref_text):
                        fail(failures, f"{rel}: current VMware/ext4 storage row missing {label}")

            legacy_row = find_row(storage, r"legacy.*ZFS|ZFS.*兼容")
            if legacy_row is None:
                fail(failures, f"{rel}: storage budget table missing legacy /data ZFS compatibility row")
            else:
                legacy_text = " ".join(legacy_row)
                for pattern, label in [
                    (r"/data", "/data compatibility path"),
                    (r"ZFS", "ZFS compatibility label"),
                    (r"兼容接受|兼容环境|被接受", "legacy ZFS explicitly accepted compatibility"),
                    (r"(?<![\d.,])6\s*GiB", "legacy ZFS Postgres <= 6 GiB"),
                    (r"(?<![\d.,])1\s*GiB", "legacy ZFS temp <= 1 GiB"),
                    (r"(?<![\d.,])7\s*GiB", "legacy ZFS local total peak <= 7 GiB"),
                    (r"≥\s*2\s*GiB", "legacy ZFS headroom >= 2 GiB"),
                    (r"不因\s*ZFS\s*放宽|不得因[^\n]{0,20}ZFS[^\n]{0,20}放宽", "no ZFS threshold relaxation"),
                ]:
                    if not re.search(pattern, legacy_text):
                        fail(failures, f"{rel}: legacy /data ZFS row missing {label}")
                if re.search(r"拒绝兼容|不接受|取消兼容", legacy_text):
                    fail(failures, f"{rel}: legacy /data ZFS row must remain accepted compatibility")

            ci_row = find_row(storage, r"CI 规模 profile")
            if ci_row is None:
                fail(failures, f"{rel}: storage budget table missing CI scale profile row")
            else:
                ci_text = " ".join(ci_row)
                for pattern, label in [
                    (r"2\s*GiB", "CI Postgres <= 2 GiB"),
                    (r"0\.5\s*GiB", "CI temp <= 0.5 GiB"),
                    (r"2\.5\s*GiB", "CI derived total <= 2.5 GiB"),
                ]:
                    if not re.search(pattern, ci_text):
                        fail(failures, f"{rel}: CI storage row missing {label}")

            smoke_row = find_row(storage, r"PR CI 轻量 smoke")
            if smoke_row is None:
                fail(failures, f"{rel}: storage budget table missing PR smoke row")
            elif not re.search(r"0\.5\s*GiB", " ".join(smoke_row)):
                fail(failures, f"{rel}: PR smoke row missing local peak <= 0.5 GiB budget")

    # Active performance doc must not keep old 12C/8G/3GiB/4GiB/5GiB mandates.
    for pattern, label in [
        (r"12\s*(?:个)?\s*(?:逻辑核|逻辑\s*x86_64|vCPU)", "old 12 vCPU/12-core environment"),
        (r"8\s*GiB\s*RAM", "old 8 GiB RAM environment"),
        (r"3(?:\.0)?\s*GiB\s*RSS", "old 3 GiB Postgres RSS budget"),
        (r"(?<![\d.,])4\s*GiB", "old 4 GiB storage budget"),
        (r"(?<![\d.,])5\s*GiB", "old 5 GiB local peak budget"),
        (r"总内存预算\s*=\s*8(?:\.0)?\s*GiB", "old 8 GiB total memory budget"),
    ]:
        if re.search(pattern, text):
            fail(failures, f"{rel}: forbidden stale old-environment/budget mandate: {label}")

    for bad_pattern, bad_label in [
        (r"专用\s*SMB\s*NAS", "mandatory SMB NAS wording"),
        (r"NAS\s*只存放", "mandatory NAS artifact storage wording"),
        (r"(?:必须|必跑)[^\n]{0,25}(?:全量|full)\s*profile", "stale mandatory full-profile wording"),
        (r"(?:全量|full)\s*profile[^\n]{0,25}(?:必跑|必须|不得)", "stale mandatory full-profile wording"),
    ]:
        if re.search(bad_pattern, text):
            fail(failures, f"{rel}: forbidden stale wording: {bad_label}")

    # Affirmative mandatory-NAS wording fails, but negated wording such as
    # "不需要使用 NAS" / "不得要求使用 NAS" is compatible and must pass.
    for match in re.finditer(
        r"(?:必须|需要|要求)[^\n。；]{0,30}(?:使用|依赖|写入|存放|归档)[^\n。；]{0,20}NAS",
        text,
    ):
        prefix = text[max(0, match.start() - 8) : match.start()]
        if re.search(r"(?:不|不得|禁止|无需|不需|非|无)\S{0,3}$", prefix):
            continue
        fail(failures, f"{rel}: forbidden stale wording: mandatory NAS requirement")

    # Reject prose that still makes 200,000 devices a blocking release gate;
    # explicitly non-blocking/legacy wording is allowed.
    for match in re.finditer(
        r"(?:200,000|200000|20\s*万)[^\n。；]{0,30}(?:必须|需要|要求|阻断|必跑|强制|门槛)",
        text,
    ):
        snippet = match.group(0)
        prefix = text[max(0, match.start() - 12) : match.start()]
        if re.search(r"(?:不|不得|不要求|不需要|并非|不是|无需|无|未|禁止)[^\n。；]{0,6}$", prefix):
            continue
        if any(
            neg in snippet
            for neg in (
                "非阻断", "不阻断", "不得", "不再", "无需", "不自动", "不作为",
                "不是", "不要求", "并非",
            )
        ):
            continue
        fail(failures, f"{rel}: forbidden stale wording: stale 200k blocking prose")

    cleanup = section_body(text, r"数据与清理预算")
    if cleanup is None:
        fail(failures, f"{rel}: missing data and cleanup budget section")
    else:
        for pattern, label in [
            (r"150,000", "S0/CI audit events per round"),
            (r"300,000", "S1 audit events per round"),
            (r"1,500,000", "S2-S4 audit events per round"),
            (r"(?<![\d.,])6\s*GiB", "current local Postgres data+WAL <= 6 GiB"),
            (r"sshca-loadtest/evidence", "local evidence archive path"),
            (r"解析后的本地证据目录|本地证据", "resolved local evidence directory"),
            (r"清理", "cleanup budget"),
            (r"≥\s*2\s*GiB", ">=2 GiB headroom after cleanup"),
            (r"不得提交[^\n]{0,20}secrets|不得提交 secrets", "no secrets committed"),
            (r"不使用\s*\**NAS\**|不得依赖 NAS", "no NAS dependency"),
        ]:
            require_regex(failures, rel, cleanup, pattern, label)

    # CI scale profile redefined to 50,000 devices / 250 req/s / 1,250 events/s.
    ci = section_body(text, r"^2\.2\s+CI 规模 profile")
    if ci is None:
        fail(failures, f"{rel}: missing CI scale profile subsection")
    else:
        for pattern, label in [
            (r"50,000\s*设备", "CI 50,000 devices"),
            (r"≥\s*5,000", "CI >=5,000 subjects"),
            (r"≥\s*2,500", "CI >=2,500 targets"),
            (r"250\s*req/s", "CI 250 req/s"),
            (r"1,250\s*events/s", "CI 1,250 audit events/s"),
            (r"batch[\s*]*500|500\s*events", "CI 500 events per batch"),
            (r"2\.5", "CI 2.5 audit POST/s"),
            (r"247\.5", "CI interactive 247.5 req/s"),
            (r"30\s*秒", "CI 30 s warmup"),
            (r"120\s*秒", "CI 120 s duration"),
            (r"1\s*轮", "CI 1 round"),
            (r"2\s*GiB", "CI Postgres <= 2 GiB"),
            (r"0\.5\s*GiB", "CI temp <= 0.5 GiB"),
            (r"2\.5\s*GiB", "CI derived total <= 2.5 GiB"),
            (r"1,237\.5\s*events/s", "CI audit throughput floor 1,237.5 events/s"),
            (r"99\.9%", "CI success rate threshold"),
            (r"75\s*/\s*75\s*/\s*37\.5\s*/\s*25\s*/\s*25\s*/\s*10\s*req/s", "CI derived endpoint rates 75/75/37.5/25/25/10"),
        ]:
            require_regex(failures, rel, ci, pattern, label)
        for stale_pattern in (r"200,000", r"20\s*万"):
            if re.search(stale_pattern, ci):
                fail(failures, f"{rel}: CI scale profile must not use stale 200,000-device scale")
        if re.search(r"74\.25|37\.125|24\.75|9\.9\s*req/s", ci):
            fail(failures, f"{rel}: CI derived endpoint rates must be 75/75/37.5/25/25/10 req/s")

    pr = section_body(text, r"^2\.3\s+PR CI 轻量 smoke")
    if pr is not None:
        for pattern, label in [
            (r"1,000\s*设备", "PR 1,000 devices"),
            (r"50\s*req/s", "PR 50 req/s"),
            (r"15\s*秒", "PR 15 s duration"),
            (r"5\s*秒", "PR 5 s warmup"),
            (r"50\s*events", "PR 50 events per batch"),
        ]:
            require_regex(failures, rel, pr, pattern, label)
    else:
        fail(failures, f"{rel}: missing PR CI smoke subsection")

    method = section_body(text, r"测量方法")
    if method is not None:
        for pattern, label in [
            (r"p95", "p95 percentile"),
            (r"p99", "p99 percentile"),
            (r"nearest-rank", "nearest-rank percentile method"),
            (r"accepted", "accepted receipt count"),
            (r"duplicates", "duplicates check"),
            (r"rejected", "rejected check"),
            (r"If-None-Match", "If-None-Match measurement"),
            (r"ETag", "ETag measurement"),
            (r"sshca-loadtest/evidence", "evidence path in measurement method"),
            (r"解析后的本地证据目录|本地证据", "resolved local evidence directory in measurement method"),
            (r"SHA-256", "evidence SHA-256 in measurement method"),
            (r"不使用\s*\**NAS\**", "no NAS in evidence output"),
        ]:
            require_regex(failures, rel, method, pattern, label)

    thresholds = find_table(text, ("类别", "指标", "通过阈值"))
    if thresholds is None:
        fail(failures, f"{rel}: missing pass/fail threshold table")
    else:
        specs = [
            (r"^错误$", [r"5xx", r"0"], "unexpected 5xx = 0"),
            (r"合法成功率", [r"99\.9%"], "success rate >= 99.9%"),
            (
                r"交互延迟",
                [r"p95\s*≤\s*250\s*ms", r"p99\s*≤\s*500\s*ms"],
                "interactive p95/p99",
            ),
            (
                r"审计延迟",
                [r"p95\s*≤\s*500\s*ms", r"p99\s*≤\s*1,000\s*ms"],
                "audit p95/p99",
            ),
            (
                r"吞吐",
                [
                    r"99%",
                    r"247\.5\s*req/s",
                    r"1,237\.5\s*events/s",
                    r"495\s*req/s",
                    r"2,475\s*events/s",
                    r"990\s*req/s",
                    r"4,950\s*events/s",
                ],
                "per-stage throughput floors",
            ),
            (
                r"审计完整性",
                [r"0\s*丢失", r"0\s*重复", r"0\s*意外拒绝", r"accepted", r"batch_hash"],
                "audit zero loss/duplicate/reject and chain verification",
            ),
            (
                r"304 正确性",
                [r"304", r"200", r"100%", r"If-None-Match", r"pending"],
                "ETag/304 correctness",
            ),
            (
                r"资源预算",
                [
                    r"RSS",
                    r"CPU",
                    r"§1\.2",
                    r"3\.5\s*GiB",
                    r"9\.0\s*GiB",
                    r"6\s*GiB",
                    r"1\s*GiB",
                    r"7\s*GiB",
                    r"2\s*GiB",
                    r"0\.5\s*GiB",
                    r"2\.5\s*GiB",
                    r"OOM",
                    r"重启",
                ],
                "resource and storage budget",
            ),
            (
                r"稳定性/清理",
                [r"3\s*轮", r"1\s*轮", r"清理"],
                "stability/cleanup",
            ),
        ]
        for row_pattern, value_patterns, label in specs:
            row = find_row(thresholds, row_pattern)
            if row is None:
                fail(failures, f"{rel}: threshold table missing row {label}")
                continue
            row_text = " ".join(row)
            for value_pattern in value_patterns:
                if not re.search(value_pattern, row_text):
                    fail(failures, f"{rel}: threshold row {label} missing {value_pattern!r}")

    threshold_section = section_body(text, r"通过 / 失败阈值")
    if threshold_section is not None:
        require_regex(
            failures,
            rel,
            threshold_section,
            r"不得因[^\n]{0,40}ZFS[^\n]{0,20}放宽|不得因此放宽",
            "no ZFS threshold relaxation rule",
        )
        require_regex(
            failures,
            rel,
            threshold_section,
            r"用户批准[^\n]{0,80}docs-only|docs-only[^\n]{0,80}用户批准",
            "threshold revision requires user-approved docs-only revision",
        )
        require_regex(failures, rel, threshold_section, r"旧值/新值|旧值[^\n]{0,20}新值", "record old/new threshold values")
        require_regex(failures, rel, threshold_section, r"不得[^\n]{0,30}静默放宽", "forbid silent relaxation")

    # Stage report fields, key metrics, escalation triggers and approval rule.
    report = section_body(text, r"阶段报告")
    if report is None:
        fail(failures, f"{rel}: missing stage report/escalation rules section")
    else:
        for pattern, label in [
            (r"≥\s*2\s*个?针对性修复轮次", "escalation trigger: >=2 targeted fix rounds"),
            (r"仍\s*FAIL", "escalation trigger: still FAIL"),
            (r"连续[\s\S]{0,8}3\s*次阶段运行", "escalation trigger: 3 consecutive stage runs"),
            (r"<\s*5\s*%", "escalation trigger: <5% improvement"),
            (r"无改善|no improvement", "escalation trigger: no improvement"),
            (r"环境硬约束", "escalation trigger: environment hard constraint"),
            (r"无合理优化空间", "escalation trigger: no reasonable code optimization left"),
            (r"合法成功率", "key metric: success rate"),
            (r"合法 HTTP 吞吐", "key metric: legal HTTP throughput"),
            (r"审计事件吞吐", "key metric: audit event throughput"),
            (r"交互\s*p95\s*/\s*p99", "key metric: interactive p95/p99"),
            (r"审计\s*p95\s*/\s*p99", "key metric: audit p95/p99"),
            (r"非预期\s*5xx", "key metric: unexpected 5xx"),
            (r"错误分类", "key metric: error classes"),
            (r"审计丢失\s*/\s*重复\s*/\s*拒绝", "key metric: audit loss/dup/reject"),
            (r"数据\+WAL", "key metric: Postgres data+WAL peak"),
            (r"临时文件", "key metric: temp peak"),
            (r"本地总峰值", "key metric: local total peak"),
            (r"CPU\s*/\s*RSS", "key metric: component CPU/RSS peaks"),
            (r"清理结果", "key metric: cleanup result"),
            (r"commit SHA", "report field: commit SHA"),
            (r"contract tag", "report field: contract tag"),
            (r"环境", "report field: environment"),
            (r"hypervisor|虚拟化", "report field: VM hypervisor/virtualization"),
            (r"解析后的本地路径", "report field: resolved local path"),
            (r"可用空间", "report field: free space"),
            (r"IO", "report field: IO probe"),
            (r"偏差", "report field: environment deviation"),
            (r"绝对差距", "report field: absolute gaps"),
            (r"相对差距", "report field: relative gaps"),
            (r"证据路径", "report field: evidence paths"),
            (r"SHA-256", "report field: per-round SHA-256"),
            (r"已尝试修复", "report field: attempted fixes"),
            (r"每轮效果", "report field: per-round effect"),
            (r"根因归因", "report field: root cause attribution"),
            (r"调整建议", "report field: adjustment proposal"),
            (r"旧值", "report field: old value"),
            (r"新值", "report field: proposed new value"),
            (r"数据依据", "report field: data basis"),
            (r"替代方案", "report field: alternatives"),
            (r"结论", "report field: conclusion"),
            (r"不得自行下调阈值", "implementers must not self-lower thresholds"),
            (r"用户批准", "metrics change requires user approval"),
            (r"docs-only", "metrics change requires docs-only contract revision"),
        ]:
            require_regex(failures, rel, report, pattern, label)
        if re.search(r"(?:允许|可以)自行(?:下调|放宽)", report):
            fail(failures, f"{rel}: stage report rules must not allow implementers to lower thresholds")

    rerun = section_body(text, r"复跑触发条件")
    if rerun is None:
        fail(failures, f"{rel}: missing rerun trigger section")
    else:
        for pattern, label in [
            (r"CI\s*规模\s*profile", "rerun at least CI scale profile"),
            (r"50,000", "rerun CI 50,000 scale"),
            (r"250\s*req/s", "rerun CI 250 req/s"),
            (r"1,250\s*events/s", "rerun CI 1,250 events/s"),
            (r"S2", "rerun current target S2"),
            (r"1,000\s*req/s", "S2 1,000 req/s"),
            (r"5,000\s*events/s", "S2 5,000 events/s"),
            (r"3\s*轮", "S2 3 rounds"),
            (r"非阻断", "S4 non-blocking stretch"),
            (r"sshca-loadtest/evidence", "evidence archive path"),
            (r"解析后的本地证据目录|本地证据", "resolved local evidence directory"),
            (r"不使用\s*\**NAS\**", "no NAS"),
            (r"用户批准", "changes require user approval"),
            (r"docs-only", "changes require docs-only contract revision"),
        ]:
            require_regex(failures, rel, rerun, pattern, label)


def check_release_doc(text: str, failures: list[str]) -> None:
    rel = "docs/release-and-deployment.md"
    for pattern, label in [
        (r"版本术语与发布基线", "version terminology section"),
        (r"发布、升级/回滚与验收门禁", "release/upgrade/rollback section"),
        (r"契约发布", "contract release subsection"),
        (r"部署、升级与回滚", "deploy/upgrade/rollback subsection"),
        (r"CI 与人工验收门禁", "CI/manual acceptance subsection"),
    ]:
        if not has_heading(text, pattern):
            fail(failures, f"{rel}: missing section heading: {label}")

    contract_release = section_body(text, r"契约发布")
    if contract_release is not None:
        require_regex(
            failures,
            rel,
            contract_release,
            r"合并后[\s\S]*annotated tag[\s\S]*contract-v1\.5\.3",
            "post-merge annotated tag creation",
        )
        require_regex(
            failures,
            rel,
            contract_release,
            r"不得[^。\n]*(?:未合并|功能分支)",
            "forbid tagging unmerged/feature branch",
        )
        require_regex(failures, rel, contract_release, r"SHA-256", "wire SHA-256 baseline check")
        for stale_tag in STALE_DOCS_TAGS:
            if stale_tag in contract_release:
                fail(failures, f"{rel}: contract release steps must not reference stale {stale_tag}")

    deploy = section_body(text, r"部署、升级与回滚")
    if deploy is not None:
        for pattern, label in [
            (r"零起点部署", "zero-start deployment"),
            (r"升级", "upgrade semantics"),
            (r"回滚", "rollback semantics"),
            (r"不使用\s*\**NAS\**", "no NAS rule"),
            (r"sshca-loadtest", "local sshca-loadtest evidence/data path"),
            (r"legacy[^\n]{0,40}/data|/data[^\n]{0,40}ZFS", "legacy /data ZFS compatibility"),
            (r"不得使用[^\n]{0,30}/var/tmp", "forbid /var/tmp"),
        ]:
            require_regex(failures, rel, deploy, pattern, label)

    gates = section_body(text, r"CI 与人工验收门禁")
    if gates is not None:
        for pattern, label in [
            (r"Windows x64/arm64", "Windows CI gate"),
            (r"macOS", "macOS deferred gate"),
            (r"真实目标机 sshd", "real target sshd manual gate"),
            (r"BreakGlass 离线激活", "BreakGlass offline activation gate"),
            (r"人工验收", "manual acceptance gate"),
            (r"50,000", "staged CI/S2 50,000 scale"),
            (r"S2", "current acceptance target S2"),
            (r"非阻断", "S4 non-blocking stretch"),
            (r"2\.5\s*GiB", "CI derived total <= 2.5 GiB"),
            (r"0\.5\s*GiB", "PR smoke local peak <= 0.5 GiB"),
            (r"不使用\s*\**NAS\**", "no NAS for evidence"),
            (r"sshca-loadtest", "local evidence directory"),
        ]:
            require_regex(failures, rel, gates, pattern, label)


def check_emergency_ca_wording(root: Path, failures: list[str]) -> None:
    qualifier = re.compile(r"非契约版本号|不是契约版本号|not a contract version", re.IGNORECASE)
    for path in sorted(root.rglob("*.md")):
        if ".git" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "Emergency CA" in line and re.search(r"(?<![A-Za-z0-9_.])v1\.1(?![0-9])", line):
                if not qualifier.search(line):
                    fail(
                        failures,
                        f"{rel}:{line_no}: Emergency CA v1.1 wording must state it is not a contract version",
                    )


def check_zero_to_deploy_doc(text: str, failures: list[str]) -> None:
    rel = "docs/zero-to-deploy.md"
    for pattern, label in [
        (r"前置", "prerequisites section"),
        (r"版本.*组件.*边界|版本与基线", "version/component boundary section"),
        (r"构建", "build section"),
        (r"配置.*(?:秘密|secrets)|秘密.*配置", "secrets/configuration section"),
        (r"零起点|部署步骤", "zero-to-deploy stack section"),
        (r"Linux", "Linux client section"),
        (r"Windows", "Windows client section"),
        (r"注册|enroll", "enrollment section"),
        (r"升级", "upgrade section"),
        (r"回滚", "rollback section"),
        (r"排障|清理", "troubleshooting/cleanup section"),
        (r"已知缺口|验收记录", "known gaps/evidence section"),
    ]:
        if not has_heading(text, pattern):
            fail(failures, f"{rel}: missing zero-to-deploy section heading: {label}")

    # Independent cross-component references must be full URLs / cross-repo refs.
    for url_part in [
        "https://github.com/wuyuzaddd/ssh-cert-authority/blob/main/deploy/compose/README.md",
        "https://github.com/wuyuzaddd/ssh-ca-linux/blob/main/docs/systemd.md",
        "https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode.md",
        "https://github.com/wuyuzaddd/bwssh/blob/master/docs/ca-mode-deployment.md",
    ]:
        if url_part not in text:
            fail(failures, f"{rel}: missing component documentation URL {url_part!r}")

    for ident in (
        "contract-v1.5.3",
        "contract-v1.5.0",
        "v1.0.0",
        "Postgres",
        "WAL",
        "NAS",
        "ca-admin enrollment-token issue",
        "compose-smoke.sh",
        "upgrade-rollback-smoke.sh",
        "Bitwarden",
        "macOS",
        "ssh-ca-daemon",
        "ssh-ca-trust-helper",
        "systemd-tmpfiles",
        "down -v",
        "T151",
        "T154",
        "T156",
        "BreakGlass",
        "真实目标机 sshd",
        "KMS/HSM",
        "ca-dev-init",
        "ca-init",
        "token-hmac-secret",
        "ca-admin key add",
        "ca-admin key deprecate",
        "ca-admin key revoke",
        "grace_period_ends_at",
        "ErrCAKeyGraceActive",
        "UPDATE ca_keys SET grace_period_ends_at",
        "--emergency",
        "TrustedUserCAKeys",
        "RevokedKeys",
        "/usr/lib/tmpfiles.d/ssh-ca.conf",
        "/usr/lib/sysusers.d/ssh-ca.conf",
        "systemd-sysusers",
        "sudo id ssh-ca",
        "/etc/pam.d/ssh-ca",
        "/run/secrets",
        "/usr/share/doc/ssh-ca/config.example.json",
        "/usr/share/doc/ssh-ca/ssh-ca.env.example",
        "previous-schema fixture",
        "ssh-ca_1.0.0_amd64.deb",
    ):
        require_identifier(failures, rel, text, ident)
    if "<project>" in text or "/etc/ssh-ca/..." in text or "<new-version>" in text:
        fail(failures, f"{rel}: document must not contain literal placeholder commands")
    require_regex(failures, rel, text, r"独立[^\n]*(?:隔离|全新|不验证|不会验证)", "isolated smoke / live-stack boundary")
    require_regex(failures, rel, text, r"setuid/setgid", "deb setuid/setgid verification")
    require_regex(failures, rel, text, r"run_macos", "manual macOS CI trigger")
    require_regex(failures, rel, text, r"platform=all\|macos", "release workflow macOS trigger")

    require_regex(failures, rel, text, r"mock[^\n]*(?:仅用于开发|开发/验收|不是生产|非生产)", "mock dev-only boundary")
    require_regex(failures, rel, text, r"VMware|16\s*(?:逻辑|x86_64).*vCPU|16\s*vCPU", "VMware VM reference environment boundary")
    require_regex(failures, rel, text, r"ext4", "local ext4 reference storage boundary")
    require_regex(failures, rel, text, r"4a[^\n]*完整路径", "4a complete production contraction path")
    require_regex(failures, rel, text, r"4a[^\n]*不要再执行 4b/4c", "after 4a do not run 4b/4c")
    require_regex(failures, rel, text, r"4b\s*->\s*4c\s*替代\s*4a", "4b->4c replaces 4a")
    require_regex(failures, rel, text, r"4c[^\n]*仅在 4b fixture 后执行", "4c only after 4b fixture")
    require_regex(failures, rel, text, r"性能[^\n]*(?:未达到|NOT met|尚未完成|不声称)", "performance baseline not met / honest status")
    require_regex(failures, rel, text, r"S2[\s\S]{0,220}(?:尚未完成|未完成|not yet)", "current target S2 stage acceptance pending")
    require_regex(failures, rel, text, r"阶段报告[^\n]{0,60}(?:待|pending|尚未)|不声称[^\n]{0,20}容量[^\n]{0,10}性能", "stage report pending / no false capacity claim")
    require_regex(failures, rel, text, r"真实目标机\s*sshd[^\n]*(?:未执行|not executed)", "manual target-sshd gate not executed")
    require_regex(failures, rel, text, r"BreakGlass[^\n]*(?:未执行|not executed)", "manual BreakGlass gate not executed")
    require_regex(failures, rel, text, r"KMS/HSM[^\n]*(?:operator|运营|后续|follow-up)", "production KMS/HSM auto-swap follow-up")
    require_regex(failures, rel, text, r"macOS[^\n]*(?:deferred|延后|manual|手动)", "macOS deferred/manual")
    require_regex(failures, rel, text, r"(?:不声称|not claimed)[^\n]*(?:自动回滚|automatic rollback)", "no automatic rollback claim")


FORBIDDEN_SCOPE_NAMES = {
    "Dockerfile",
    "compose.yaml",
    "compose.yml",
    "installer",
    "systemd",
    "deploy",
    "packaging",
    "cmd",
}
FORBIDDEN_SCOPE_SUFFIXES = (
    ".service",
    ".socket",
    ".timer",
    ".path",
    ".iss",
    ".deb",
    ".rpm",
    ".msi",
    ".dmg",
    ".exe",
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".jks",
)


GENERATED_SCOPE_DIRS = {
    ".git",
    "__pycache__",
    ".generated",
    ".venv",
    ".pytest_cache",
    ".mypy_cache",
}
GENERATED_SCOPE_SUFFIXES = (".pyc", ".pyo")


def check_repo_scope(root: Path, failures: list[str]) -> None:
    """The contract repository is docs/schema/models only, never deployable code.

    Existing allowed areas are api/, schemas/, models/go/ (frozen wire models),
    docs/, specs/, scripts/ (doc/validation helpers only) and root metadata.
    Ignored/generated Python caches and binary artifacts (for example a .pyc
    produced by agent-test.sh) are skipped so their embedded fixture literals
    do not masquerade as repository key material.
    """
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_path = path.relative_to(root)
        rel_parts = rel_path.parts
        if any(part in GENERATED_SCOPE_DIRS for part in rel_parts[:-1]):
            continue
        if path.suffix.lower() in GENERATED_SCOPE_SUFFIXES:
            continue
        rel = rel_path.as_posix()
        if path.name in FORBIDDEN_SCOPE_NAMES or rel.split("/", 1)[0] in FORBIDDEN_SCOPE_NAMES:
            fail(failures, f"contract repository must contain no deployable code/assets: {rel}")
            continue
        if path.name.startswith("Dockerfile"):
            fail(failures, f"contract repository must contain no deployable code/assets: {rel}")
            continue
        if path.name.lower().endswith(FORBIDDEN_SCOPE_SUFFIXES):
            fail(failures, f"contract repository must contain no deployable code/assets: {rel}")
            continue
        if path.suffix.lower() in (".key", ".pem", ".p12", ".pfx"):
            fail(failures, f"contract repository must contain no deployable code/assets: {rel}")
            continue
        # Private key material is never allowed anywhere in the contract repo.
        try:
            if path.stat().st_size <= 1024 * 1024:
                raw = path.read_bytes()
                # Binary artifacts (compiled files, archives, local build output)
                # are not tracked documentation/source; do not regex-scan them.
                if b"\x00" in raw:
                    continue
                data = raw.decode("utf-8", errors="ignore")
                if re.search(
                    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----\s*\n[A-Za-z0-9+/=]{16,}",
                    data,
                ):
                    fail(failures, f"contract repository must contain no private key material: {rel}")
        except OSError:
            continue


def check_stale_version_references(root: Path, failures: list[str]) -> None:
    """Active docs must point at the current docs-only tag, not stale baselines."""
    for rel in ACTIVE_VERSION_DOCS:
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for stale_tag in STALE_DOCS_TAGS:
            if stale_tag in text:
                fail(
                    failures,
                    f"{rel}: stale baseline reference {stale_tag}; "
                    f"current docs-only tag is {CURRENT_DOCS_TAG}",
                )


def validate(root: Path = ROOT) -> list[str]:
    failures: list[str] = []
    texts: dict[str, str | None] = {}

    for rel in REQUIRED_DOCS:
        texts[rel] = read_text(root, rel, failures)
        if texts[rel]:
            validate_tables(rel, texts[rel], failures)

    contract_text = texts.get("docs/CONTRACT-VERSION.md")
    if contract_text:
        check_canonical_baseline(contract_text, failures)

    for rel in BASELINE_LINK_DOCS:
        if rel not in texts:
            texts[rel] = read_text(root, rel, failures)
        require_link(
            failures,
            rel,
            texts.get(rel),
            "CONTRACT-VERSION.md#1-当前冻结版本",
        )

    audit_text = texts.get("docs/audit-chain-and-export.md")
    if audit_text:
        check_audit_doc(audit_text, failures)
    security_text = texts.get("docs/security-baseline.md")
    if security_text:
        check_security_doc(security_text, failures)
    performance_text = texts.get("docs/performance-baseline.md")
    if performance_text:
        check_performance_doc(performance_text, failures)
    release_text = texts.get("docs/release-and-deployment.md")
    if release_text:
        check_release_doc(release_text, failures)
    zero_text = texts.get("docs/zero-to-deploy.md")
    if zero_text:
        check_zero_to_deploy_doc(zero_text, failures)

    for rel, targets in INDEX_LINKS.items():
        text = texts.get(rel)
        if text is None:
            text = read_text(root, rel, failures)
        for target in targets:
            require_link(failures, rel, text, target)

    failures.extend(check_wire_baseline(root))
    check_stale_version_references(root, failures)
    check_emergency_ca_wording(root, failures)
    check_repo_scope(root, failures)
    return failures


def main() -> int:
    failures = validate(ROOT)
    if failures:
        print("FAILED", file=sys.stderr)
        for message in failures:
            print(f"  {message}", file=sys.stderr)
        return 1
    print(f"PASS  docs-only {CURRENT_DOCS_TAG} staged baseline, wire SHA-256 manifest and normative docs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
