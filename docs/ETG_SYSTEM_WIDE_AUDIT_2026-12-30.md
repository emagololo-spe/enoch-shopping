# ETG System-Wide Audit — 30 December 2026

**Repository:** `emagololo-spe/enoch-shopping`  
**Branch audited:** `solid-invention`  
**Audit baseline:** `04e807b65748e0ee4c8e4b3deb5c1710abba1f71`  
**Follow-up template fix:** `e6fa3ccde4dde5d7e8d46e4bc47027ee4861f574`

## Executive result

ETG has a substantial modular Django foundation, but it is **not release-ready**. This audit intentionally distinguishes code foundations from verified end-to-end product capability. No production deployment, migration, live provider connection or money movement was performed.

The exact-head CI run for the audit baseline completed with:
- Django system check: passed.
- Migration-file consistency check: passed.
- Automated suite: **1,056 tests ran; 28 failures and 3 errors**.

The failing run is not a passing release gate. A Django template syntax defect in the integration management health badge was identified and corrected in follow-up commit `e6fa3cc`; that correction still needs a fresh CI run.

## Findings from CI

### 1. Integration management template — direct defect corrected
The health badge template used escaped quote characters inside a Django `if` expression. Django rejected the expression when rendering the owner management page. The quote escaping has been corrected in `integrations/templates/integrations/management.html`.

**Verification still required:** rerun the exact-head CI and confirm the page renders.

### 2. Division-scoped permissions — test and workflow alignment required
Several older shipping and Finance tests still create generic `is_staff=True` users and expect access. Current policy intentionally requires an explicit ETG division group (for example Logistics viewer/supervisor or Finance viewer/supervisor), and staff status alone must not grant operational access.

Affected test groups include:
- Logistics operations summaries and delivery-exception review.
- QR/OTP challenge issuance and shipment delivery proof.
- Fulfilment, returns and Finance workspace access.
- Global Connect management tests that still expect ordinary staff access after management was restricted to Group Owner.

**Required action:** update test fixtures to grant the exact least-privilege division groups required by each scenario, while retaining explicit negative tests proving unscoped staff and customers are denied. Do not weaken the production permission checks just to satisfy old tests.

### 3. Shipment scoping and state-machine expectations
The failed suite also exposed:
- 404 responses where older tests expected a staff-wide shipment lookup, because the test user has no Logistics viewer scope.
- A stale-verification test whose setup attempts an invalid direct transition before reaching the stale-proof assertion.
- Status conflict assertions obscured by permission denial in tests lacking Logistics supervisor access.
- Scanner console redirect behaviour requiring test fixture/login-flow review.

**Required action:** give authorised operational test actors the intended division scope, then verify that cross-customer shipment access remains denied and that QR plus shipment-bound OTP is still required before delivery completion.

### 4. Delivery exception and API response tests
One exception escalation test expected a `results` collection but received a permission-denied response. Resolve the role fixture first, then confirm the documented response envelope and SLA calculation. Do not infer the endpoint is broken solely from a response returned before its business logic ran.

## Verified foundations (not equivalent to launch completion)

- Modular Django application and ETG/Enock Shopping workspace structure.
- Staff invitations, division access controls and owner-led product governance.
- Product registry, integration request workflow, specialist review and pre-staging release checklist.
- Read-only AI catalogue gateway with a narrow capability allowlist and audit correlation.
- Central collection, seller settlement, payroll and provider-neutral disbursement foundations.
- QR/OTP shipment verification, delivery proof, GPS location and delivery-fee foundations.
- CI checks for Django system configuration and migration-file consistency passed on the audit baseline.

## Important external or end-to-end blockers

1. Legacy SQLite data and production PostgreSQL migration state still need read-only inspection, backup/restore proof and a rehearsed import against a disposable restored copy.
2. MTN and Airtel provider sandbox credentials, verified API contracts, authenticated callbacks, refunds, reconciliation and actual disbursement adapters are not yet available/verified.
3. GPS road-routing provider configuration and checkout end-to-end testing remain outstanding.
4. Email/SMS production delivery and verification must be tested with configured provider credentials.
5. Product upload scanning/storage, customer/seller onboarding, payment and refund journeys need end-to-end staging QA.
6. Complete mobile, accessibility, low-bandwidth, security, privacy, incident-response and rollback exercises remain required.
7. ETG's wider planned divisions and products must not be represented as operational until their workflows, owners, support and tests are complete.

## Release gates and next sequence

1. Correct the integration template and rerun CI on the latest branch head.
2. Repair test fixtures for explicit division roles; preserve negative permission tests.
3. Fix any remaining genuine runtime defects revealed after permissions are correctly configured.
4. Run the complete automated suite until all tests pass; record the exact passing commit.
5. Perform route-to-service-to-model permission and privacy review for the critical journeys.
6. Rehearse database migration and restore only on disposable copies; inspect production metadata read-only.
7. Configure provider sandbox integrations and run end-to-end payment, refund, delivery, reconciliation and disbursement tests.
8. Complete mobile/browser QA, staging smoke tests, monitoring, rollback and owner sign-off.
9. Only then present a production release plan for explicit Group Owner approval.

## Safety boundary

This audit did not change login arrangements, migrate a production database, deploy to Render, activate payment providers, send customer communications, publish marketing content or move real money. No live transfer is enabled by this audit.


## Follow-up test-fixture corrections — 30 December 2026

After reviewing the failed CI output, the test suite was updated to reflect the existing least-privilege authorization model:

- Shipping test actors now receive explicit Logistics viewer or supervisor scope where the scenario is intended to exercise an authorized operation. Negative tests for unscoped staff remain unchanged.
- ETG fulfilment dashboard, Returns & Refunds and Finance reconciliation tests now grant the relevant Logistics, Shopping or Finance division role.
- Global Connect management tests now expect ordinary staff to be denied and use a Group Owner account for connection configuration. This matches the current Group Owner-only management policy.
- The stale delivery-verification test previously could not reach its intended stale-proof assertion because its staff actor lacked Logistics supervisor scope; the test actor now has that scope.

These are test-fixture and expectation corrections, not permission relaxations in production code. GitHub Actions runs for the follow-up commits were still in progress when this note was written. The full suite must be rerun on the final branch head before any release claim.


## Additional integration safety tests — 30 December 2026

- Added a regression test proving even the Group Owner cannot manually set a provider connection to `connected`; only the successful provider verification service can do so.
- Added a recovery test proving a successful health observation does not automatically reconnect a provider after three consecutive failures have moved its connection state to `error`. A separate authenticated provider verification is required.
- These tests reinforce the distinction between an operational health observation and a verified provider connection. They do not create provider adapters or activate integrations.

## Follow-up: provider reconnection regression coverage

The provider-health tests now explicitly distinguish a successful health observation from authenticated provider verification. After three failures move a previously connected provider to ERROR, a subsequent green health check leaves the connection in ERROR; only the separate provider-verification service can restore CONNECTED. This protects against treating basic reachability as proof that credentials and provider identity are valid.
