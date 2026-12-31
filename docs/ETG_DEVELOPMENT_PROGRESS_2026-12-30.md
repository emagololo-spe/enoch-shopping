# ETG Development Progress — 30 December 2026

**Repository:** `emagololo-spe/enoch-shopping`  
**Branch:** `solid-invention`  
**Deployment target:** Render  
**Release target:** 30 December 2026 candidate / New Year controlled pilot

## 1. Work completed in this pass

| Item | Status | Evidence |
|---|---|---|
| Release readiness and security engineering pack | Implemented (documentation) | `docs/ETG_RELEASE_READINESS_AND_SECURITY_IMPLEMENTATION.md` |
| ETG dashboard and product integration blueprint | Implemented (documentation) | `docs/ETG_DASHBOARD_AND_PRODUCT_INTEGRATION_BLUEPRINT.md` |
| Existing roadmap reviewed | Reviewed | `docs/ETG_MASTER_ROADMAP.md` |
| Existing security baseline reviewed | Reviewed | `docs/ETG_CYBERSECURITY_OPERATIONS_STANDARD.md` |
| Existing URL map and production settings reviewed | Reviewed, not changed | `config/urls.py`, `config/settings.py` |
| CI workflow definitions reviewed | Reviewed, no execution evidence yet | `.github/workflows/django-ci.yml`, `.github/workflows/security.yml` |
| Render Blueprint reviewed | Reviewed, not changed | `render.yaml` |

## 2. Commits created during this pass

- `ae080a23da827ab069605765d96017029eb307f3` — add release readiness and security engineering pack.
- `ca92abd7a436b2cfe6499319ea07ebb8551f0def` — add ETG dashboard and product integration blueprint.

The branch tree was read after the first commit and the new documents were fetched back from GitHub after creation. Both files were verified on `solid-invention`.

## 3. Existing architecture observations

- The repository is a Django modular monolith with separate apps for marketplace, users, sellers, catalog, cart, orders, commissions, group finance, shipping, advertising, support, integrations, education, digital services and AI assistant.
- `config/urls.py` already maps a number of ETG Business OS routes and APIs. The root storefront route is separate from the restricted business-OS paths.
- `admin_api.py` exposes admin-only operational and finance summaries. Finance output is currency-separated and describes its accounting limitations.
- `config/health.py` contains a public minimal liveness endpoint and a protected read-only operational health centre.
- `config/settings.py` requires a production secret, supports PostgreSQL through `DATABASE_URL`, and configures secure cookies and HTTPS behavior when DEBUG is off.
- `render.yaml` defines a Render web service and PostgreSQL database; automatic production migrations are disabled by default.
- The dashboard blueprint intentionally recommends integrating these existing apps rather than creating a duplicate dashboard app without reviewing the existing storefront entry point and template structure.

## 4. Test and deployment evidence

**Not yet verified in this pass:**
- Django system check.
- Migration consistency.
- Full Django test suite.
- Dependency vulnerability audit and CodeQL result for the new head.
- Static collection in a clean environment.
- Render staging deployment and smoke test.
- Production database backup and isolated restore.
- Live customer workflow validation.

A GitHub Actions lookup for the dashboard blueprint commit returned no workflow runs at the time of inspection. This is not a passing CI result. The codebase has not been executed in this pass; repository document creation is not equivalent to application implementation or testing.

## 5. Important release blockers

1. Confirm the current branch head and Render service branch/commit match the intended candidate.
2. Run the repository's CI checks on the exact candidate commit.
3. Review all changes since the last known-good release.
4. Verify a production database backup and successful isolated restore.
5. Run staging smoke tests for login, role boundaries, catalog, checkout in non-live mode, orders, seller operations, delivery and support.
6. Confirm production PostgreSQL, static files, persistent media storage, email/SMS, monitoring and domain configuration.
7. Keep live payment collection, refunds, payouts and payroll transfers disabled until the owner completes provider onboarding and explicitly approves activation.
8. Obtain owner review before production deployment, customer publication or irreversible data changes.

## 6. Owner tasks

- Complete MTN MoMo and Airtel Money provider onboarding and credentials.
- Confirm provider callback URLs, sandbox test accounts and settlement arrangements.
- Confirm Render billing/service settings and domain/DNS.
- Complete applicable business, privacy, tax and consumer-protection review.
- Approve the exact candidate release and customer-facing announcement.

## 7. Release recommendation

Treat 30 December as the candidate-preparation target. A New Year pilot should expose only workflows that pass their evidence-based gates. Do not claim the entire ETG group platform is complete or production-ready based on roadmap and blueprint documents. Delay any critical workflow that has not passed access-control, financial-integrity, backup/restore and staging checks.


## Additional implementation pass — ETG Global Connect dashboard

- Added a responsive provider-card grid to the ETG dashboard, showing up to 18 listed integration providers and their category.
- Status labels are conservative: **Verified** requires both a connected status and healthy provider health check; degraded/error states show **Attention**; connected without a healthy health check shows **Health unknown**; all other states show **Not connected**.
- The dashboard query selects only provider name, category, connection status and health status. It does not select credential references, configuration notes, tokens or secrets.
- Updated the image-to-product parity checklist to record this addition.
- Commits on `solid-invention`:
  - Dashboard template: `92b2d2f5977f4211a87268c351899a0893e03830`
  - Dashboard view context: `c5df901365a6109e8b816b288c5cd4120c442238`
- Validation: source files were fetched back from GitHub and the new view/template snippets were checked. GitHub Actions returned no workflow run for this commit at the time of inspection, so Django checks and automated tests are **not yet verified**. Do not treat this as production-ready until CI passes and a staging smoke test is completed.


## Additional implementation pass — Global TV & Radio directory

- Added the `BroadcastStation` model with country, language, TV/radio type, publisher website, optional publisher-provided public stream URL, verification/publication state and review timestamps.
- Added migration `integrations.0024_broadcaststation`.
- Added public `/integrations/broadcast/` directory with country and media-type filters.
- Public results require both explicit verification and publication. Unverified and private records are excluded.
- Added Django admin curation controls, a visibility-boundary test and a link from the ETG dashboard Global TV & Radio panel.
- Safety boundary: this is a directory, not a streaming service. It does not scrape, proxy, record or embed streams. A stream link is displayed only when an approved broadcaster has supplied a public URL. No stations or live feeds are fabricated.
- Validation: source files were fetched back from GitHub. Django tests, migration execution, template rendering and Render staging have not been run. Apply the migration only after backup and migration-plan review; do not run it directly against production without owner approval.

## Additional hardening pass — broadcaster publication regression coverage

- Added regression tests for country/type filtering in the public broadcaster directory.
- Added a regression test confirming that revoking a station's verification automatically clears its public-listing flag and verification timestamp, and removes it from the public directory.
- Commit: `b8c4b288eaf0287d54e82484e65808bba62b5ac8`.
- These tests are authored but have **not** been executed in a Django environment. The migration and full release gates remain outstanding.

## Additional product consistency pass — media governance workspace

- Updated the staff media governance page to use the current **ELEVATE TECHNOLOGIES GROUP** brand rather than the legacy company name.
- Corrected the 24-hour metric label to **Public delivery events** and clarified that it represents audit events only; public media delivery remains disabled. This avoids presenting audit records as proof that a live streaming/delivery feature is operational.
- Updated the related regression test assertions for the branding and status wording.
- Commits:
  - UI wording and branding: `df59000c61689c877d247689395d0a08a62e62dc`
  - Regression assertions: `01bb9e6e5d6bdb030ad5f6f37c88092a3ffa4e8c`
- Tests have been authored but not executed. This change does not enable media delivery, streaming, storage providers or malware scanning.


## CI remediation pass — migration graph and dependency security finding

- GitHub Actions exposed a migration graph conflict: the historical `0014_seller_evidence_media_type` migration and new `0024_broadcaststation` migration both descend from `0023_integration_health_monitoring`.
- Added no-op merge migration `0025_merge_seller_evidence_and_broadcaststation` depending on both branches. This reconciles the graph without changing existing table data or rewriting historical migrations.
- Django CI had stopped at `makemigrations --check --dry-run`; automated tests and static asset checks were skipped. The merge migration is intended to let those checks proceed on the next CI run; it has not yet been executed locally or against a database.
- The dependency audit also flagged Pillow 13.0.0 (CVE-2026-137940). The reviewed GitHub advisory currently lists no patched PyPI version, while Pillow's own release notes identify 13.1.0 as unreleased. I have not falsely pinned an unreleased version or suppressed the finding. Keep this as an open dependency-security release gate; avoid invoking Pillow ImageMath integer division/modulo on untrusted images, and continue normal image validation and size limits.
- CodeQL source analysis passed. Python dependency audit failed on the Pillow advisory. Django CI's migration check failed before tests ran.
- Sources: GitHub Advisory Database [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9); Pillow release notes [13.1.0 status](https://pillow.readthedocs.io/en/latest/releasenotes/).


## Full-suite CI triage — 30 December 2026

- Latest exact-head Django CI run: `52833549151`; job `test` completed **failure** after running 1,436 tests (33 failures, 67 errors). This is not a passing release candidate.
- The migration consistency check, Django system check, dependency consistency check and static collection completed successfully before the test stage.
- Triage identified repeated/root-cause clusters rather than 100 independent defects:
  - Inventory adjustment endpoints call a missing `SellerInventoryView._movement_payload` helper; this accounts for repeated errors across adjustment/count test classes.
  - ETG dashboard query attempts to aggregate `Sum("total")` where `total` is already an aggregate annotation; this breaks a large set of dashboard/role/navigation tests.
  - Payment view paths raise `NameError: status is not defined` in status-refresh/initialization handling.
  - Notification and seller fulfilment templates have unclosed `block` tags.
  - Seller fulfilment and customer dashboard paths have request/user/queryset assumptions that fail under unauthenticated or scoped test cases.
  - Additional independent issues include refund approval prerequisites, integration verification test setup, shipment summary serializer key mismatch, duplicate test-group creation, malformed-input validation, and outdated expectation assertions.
  - Production security tests expect HTTPS/HSTS and secure cookies when DEBUG is false; the current settings do not set those values in the tested configuration. This requires a deliberate secure-default fix and proxy/health-check review, not weakening the tests.
- Dependency manifest alignment: `pyproject.toml` has been aligned to `requirements.txt` for Django REST Framework, Pillow and the qrcode/S3 dependencies. This does **not** clear the outstanding Pillow advisory; the security workflow must be rerun and the advisory reviewed against a patched stable release when one exists.
- No production database, customer data, payment credentials, live payment collection, payout or Render deployment was changed.
- Next engineering sequence:
  1. Fix high-fanout runtime errors first (dashboard aggregate, payment status import, inventory helper and broken templates).
  2. Fix authorization and test-fixture isolation without weakening access controls.
  3. Fix validation and domain-workflow failures (refund, shipment, payout and courier inputs).
  4. Rerun the complete exact-commit suite and inspect every remaining failure; do not infer success from partial tests.
  5. Rerun dependency/security workflows and stage only after the full suite is green.


## Stabilisation fixes committed after CI triage — 30 December 2026

The following targeted fixes were committed to `solid-invention` after analysing the failing run. These changes have **not yet been rerun in CI**, so they are implementation changes awaiting validation, not verified fixes.

| Area | Change | Commit |
|---|---|---|
| Inventory | Added the missing seller stock-movement response serializer to the correct `SellerInventoryView` class; the previous helper existed only on the supervisor review class. | `6700fd4a745eba66247bc13bdb44b5ea64b28f6f` |
| Payment test suite | Imported DRF's `status` constants used by the payment tests, removing a test-only `NameError`. | `3bb54bc97ea39bc17afd038a1df299f0674ec6c5` |
| ETG dashboard | Renamed the lifetime paid-sales aggregate alias to `paid_total` so Django does not resolve subsequent `Sum("total")` expressions against an already-created aggregate alias. | `3fe71ed1ef0cf93c633bd9ffc5cc65582b95dd55` |
| ETG dashboard template | Updated the paid-sales display to read the new `paid_total` context key. | `bdc2291e2e82142d1f7daffcb3afb96e970dcf51` |
| Notifications page | Closed the missing `extra_js` template block. | `2fc228b26ff882f32bd7833703529b7c5363c915` |
| Seller fulfilment page | Closed the missing `extra_js` template block. | `6bd5f7e5e2c72169392bfe396bb80819dea0f726` |

- Aligned `pyproject.toml` with `requirements.txt` for Django REST Framework, Pillow, QR-code and S3 storage dependencies: `74d1ff33c1aed58afe4bf455d6158aef24c8670d`.
- Recorded CI failure triage and the remaining grouped issues: `00f82b89b8006872429a080f9814448b2c17cbea`.
- Latest branch head after this pass: `6bd5f7e5e2c72169392bfe396bb80819dea0f726`.
- The existing draft/review path is pull request #1; it remains open and has not been merged. No production deployment or production migration was performed.
- Still outstanding after these targeted fixes: full test rerun; remaining Finance/refund, provider verification, shipment response, seller/role authorization, test fixture isolation, input-validation and security-settings failures; Pillow dependency advisory; and all staging/backup/restore/owner-approval gates.


## Consolidated stabilisation pass — 30 December 2026

This pass groups the outstanding CI, access-control, checkout, customer tracking and operations defects into one stabilisation batch. All changes are on `solid-invention`; none were merged into `main`.

### Implemented in this pass

- **Dashboard and finance reporting**
  - Preserved the ORM-safe `paid_total` aggregation internally while restoring the established `total` context key for existing templates/tests.
  - Kept the ETG finance reconciliation link hidden unless the signed-in staff member has finance scope.
  - Updated the dashboard shortcut regression expectation to match current campaign creation actions.
- **Seller inventory and exports**
  - Added the missing seller stock-movement response helper.
  - Removed an authentication decorator accidentally applied to the shared CSV response helper and placed login protection on the seller dashboard view itself.
  - Kept the seller and group inventory export endpoints protected by their own seller/supervisor checks.
- **Checkout and order detail**
  - Corrected both page templates to extend the shared `extra_js` block. The checkout API submission script and customer order/shipment/refund page scripts now render through the shared base template.
  - Updated the checkout quality test to match the existing guarded Cash on Delivery flow; online provider payments remain gated.
  - Kept free-text internal shipment event titles out of customer shipment summaries.
- **Payments, refunds and Finance**
  - Corrected payment test mock decorators.
  - Updated the refund ledger test fixture to require a distinct recorded Finance approver before provider-confirmed refund recording.
  - Updated the manual journal test to use a different Finance poster, preserving maker-checker separation.
  - Corrected Finance reviewer group fixtures to reuse seeded groups and avoid duplicate unique group creation.
  - Narrowed the asset-event audit assertion to the approval event rather than counting both the original submission and review events.
- **Logistics, returns and payout safety**
  - Added raw-input control-character validation before whitespace normalization for seller and courier payout destinations, Finance verification references, return reviews, inspection notes and stock-disposition decisions.
  - Reordered delivery-partner application validation so malformed submissions are rejected before checking whether an application already exists.
  - Tightened return collection/receipt permission so superuser status alone does not grant custody operations; an explicit Shopping/Logistics supervisor or global-admin group is required.
  - Corrected shipment preparation notification wording.
  - Replaced escaped-text test fixtures with actual control characters so the input-hardening tests exercise the intended threat cases.
- **Global Connect health**
  - Updated the health summary so recent unknown observations are described as unknown rather than being hidden behind a generic “no observations” message.
  - Isolated health tests from seeded provider connections so healthy and unknown scenarios are deterministic.
  - Reordered the verification test to persist health evidence before the guarded successful-connection verification service.
- **Support and browser security**
  - Corrected the multi-value support-status test to send a real repeated form field and assert rejection.
  - Updated the customer status-change test to expect the explicit forbidden response.
  - Added an explicit, unit-testable browser-security defaults helper. Production defaults enable secure cookies, HTTPS redirect and one-year HSTS; development defaults keep local HTTP usable.
- **Dependencies**
  - Aligned `pyproject.toml` dependency declarations with `requirements.txt`. This does not clear the outstanding Pillow advisory.

### Validation and release gates

- A preceding full CI run at commit `6bd5f7e5e2c72169392bfe396bb80819dea0f726` completed 1,436 tests with 36 failures and 13 errors. The grouped changes above target those root causes; that earlier result is not evidence that this newer batch passes.
- Latest code head before this report update: `0034284e9864ed58a8005610634d8a342899a6ec`.
- Django CI run `52837491912` and security run `52837491821` were queued for that head when this report was written. No new test pass is claimed.
- CodeQL was previously passing; the dependency audit remains a release gate due to the reported Pillow vulnerability. Do not pin an unreleased Pillow version or suppress the advisory without a reviewed mitigation.
- The production database, customer records, live payment configuration, real-money movement, and Render deployment were not changed.
- Still gated: complete CI rerun; any remaining test fixes; stable patched Pillow release and dependency audit; PostgreSQL concurrency tests; separate ETG/Shopping identity acceptance; MFA/recovery; storage/malware scanning; backup/restore rehearsal; provider sandbox callbacks and reconciliation; Render staging smoke/rollback; and explicit owner approval before production migration or release.

**Release status: NO-GO for public production launch until the current CI and security gates are green and staging checks are completed.**
