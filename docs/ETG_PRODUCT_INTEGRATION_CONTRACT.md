# ETG Product Integration Contract

**Status: architecture contract for future product integrations.** This document does not claim that every ETG product already implements these endpoints.

## Purpose

ETG products must be independently usable and securely interoperable. New integrations should follow a common contract rather than creating private, undocumented shortcuts between apps.

## Contract rules

1. Version every public integration. Use /api/v1/ for new stable external contracts. Existing routes remain compatible until an approved deprecation.
2. The product that owns a record is authoritative for validation, permissions, state transitions and audit. Other products must not write directly to another product's tables.
3. Authenticate every non-public request. Authorize actor, role, division, object ownership and action server-side. A caller-supplied user ID is never proof of ownership.
4. Return only necessary fields. Never expose passwords, OTPs, payment secrets, full payout destinations or private customer contacts to general integrations.
5. New endpoints should use a documented response envelope and include a request correlation ID.
6. Consequential operations require idempotency keys and persisted outcomes.
7. State-changing actions must enforce current state and authorization within a database transaction.
8. AI may prepare a draft. The customer or authorized staff member must explicitly confirm consequential actions through the owning product.
9. Audit actor, product, action, outcome, request ID and timestamp. Avoid logging credentials, raw payment payloads or unnecessary personal content.
10. Define timeouts, bounded retries, duplicate handling and safe failure behavior. Never retry money movement when provider outcome is unknown.
11. External AI processing requires current, revocable user consent and approved provider configuration.
12. APIs must support mobile-first clients, reasonable payload sizes, pagination, localization and graceful low-bandwidth behavior.

## Standard response shape

For new versioned endpoints, use this conceptual shape:

- Success: {" + '"ok": true, "data": {...}, "request_id": "..."' + "}
- Error: {" + '"ok": false, "error": {"code": "...", "message": "..."}, "request_id": "..."' + "}

Do not retrofit existing endpoints in a breaking way. Add adapters or new versioned routes where compatibility requires it.

## Integration lifecycle

- Register the product owner and accountable division.
- Publish a machine-readable schema and documented permissions.
- Threat-model the data and actions exchanged.
- Implement product-side authorization and audit.
- Add contract tests for success, denial, ownership, malformed input, replay and concurrency.
- Verify mobile and low-bandwidth behavior.
- Release behind a feature flag where appropriate.
- Monitor errors, latency, abuse and privacy signals.
- Deprecate old contracts only after consumer migration and approval.

## AI-agent boundary

The ETG Agent Gateway is a broker, not a superuser. It may call only registered capabilities. Each product API must independently enforce its own rules. The current gateway enables only read-only public catalogue search. This document does not enable orders, payments, payouts, refunds, staff actions or autonomous purchasing.


## Shared product integration registry

The repository now has a shared registry in `integrations/product_registry.py`. It reuses the ETG service catalogue as the source of product identity and maturity, and separately allowlists callable capabilities. The first registered capability is the read-only public Enock Shopping catalogue search used by the Agent Gateway. Products with no registered capability remain visible with an empty capability list; they are not represented as API-ready.

The Agent Gateway imports its capability allowlist from this shared registry. This prevents the gateway and product directory from silently maintaining different capability lists. The registry is a code-level allowlist, not yet a public developer portal, credential issuer, webhook manager or complete service-to-service integration platform. Product owners and API permissions still require their own authoritative approval and enforcement.


## Group Owner integration registry view

A read-only Group Owner page is available at `/business-os/integration-registry/`. It combines the 15-product service catalogue, current active product-owner appointments and the explicit callable-capability allowlist. Only the Group Owner can view it. Products without registered capabilities are shown as having no callable integration. The page does not issue credentials, alter permissions, activate providers or approve production integrations. The ETG dashboard exposes a Group Owner-only shortcut. Automated access and read-only behavior tests are included.
