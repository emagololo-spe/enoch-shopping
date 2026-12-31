# ETG + Enock Shopping — Release Readiness and Security Engineering Pack

**Prepared:** 30 December 2026  
**Repository:** https://github.com/emagololo-spe/enoch-shopping  
**Working branch:** `solid-invention`  
**Deployment target:** Render  
**Initial market:** Uganda  
**Release intent:** New Year customer pilot, subject to the gates below.

> This is an implementation and verification plan, not a declaration that production is ready. A checklist item is complete only when code, configuration and test evidence demonstrate it.

## 1. Product boundaries and identity

- ETG is the parent organisation and administrative/operational dashboard.
- Enock Shopping Center remains a distinct customer-facing marketplace and product workspace.
- Keep Enock Shopping customer and seller authentication, profiles, sessions and permissions separate from ETG staff/admin identity unless a later, explicitly designed single-sign-on project is approved.
- ETG dashboard links into Enock Shopping through authenticated, permission-checked routes. A dashboard tile is not permission to read or modify marketplace data.
- Do not expose customer, seller, payment or staff data in public dashboard summaries.

## 2. Release gates

### Gate A — Repository and data safety
- Confirm the deployed branch and commit; review the diff before release.
- Take a verified database backup and record its timestamp, size and checksum.
- Test restoration into an isolated database; a backup that has never been restored is not proven.
- Preserve the legacy SQLite database as read-only during recovery and migration work.
- Review every migration in order; inspect dependencies and generated SQL before applying to production.
- Never commit database files, media uploads, secrets, access tokens or customer exports.

### Gate B — Identity, access and privacy
- Enforce server-side authentication and authorization on every protected view and API.
- Apply least-privilege roles for owner, administrator, finance, support, seller, delivery worker and customer.
- Deny by default; do not rely on hiding dashboard buttons.
- Scope every object query to the authenticated user, seller or permitted organisation.
- Test cross-account access attempts for orders, addresses, messages, invoices, returns, wallet records and notifications.
- Protect staff creation and role changes; log actor, target, action, timestamp and outcome.
- Use secure password hashing, session rotation after login/privilege change, secure cookies, CSRF protection and rate limits for login and recovery.
- Use short-lived, single-use account recovery tokens; never reveal whether an email or phone number is registered.
- Offer MFA for privileged accounts. Add WebAuthn/passkeys only with tested enrollment, recovery and revocation flows.
- Collect only necessary personal data; define retention, export and deletion procedures consistent with applicable law.

### Gate C — Marketplace correctness
- Verify product visibility, seller ownership, stock validation and price calculation on the server.
- Recalculate totals server-side; never trust client-supplied prices, commission rates, delivery charges or discounts.
- Use database transactions and appropriate locking/constraints to prevent overselling and duplicate order creation.
- Make checkout and webhook processing idempotent with unique provider/event references.
- Enforce explicit order state transitions; reject invalid or backward transitions.
- Preserve evidence for cancellations, returns, refunds, disputes and customer support.
- Snapshot agreed commission terms against the relevant order/settlement so later rate changes do not rewrite history.
- Require an approved commission agreement before commission accrual; allow an explicitly agreed zero rate where policy permits.
- Separate gross order value, platform commission, seller payable, delivery charge, tax, refund and settlement adjustments in the ledger.
- Never mark an order paid based only on a browser redirect or user-submitted screenshot.

### Gate D — Delivery and verification
- Validate delivery worker eligibility and approval before assigning protected jobs.
- Store delivery location only when needed and restrict access to the assigned parties.
- Calculate route distance and transport estimates from a trusted routing source; show estimates and final charge transparently.
- QR and OTP confirmation must be server-validated, time-limited, single-use and bound to the correct order and delivery state.
- A delivery scan must not itself trigger an unreviewed transfer of money.
- Record delivery proof, actor, timestamp, order, outcome and exception reason with appropriate privacy controls.

### Gate E — Payment adapter boundary (not live payment activation)
- Keep provider-specific MTN, Airtel, bank and card code behind a documented adapter interface.
- Use sandbox credentials and test callbacks before any production enablement.
- Verify webhook signatures, timestamp/replay protection, amount, currency, merchant/account, order reference and idempotency.
- Store provider references and normalized payment states; never store PINs, OTPs, card security codes or provider passwords.
- Reconcile provider statements against internal payment and settlement ledgers.
- Require manual exception handling for mismatches, reversals and unknown states.
- Keep live collection, refunds, payouts, credentials and provider onboarding disabled until the owner completes provider setup and approves a separately tested activation.
- Never imply that a payment integration is operational merely because a settings screen or adapter exists.

### Gate F — Application and infrastructure security
- Set production DEBUG off; use explicit allowed hosts and trusted origins.
- Enforce HTTPS, secure session/CSRF cookies, HSTS after HTTPS is confirmed, and correct proxy SSL handling.
- Keep secrets in Render environment settings or a secrets manager; rotate any secret exposed in logs or Git.
- Validate uploads by size, type and content; use safe storage and non-executable serving.
- Add rate limiting to authentication, search, messaging, OTP and expensive endpoints.
- Use parameterized ORM/database operations; validate input and escape output.
- Review dependencies and remove unused packages; monitor security advisories.
- Restrict CORS, admin routes, API permissions and debug/error output.
- Add structured logs, health checks, error reporting and alerts without logging secrets or unnecessary personal data.
- Confirm database backups, media persistence, storage capacity and restore ownership.

## 3. Dashboard acceptance requirements

The ETG dashboard should provide permission-aware navigation and clear status indicators for:
- Global TV and Radio / media partnerships (label unconnected providers as planned or unavailable).
- Commission overview and finance summaries with date range, currency and ledger provenance.
- Global Connect integrations, including LinkedIn and broadcaster connections, with honest connected / pending / disabled states.
- Quick actions filtered by staff role.
- AI Assistant with explicit data-access boundaries and human confirmation for consequential actions.
- News and updates with source and publication date.
- Worldwide vision and group product portfolio.
- Enock Shopping tile opening the separate marketplace workspace without merging customer identities.
- QR/OTP delivery verification tools restricted to authorized roles.
- Audit activity, system health and support escalation.

Do not display fabricated revenue, customer counts, uptime, live broadcast feeds or integration status. Empty states should explain what must be connected or configured.

## 4. Minimum automated test matrix

| Area | Required evidence |
|---|---|
| Authentication | Login, logout, recovery, session invalidation, throttling |
| Authorization | Anonymous denial, role denial, cross-user and cross-seller isolation |
| Catalog | Seller ownership, validation, visibility, stock boundaries |
| Cart/checkout | Server-side totals, concurrent stock, duplicate submission |
| Orders | Valid state transitions, cancellation and audit history |
| Commission | Agreement required, rate snapshot, zero-rate case, settlement arithmetic |
| Payments | Invalid signature rejected, duplicate event ignored, amount mismatch quarantined |
| Delivery | Assignment permission, expired/reused OTP rejected, wrong-order QR rejected |
| Privacy | Private fields excluded from APIs, logs and dashboard summaries |
| Operations | Migrations, static files, health endpoint, backup/restore rehearsal |

Run the project's available checks and record exact commands, environment and results. Do not convert an unrun test into a passing status.

## 5. Deployment sequence

1. Freeze scope for the candidate release and review the working-branch diff.
2. Install dependencies in a clean environment.
3. Run Django system checks and migration consistency checks.
4. Run the full automated test suite and security/dependency checks available in the repository.
5. Build static assets and verify production configuration.
6. Back up the target database and rehearse restore separately.
7. Deploy to a staging or isolated Render service first.
8. Run smoke tests for login, role boundaries, product browsing, cart, checkout in non-live mode, order history, seller workflows and admin dashboard.
9. Review logs, health, latency, errors and migration outcome.
10. Obtain explicit owner approval before production deployment, production migrations, live payment activation or customer-facing publication.
11. Monitor after release and keep a rollback plan with the last known-good commit and database recovery procedure.

## 6. Owner-controlled external work

The owner will handle provider onboarding, MTN/Airtel credentials, bank arrangements, fees, legal/business approvals and payment activation. The engineering work must leave safe adapter contracts, environment-variable names, webhook validation requirements, test fixtures and reconciliation documentation without inventing credentials or initiating real transactions.

External marketing, public announcements, paid campaigns, customer emails and social-media publication require the owner's approval.

## 7. Handover and status vocabulary

Every work item must be labelled exactly one of:
- **Implemented:** code or configuration exists.
- **Tested:** named test/check passed with evidence.
- **Blocked:** a dependency, credential, decision or environment is missing.
- **Pending owner action:** requires provider setup, approval, payment, legal review or access.
- **Not started:** no implementation evidence yet.

For each development pass record commit SHA, files changed, tests run and results, known risks, deployment impact and owner actions. Do not claim release completion until the release gates have evidence.

## 8. Immediate release blockers to resolve before customer rollout

- Verify actual branch head and confirm the deployment service points to the intended branch/commit.
- Run checks against the current repository state, not just this document.
- Confirm production database backup and a successful isolated restore.
- Confirm critical authentication, ownership, checkout, commission and payment-state tests pass.
- Confirm production settings, static/media storage and health checks.
- Complete a staging smoke test and owner review.
- Keep live payments and payouts disabled until the owner completes the provider work and explicitly approves activation.

**Release decision:** A New Year pilot may proceed only for the workflows that pass their evidence-based gates. If a critical gate fails, delay that workflow rather than expose customers to data loss, unauthorized access or incorrect financial records.

## 6. Pillow CVE-2026-137940 — compensating controls and release gate

**Assessment date:** 31 December 2026  
**Affected dependency:** Pillow 13.0.0 (declared by `Pillow>=13,<14`)  
**Advisory:** GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940  
**Status:** Open dependency-audit finding; do not mark the security audit as passing.

The advisory describes a denial-of-service condition in Pillow's `ImageMath` integer division/modulo operators for a specific signed 32-bit overflow case. The GitHub-reviewed advisory currently lists no patched PyPI release. Do not suppress the advisory, invent a fixed version, or pin an unverified package build.

### Application exposure review

The reviewed ETG upload paths do not accept TIFF as an approved image format:
- Advertising image validation accepts JPEG, PNG and WebP extensions, checks the decoded format against the extension, enforces size/pixel limits and calls `Image.verify()`.
- General-media quarantine accepts JPEG, PNG and WebP image signatures; seller evidence accepts those image types plus PDF.
- Trade evidence accepts PDF, JPEG, PNG and WebP signatures.
- Public product-image delivery is restricted to JPEG, PNG and WebP.
- The reviewed application paths use Pillow image opening/verification, not Pillow `ImageMath` arithmetic.

These controls reduce the known attack path but do not remove the vulnerable dependency or prove that every future call site is safe.

### Required temporary controls

1. Keep the accepted upload allow-lists restricted to JPEG, PNG and WebP; reject TIFF and unknown formats before storage.
2. Do not introduce `PIL.ImageMath` evaluation on user-controlled images. Require security review and dedicated adversarial tests before any future use.
3. Keep uploads quarantined and private until scanning and moderation gates complete; do not expose unscanned originals.
4. Preserve strict upload byte and pixel limits and fail closed on decode/verification errors.
5. Re-run the dependency audit on every release candidate and monitor the upstream Pillow advisory for an official fixed release.
6. When an official fixed release is published, update the supported Pillow range, run the full test suite and dependency audit, and record the resolved version here.

**Release decision:** The Django test suite may pass while the dependency vulnerability audit remains failed. This finding remains a release gate until an official fix is available and verified, or an explicitly approved risk exception is documented by the responsible security owner. A passing CodeQL run does not resolve this dependency advisory.
