#!/usr/bin/env python3
"""CI validation for the SSH CA contract.

Checks:
  1. every schema/example is valid JSON;
  2. valid examples satisfy their JSON Schema (including external $refs) and
     explicit semantic checks (entitlement window, activation timing);
  3. invalid examples are rejected by the expected JSON Schema keyword or by
     the corresponding semantic check;
  4. api/openapi.yaml is a valid OpenAPI 3.1 document.

Dependencies (Debian/Ubuntu): python3-jsonschema python3-yaml python3-openapi-spec-validator
"""

from __future__ import annotations

import calendar
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schemas"
EXAMPLES = SCHEMAS / "examples"

MAX_ENTITLEMENT_WINDOW_NS = 1_296_000 * 1_000_000_000  # 15 days
STRICT_UTC_RFC3339NANO = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?Z$"
)

CASES = [
    ("certificate-request.schema.json", "certificate-request.transport-hop.json"),
    ("certificate-request.schema.json", "certificate-request.direct.json"),
    ("certificate-request.schema.json", "certificate-request.break-glass-cache.json"),
    ("audit-event.schema.json", "audit-event.issued.json"),
    ("audit-event.schema.json", "audit-event.routing-denied.json"),
    ("ca-public-key.schema.json", "ca-public-key-bundle.json"),
    ("approval-decision.schema.json", "approval-decision.json"),
    ("certificate-status.schema.json", "certificate-status.issued.json"),
    ("certificate-status.schema.json", "certificate-status.pending.json"),
    ("certificate-status.schema.json", "certificate-status.break-glass.json"),
    ("pending-approval.schema.json", "pending-approval.list.json"),
    ("device-enrollment.schema.json", "device-enrollment.json"),
    ("audit-batch.schema.json", "audit-batch.json"),
    ("audit-batch.schema.json", "audit-batch.break-glass.json"),
    ("local-grant.schema.json", "local-grant.json"),
    ("certificate-request.schema.json", "certificate-request.local-grant.json"),
    ("audit-event.schema.json", "audit-event.local-grant.json"),
    ("audit-event.schema.json", "audit-event.break-glass-activation-succeeded.json"),
    ("audit-event.schema.json", "audit-event.break-glass-activation-failed.json"),
    ("device-lifecycle-event.schema.json", "device-lifecycle-event.json"),
    ("device-lifecycle-event.schema.json#/$defs/DeviceLifecycleEventList", "device-lifecycle-event.list.json"),
    ("device-status.schema.json", "device-status.json"),
    ("break-glass-entitlement.schema.json", "break-glass-entitlement.create.json"),
    ("break-glass-entitlement.schema.json#/$defs/BreakGlassEntitlement", "break-glass-entitlement.json"),
    ("break-glass-entitlement.schema.json#/$defs/BreakGlassEntitlementRevokeRequest", "break-glass-entitlement.revoke.json"),
    ("break-glass-entitlement.schema.json#/$defs/BreakGlassEntitlementRevocationResponse", "break-glass-entitlement.revocation-response.json"),
]

# Each invalid case names the JSON Schema keyword (and optional message
# substring) that must fire, so a case cannot pass for the wrong reason.
# A keyword of None targets a boolean `false` schema (jsonschema reports
# validator=None for that case).
INVALID_CASES = [
    ("certificate-request.schema.json", "invalid/certificate-request.uuid-principal.json", "pattern"),
    ("local-grant.schema.json", "invalid/local-grant.missing-target.json", "required"),
    ("audit-event.schema.json", "invalid/audit-event.routing-denied-approved-at.json", "not"),
    ("audit-event.schema.json", "invalid/audit-event.routing-denied-missing-attempt.json", "required"),
    ("audit-event.schema.json", "invalid/audit-event.auto-sign-without-grant.json", ("required", "Grant_ID")),
    ("audit-event.schema.json", "invalid/audit-event.rejected-grant-approved.json", "const"),
    ("audit-event.schema.json", "invalid/audit-event.rejected-grant-missing-grant-id.json", ("required", "Grant_ID")),
    ("break-glass-entitlement.schema.json", "invalid/break-glass-entitlement.too-many-targets.json", "maxItems"),
    (
        "break-glass-entitlement.schema.json#/$defs/BreakGlassEntitlementRevocationResponse",
        "invalid/break-glass-entitlement.revoked-missing-reason.json",
        "type",
    ),
    (
        "break-glass-entitlement.schema.json#/$defs/BreakGlassEntitlementRevocationResponse",
        "invalid/break-glass-entitlement.revoked-missing-revocation-reason.json",
        ("required", "revocation_reason"),
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-succeeded-not-reauthenticated.json",
        "const",
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-local-grant-reauth.json",
        "not",
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-certificate-serial.json",
        None,
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-field-outside-activation.json",
        "not",
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-origin-outside-activation.json",
        "not",
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-failed-without-failure-reason.json",
        ("required", "Failure_Reason"),
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-failed-reauth-without-method.json",
        ("required", "Reauth_Method"),
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-succeeded-with-failure-reason.json",
        "not",
    ),
    (
        "certificate-status.schema.json",
        "invalid/certificate-status.break-glass-missing-entitlement-id.json",
        ("required", "break_glass_entitlement_id"),
    ),
    (
        "certificate-status.schema.json",
        "invalid/certificate-status.standard-with-entitlement-id.json",
        "not",
    ),
]

# These examples are structurally valid JSON Schema instances but must be
# rejected by CA semantic checks (window ordering, activation timing,
# expiry ordering, target/principal binding). Each case names a substring of
# the expected semantic error so a case cannot pass for the wrong reason.
SEMANTIC_CASES = [
    ("local-grant.schema.json", "invalid/local-grant.expired.json", "expires_at must be after issued_at"),
    (
        "certificate-request.schema.json",
        "invalid/certificate-request.local-grant-wrong-target.json",
        "local_grant.target_uuid must match audit.Target_UUID",
    ),
    (
        "break-glass-entitlement.schema.json",
        "invalid/break-glass-entitlement.window-too-long.json",
        "entitlement window must not exceed 1296000s",
    ),
    (
        "break-glass-entitlement.schema.json",
        "invalid/break-glass-entitlement.window-inverted.json",
        "not_before must be strictly before not_after",
    ),
    (
        "break-glass-entitlement.schema.json",
        "invalid/break-glass-entitlement.window-non-strict-timestamp.json",
        "not_after must be strict UTC RFC3339Nano",
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-event-time-after-recorded.json",
        "EventTime must be <= RecordedAt",
    ),
    (
        "audit-event.schema.json",
        "invalid/audit-event.break-glass-non-strict-timestamp.json",
        "EventTime must be strict UTC RFC3339Nano",
    ),
    (
        "audit-batch.schema.json",
        "invalid/audit-batch.break-glass-recorded-after-sent.json",
        "RecordedAt must be <= batch.sent_at",
    ),
]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def retrieve(uri: str) -> Resource:
    parsed = urlparse(uri)
    path = Path(unquote(parsed.path)) if parsed.scheme == "file" else Path(uri)
    return Resource.from_contents(load(path), default_specification=DRAFT202012)


def make_validator(schema_spec: str, registry: Registry) -> Draft202012Validator:
    schema_name, _, fragment = schema_spec.partition("#")
    schema_path = SCHEMAS / schema_name
    resolver = registry.resolver(base_uri=schema_path.as_uri())
    if fragment:
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$ref": f"{schema_path.as_uri()}#{fragment}",
        }
    else:
        schema = load(schema_path)
    return Draft202012Validator(
        schema,
        registry=registry,
        format_checker=FormatChecker(),
        _resolver=resolver,
    )


def iter_errors_with_context(errors):
    for error in errors:
        yield error
        yield from iter_errors_with_context(error.context)


def parse_utc_rfc3339nano(value, label: str) -> int:
    """Parse a strict UTC RFC3339Nano timestamp into integer nanoseconds."""
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a strict UTC RFC3339Nano string")
    match = STRICT_UTC_RFC3339NANO.match(value)
    if not match:
        raise ValueError(f"{label} must be strict UTC RFC3339Nano (Z suffix, <=9 fractional digits)")
    year, month, day, hour, minute, second = (int(part) for part in match.groups()[:6])
    try:
        dt = datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError(f"{label} is not a valid UTC timestamp: {exc}") from exc
    fractional = match.group(7) or ""
    nanos = int(fractional.ljust(9, "0")) if fractional else 0
    return calendar.timegm(dt.utctimetuple()) * 1_000_000_000 + nanos


def check_entitlement_window(entry: dict) -> list[str]:
    try:
        not_before = parse_utc_rfc3339nano(entry.get("not_before"), "not_before")
        not_after = parse_utc_rfc3339nano(entry.get("not_after"), "not_after")
    except ValueError as exc:
        return [str(exc)]
    errors: list[str] = []
    if not not_before < not_after:
        errors.append("not_before must be strictly before not_after")
    if not_after - not_before > MAX_ENTITLEMENT_WINDOW_NS:
        errors.append("entitlement window must not exceed 1296000s (15 days)")
    return errors


def check_local_grant(grant: dict) -> list[str]:
    try:
        issued_at = parse_utc_rfc3339nano(grant.get("issued_at"), "issued_at")
        expires_at = parse_utc_rfc3339nano(grant.get("expires_at"), "expires_at")
    except ValueError as exc:
        return [str(exc)]
    if not expires_at > issued_at:
        return ["expires_at must be after issued_at"]
    return []


def check_certificate_request_semantics(instance: dict) -> list[str]:
    grant = instance.get("local_grant")
    if not isinstance(grant, dict):
        return []
    errors = check_local_grant(grant)
    audit = instance.get("audit")
    if isinstance(audit, dict) and grant.get("target_uuid") != audit.get("Target_UUID"):
        errors.append("local_grant.target_uuid must match audit.Target_UUID")
    return errors


def check_activation_event(
    event: dict,
    *,
    batch_sent_at_ns: int | None = None,
) -> list[str]:
    if event.get("EventType") != "BREAK_GLASS_ACTIVATION":
        return []
    try:
        event_time = parse_utc_rfc3339nano(event.get("EventTime"), "EventTime")
        recorded_at = parse_utc_rfc3339nano(event.get("RecordedAt"), "RecordedAt")
    except ValueError as exc:
        return [str(exc)]
    errors: list[str] = []
    if event_time > recorded_at:
        errors.append("EventTime must be <= RecordedAt")
    if batch_sent_at_ns is not None and recorded_at > batch_sent_at_ns:
        errors.append("RecordedAt must be <= batch.sent_at")
    return errors


def check_audit_batch(batch: dict) -> list[str]:
    events = batch.get("events")
    if not isinstance(events, list):
        return []
    activation_events = [
        event
        for event in events
        if isinstance(event, dict) and event.get("EventType") == "BREAK_GLASS_ACTIVATION"
    ]
    if not activation_events:
        return []
    try:
        sent_at_ns = parse_utc_rfc3339nano(batch.get("sent_at"), "batch.sent_at")
    except ValueError as exc:
        return [str(exc)]
    errors: list[str] = []
    for event in activation_events:
        errors.extend(check_activation_event(event, batch_sent_at_ns=sent_at_ns))
    return errors


def semantic_errors(schema_spec: str, instance: dict) -> list[str]:
    schema_name = schema_spec.partition("#")[0]
    if not isinstance(instance, dict):
        return []
    if schema_name == "local-grant.schema.json":
        return check_local_grant(instance)
    if schema_name == "certificate-request.schema.json":
        return check_certificate_request_semantics(instance)
    if schema_name == "break-glass-entitlement.schema.json":
        errors: list[str] = []
        if "not_before" in instance or "not_after" in instance:
            errors.extend(check_entitlement_window(instance))
        entitlement = instance.get("entitlement")
        if isinstance(entitlement, dict):
            errors.extend(check_entitlement_window(entitlement))
        return errors
    if schema_name == "audit-event.schema.json":
        return check_activation_event(instance)
    if schema_name == "audit-batch.schema.json":
        return check_audit_batch(instance)
    return []


def main() -> int:
    failures: list[str] = []
    registry = Registry(retrieve=retrieve)

    for schema_path in sorted(SCHEMAS.glob("*.json")):
        try:
            load(schema_path)
        except Exception as exc:
            failures.append(f"{schema_path.name} is not valid JSON: {exc}")

    for schema_spec, example_name in CASES:
        example_path = EXAMPLES / example_name
        example = load(example_path)
        validator = make_validator(schema_spec, registry)
        errors = sorted(validator.iter_errors(example), key=lambda e: list(e.path))
        if errors:
            failures.append(f"{example_name} should be valid but failed:")
            failures.extend(f"  {list(e.path)}: {e.message}" for e in errors[:10])
            continue
        semantic_problems = semantic_errors(schema_spec, example)
        if semantic_problems:
            failures.append(f"{example_name} passed JSON Schema but failed semantic checks:")
            failures.extend(f"  {problem}" for problem in semantic_problems)
        else:
            print(f"PASS  {example_name}")

    for schema_spec, example_name, expected in INVALID_CASES:
        validator = make_validator(schema_spec, registry)
        errors = list(validator.iter_errors(load(EXAMPLES / example_name)))
        if not errors:
            failures.append(f"{example_name} must be rejected but passed validation")
            continue
        if isinstance(expected, tuple):
            keyword, substring = expected
        else:
            keyword, substring = expected, None
        matched = any(
            error.validator == keyword
            and (substring is None or substring in error.message)
            for error in iter_errors_with_context(errors)
        )
        if not matched:
            failures.append(
                f"{example_name} was rejected, but no error matched keyword={keyword!r} "
                f"substring={substring!r}"
            )
        else:
            print(f"PASS  {example_name} rejected as expected ({keyword})")

    for schema_spec, example_name, reason in SEMANTIC_CASES:
        example = load(EXAMPLES / example_name)
        validator = make_validator(schema_spec, registry)
        errors = list(validator.iter_errors(example))
        if errors:
            failures.append(
                f"{example_name} must be schema-valid for semantic rejection test, "
                "but failed schema validation"
            )
            continue
        semantic_problems = semantic_errors(schema_spec, example)
        if not semantic_problems:
            failures.append(
                f"{example_name} must be rejected by semantic validation but passed"
            )
        elif not any(reason in problem for problem in semantic_problems):
            failures.append(
                f"{example_name} was rejected semantically, but no error contained "
                f"{reason!r}: {semantic_problems}"
            )
        else:
            print(f"PASS  {example_name} rejected semantically as expected ({reason})")

    covered_examples = {example_name for _, example_name in CASES}
    covered_examples |= {example_name for _, example_name, _ in INVALID_CASES}
    covered_examples |= {example_name for _, example_name, _ in SEMANTIC_CASES}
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
