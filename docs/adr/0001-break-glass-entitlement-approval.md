# ADR 0001: BreakGlass Entitlement Approval Covers Cache Renewal

- **Status**: Accepted
- **Date**: 2026-12-16
- **Ticket**: [wuyuzaddd/ssh-ca-center#145](https://github.com/wuyuzaddd/ssh-ca-center/issues/145) (S12 contract v1.5.0)

## Context

BreakGlass uses a pre-issued, time-bounded cache certificate bound to a dedicated
emergency key stored in the OS keystore/TPM. While the CA is online the client
renews the cache certificate every 6 hours and re-authenticates locally every
24 hours; offline activation requires local re-authentication, a reason and
explicit confirmation.

The open design question was whether each initial issuance and 6-hour renewal
needs a fresh human approval, or whether a single time-bounded emergency
entitlement approved by an administrator can cover them. A per-renewal approval
ties availability to human responsiveness during an incident and creates
approval fatigue, while a permanent flag would remove time bounds and
revocation pressure.

## Decision

Adopt a human-approved, time-bounded `BreakGlassEntitlement`:

- A valid entitlement plus an online CA and policy `break_glass_allowed=true`
  authorizes the initial cache certificate issuance and 6-hour renewals without
  per-renewal human approval. `required_approvals` does not block cache
  certificates.
- The entitlement binds one Subject, 1–5 unique Target UUIDs, a per-certificate
  `ttl_seconds` cap (300–604800), and an approval window with
  `not_before < not_after` and `not_after - not_before <= 15 days (1296000s)`.
  It records `approved_by`, `reason`, timestamps and revocation fields.
- `status` is derived on every read/response/replay: revoked_at non-null =>
  `REVOKED` (priority over expiry); otherwise `SCHEDULED` / `ACTIVE` /
  `EXPIRED` from the current time and window.
- Revocation adds unexpired cache certificate serials to the KRL; expiry stops
  renewal and existing certificates naturally expire at `not_after`. Certificate
  `not_after <= entitlement.not_after` and the client/policy TTL cap still
  apply.
- The client still performs local re-authentication every 24 hours and offline
  activation always requires local re-authentication, a reason and explicit
  confirmation, recorded as a single `BREAK_GLASS_ACTIVATION` audit event.
- Management is exposed through minimal create/get/revoke APIs with
  administrator authentication and idempotency. Entitlement management is not a
  new v1.5 `AuditEvent` type; the CA records internal management audit.

## Alternatives considered

1. **Human approval on every cache issuance and 6-hour renewal** — rejected.
   It introduces approval latency during incidents, increases approval fatigue,
   and does not materially improve security once the target list, window and TTL
   are already bounded.
2. **Permanent/global BreakGlass flag** — rejected. It removes the expiry and
   revocation pressure that bounds emergency exposure.
3. **Emergency CA as the primary mechanism** — deferred. It is an optional product v1.1 milestone (not a contract version)
   follow-up requiring a separate contract/tag; v1/v1.5 provides no Emergency
   CA endpoints.

## Consequences

- Emergency exposure is bounded by the entitlement window (≤15 days), target
  list (1–5), certificate TTL cap (≤7 days) and 24-hour local re-authentication.
- CA must implement entitlement persistence, idempotency, status derivation,
  policy checks, KRL revocation linkage and internal management audit.
- Clients must implement the emergency key cache, 6-hour renewal via
  `POST /v1/certificates`, 24-hour re-authentication, offline activation UI and
  batch audit upload, and must stop emitting approval/grant audit events.
- Revocation and expiry behavior are security-critical and must be tested in CA
  and client implementations.
