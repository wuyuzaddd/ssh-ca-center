#!/usr/bin/env python3
"""CI validation for the SSH CA contract.

Checks:
  1. every schema/example is valid JSON;
  2. valid examples satisfy their JSON Schema (including external $refs);
  3. the invalid UUID-principal example is rejected;
  4. api/openapi.yaml is a valid OpenAPI 3.1 document.

Dependencies (Debian/Ubuntu): python3-jsonschema python3-yaml python3-openapi-spec-validator
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schemas"
EXAMPLES = SCHEMAS / "examples"

CASES = [
    ("certificate-request.schema.json", "certificate-request.transport-hop.json"),
    ("certificate-request.schema.json", "certificate-request.direct.json"),
    ("audit-event.schema.json", "audit-event.issued.json"),
    ("ca-public-key.schema.json", "ca-public-key-bundle.json"),
    ("approval-decision.schema.json", "approval-decision.json"),
    ("certificate-status.schema.json", "certificate-status.issued.json"),
    ("certificate-status.schema.json", "certificate-status.pending.json"),
    ("pending-approval.schema.json", "pending-approval.list.json"),
    ("device-enrollment.schema.json", "device-enrollment.json"),
    ("audit-batch.schema.json", "audit-batch.json"),
]

INVALID_CASES = [
    ("certificate-request.schema.json", "invalid/certificate-request.uuid-principal.json"),
]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def retrieve(uri: str) -> Resource:
    parsed = urlparse(uri)
    path = Path(unquote(parsed.path)) if parsed.scheme == "file" else Path(uri)
    return Resource.from_contents(load(path), default_specification=DRAFT202012)


def make_validator(schema_path: Path, registry: Registry) -> Draft202012Validator:
    resolver = registry.resolver(base_uri=schema_path.as_uri())
    return Draft202012Validator(
        load(schema_path),
        registry=registry,
        format_checker=FormatChecker(),
        _resolver=resolver,
    )


def main() -> int:
    failures: list[str] = []
    registry = Registry(retrieve=retrieve)

    for schema_path in sorted(SCHEMAS.glob("*.json")):
        try:
            load(schema_path)
        except Exception as exc:
            failures.append(f"{schema_path.name} is not valid JSON: {exc}")

    for schema_name, example_name in CASES:
        schema_path = SCHEMAS / schema_name
        example_path = EXAMPLES / example_name
        validator = make_validator(schema_path, registry)
        errors = sorted(validator.iter_errors(load(example_path)), key=lambda e: list(e.path))
        if errors:
            failures.append(f"{example_name} should be valid but failed:")
            failures.extend(f"  {list(e.path)}: {e.message}" for e in errors[:10])
        else:
            print(f"PASS  {example_name}")

    for schema_name, example_name in INVALID_CASES:
        validator = make_validator(SCHEMAS / schema_name, registry)
        errors = list(validator.iter_errors(load(EXAMPLES / example_name)))
        if not errors:
            failures.append(f"{example_name} must be rejected but passed validation")
        else:
            print(f"PASS  {example_name} rejected as expected")

    covered_examples = {example_name for _, example_name in CASES + INVALID_CASES}
    all_examples = {
        str(path.relative_to(EXAMPLES))
        for path in EXAMPLES.rglob("*.json")
    }
    for example_name in sorted(all_examples - covered_examples):
        failures.append(f"{example_name} is not covered by a validation case")

    try:
        from openapi_spec_validator import validate
        from openapi_spec_validator.readers import read_from_filename

        spec_path = (ROOT / "api" / "openapi.yaml").resolve()
        spec, _ = read_from_filename(str(spec_path))
        validate(spec, base_uri=spec_path.as_uri())
        print("PASS  api/openapi.yaml")
    except Exception as exc:  # pragma: no cover - dependency/format failure path
        failures.append(f"OpenAPI validation failed: {exc}")

    if failures:
        print("\nFAILED", file=sys.stderr)
        for line in failures:
            print(line, file=sys.stderr)
        return 1
    print("\nAll contract checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
