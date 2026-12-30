# ETG Integration Request and Approval Workflow

**Status: governance design; no new integration is enabled by an approval record.**

## Purpose

Provide a controlled path for product teams to request product-to-product, AI-agent, social, messaging, commerce, logistics and payment integrations without bypassing the owning product's authorization or ETG's security controls.

## Roles and authority

- **Product owner:** may prepare and submit a request only for a product with a current Group Owner appointment. The owner is accountable for the product's data and API contract.
- **Technical/security reviewer:** assesses architecture, data classification, authentication, authorization, threat model, rate limits, audit, failure behavior and test evidence within delegated scope.
- **Finance/compliance reviewer:** reviews integrations involving money, payroll, lending, customer identity, regulated activity or financial records.
- **Group Owner:** retains final ETG approval, rejection and revocation authority. No reviewer or product owner can approve their own request.
- **System:** enforces permissions and state transitions server-side. A submitted form or client-supplied role is never proof of authority.

## Request information

Every request should capture:
1. Owning product and appointed product owner.
2. Capability name, business purpose and intended users.
3. Provider/system identity and official documentation reference.
4. Data classification and exact fields exchanged.
5. Requested scopes and read/write actions.
6. Authentication and credential storage design.
7. Product-side authorization and object-ownership checks.
8. Idempotency, replay protection, concurrency and transaction behavior.
9. Audit fields, retention period and privacy/consent basis.
10. Rate limits, timeouts, retry rules and unknown-outcome handling.
11. Threat model, test evidence, sandbox results and rollback plan.
12. Whether the integration could affect money, identity, staff access or customer rights.

Do not store provider passwords, API secrets, private keys, OTPs or full payout destinations in the request. Store only secret-manager reference names where necessary. Documentation URLs are references only; the system must never fetch or execute arbitrary user-supplied URLs.

## State machine

- **Draft:** editable by its creator.
- **Submitted:** locked for initial triage.
- **In review:** assigned reviewers assess evidence.
- **Changes requested:** returned to the product owner with recorded reasons.
- **Recommended:** required reviewers have completed their assessments; this is not permission to activate.
- **Approved:** Group Owner has approved the proposal subject to explicit conditions.
- **Rejected:** Group Owner has rejected the proposal.
- **Withdrawn:** creator or Group Owner withdraws it before activation.
- **Revoked:** Group Owner disables a previously approved integration after an incident, policy change or loss of assurance.

All transitions must be validated in a transaction. Every transition appends an audit event with actor, prior state, new state, reason, request ID and timestamp. Existing events must not be edited or deleted through application interfaces.

## Separation of duties

- Request creator cannot perform the final review or approve the same request.
- A reviewer cannot approve their own request.
- Group Owner final approval is mandatory, including for low-risk integrations.
- Finance and compliance review is mandatory when the integration handles payments, payouts, payroll, lending, financial records or regulated identity data.
- Security review is mandatory for external providers, inbound webhooks, AI tools, write scopes and sensitive data.
- Changes to scope, data fields, provider, endpoint contract or credential model require a new review or a formal re-approval.

## Approval is not activation

Approval records governance intent only. It must not:
- add a capability to `REGISTERED_CAPABILITIES`;
- enable a provider connection;
- issue or expose credentials;
- allow a new endpoint or webhook;
- perform external requests;
- initiate payments, payouts, refunds, payroll or purchases.

Activation is a separate release step requiring product-owner sign-off, security evidence, contract tests, sandbox verification, feature-flag configuration, monitoring and rollback readiness. The allowlist remains code-controlled and must be changed through reviewed code and CI.

## Release acceptance checklist

- [ ] Product owner appointment is active.
- [ ] API contract and data map are versioned.
- [ ] Product-side authentication and object-level authorization are tested.
- [ ] Least-privilege scopes are documented.
- [ ] Threat model and privacy/consent review are complete.
- [ ] Idempotency, replay, concurrency and unknown-outcome tests pass.
- [ ] Audit and retention behavior are verified.
- [ ] Sandbox tests pass using non-production credentials.
- [ ] Failure, timeout, rollback and incident response are documented.
- [ ] Group Owner approval and conditions are recorded.
- [ ] Separate code review and CI pass before capability activation.

## Current boundary

The current callable registry still contains only the read-only public Enock Shopping catalogue search. No payment, payout, payroll, refund, staff administration or external social/messaging integration is enabled by this document. No production migration, deployment or provider activation is authorized.


## Implemented validation foundation — 2026-12-30

- Added `integrations/request_policy.py` to validate bounded request metadata against the registered ETG product list, capability naming rules, data classifications, requested scopes and known risk flags.
- Only HTTPS documentation references are accepted; they are stored as references and never fetched. Unknown fields (including arbitrary secret fields) are rejected. Request metadata does not accept provider credentials, tokens, OTPs or full payout destinations.
- The policy derives mandatory security and finance/compliance review flags for sensitive risk categories. It always returns `activation_allowed=False`; it cannot add a capability to the callable allowlist.
- Added `integrations/test_request_policy.py` for public read-only requests, money-movement review gates, invalid products, unexpected fields, non-HTTPS references, duplicate scopes, unknown risk flags and oversized text.
- **Scope limitation:** this is a validation foundation only. It is not yet a database-backed request workflow and does not create requests, assign reviewers, record approval transitions or provide user-facing screens/APIs. Those remain the next implementation stage.


## Database-backed workflow foundation — 2026-12-30

- Added `IntegrationRequest` and `IntegrationRequestEvent` database models, including request status, product/capability identity, bounded risk metadata, reviewer assignment, Group Owner decision fields and append-only transition events.
- Added migration `integrations.0020_integration_request_workflow`, dependent on the current ETG product-owner appointment migration.
- Added `integrations/request_services.py`: active appointed product owners (or Group Owner) can submit validated requests; only the active Group Owner can transition review states and make final governance decisions. Creator cannot be assigned as their own reviewer. Written reasons are required for changes requested, rejection and approval.
- Approval is explicitly governance-only. The request service does not modify the callable capability allowlist, provider connection status, credentials or external systems.
- Added read-only Django admin visibility for requests and events, plus workflow tests covering owner eligibility, customer/staff denial, Group Owner decisions, separation of duties and append-only events.
- **Not yet complete:** no end-user submission/review pages or API endpoints are connected yet; the review assignment is currently a Group Owner-controlled metadata field, not a delegated reviewer workflow. Exact-commit CI and migration checks must pass before this foundation is considered verified.


## Staff workspace UI — 2026-12-30

- Added `/business-os/integration-requests/` as a login-protected workspace. Active appointed product owners see their own product request form and their own requests; the Group Owner sees all 15 products and the full review queue.
- The form captures product/capability, purpose, provider, data classification, requested scopes, risk flags, data fields, authentication, audit, failure/retry and test-evidence summaries.
- The Group Owner can move requests through the permitted state transitions and assign an active staff reviewer. Creator cannot be assigned to review their own request. Approval is labelled as governance-only and does not activate the capability.
- The integration registry now links to this workspace. Added view tests for login, customer denial, product-owner submission and Group Owner visibility.
- **Current limitation:** assigned reviewers do not yet have a delegated review/decision screen or independent review authority. Technical/security/Finance review attestations are not yet captured as separate signed workflow stages. The Group Owner currently controls transitions and assignments.


## Independent specialist reviews — 2026-12-30

- Added persistent `IntegrationRequestReview` records for Security and Finance/compliance reviews, each unique per request and review type.
- Group Owner assigns a reviewer only if the reviewer is active ETG staff with the corresponding division **supervisor** access: Cybersecurity supervisor for Security, Finance supervisor for Finance/compliance. Request creators cannot review their own request.
- Only the assigned reviewer can submit a written outcome; the backend rechecks active staff status and division authority at submission time. Review outcomes are approved, changes requested or rejected.
- Group Owner approval is blocked until every specialist review flagged by the policy has an approved independent review record. This does not activate the capability or bypass separate release controls.
- Reviewer assignment and findings are added to the request event history. Review records are visible read-only in Django admin.
- Delegated reviewers can see requests assigned to them in the integration workspace. Unappointed staff without assigned reviews are denied access.

- If a specialist requests changes, the Group Owner can reassign that review for a new cycle after the product owner responds. Prior findings remain in the append-only request event history while the review record tracks the current cycle.

- Closed requests (approved, rejected or withdrawn) cannot receive new specialist assignments or review submissions.


## Evidence-backed pre-staging release gate — 2026-12-30

- Added `IntegrationReleaseGate` and append-only `IntegrationReleaseGateEvent` records with migration `0022_integration_release_gate`.
- An approved request can receive a release assessment from its appointed product owner or the Group Owner. The checklist records sandbox testing, contract tests, secret-manager use, callback authentication, replay protection, least privilege, privacy review, monitoring/alerts, rollback and reconciliation.
- Group Owner alone can mark the request **Ready for isolated staging**, and only when every checklist item is true and all policy-required specialist reviews remain approved. Evidence summary is required; evidence URL must be HTTPS if supplied.
- This status is not production activation. It does not create provider credentials, call provider APIs, enable traffic, perform real-money transfers or deploy a service. Actual sandbox runs, evidence verification and staging environment integration remain to be performed.
- Added workspace form, persisted checkbox state, read-only admin views and tests for incomplete checks, product-owner versus Group Owner authority, unapproved requests and HTTPS evidence references.


## Provider health observations and access controls — 2026-12-30

- Added provider connection health fields and append-only `IntegrationHealthEvent` records through migration `0023_integration_health_monitoring`.
- A trusted provider adapter can record a bounded success/failure result. Raw provider payloads and arbitrary error text are not accepted; only a small allowlist of error codes is retained.
- Three consecutive failures move a previously connected integration to **Needs attention**. A successful health observation resets the failure counter. Health observations do not themselves establish a connection or enable a provider.
- Provider connection management is restricted to the Group Owner. The management workspace displays health status, failure count and last observation. Django admin history is read-only.
- No automatic probes, provider adapters, notification delivery or scheduled checks are active yet. This is the recording/alert-state foundation only.
