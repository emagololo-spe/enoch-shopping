# ETG Pre-deployment Engineering Review

**Review date:** 2026-12-30  
**Repository:** `emagololo-spe/enoch-shopping`  
**Branch:** `solid-invention`  
**Target described by repository:** Render  
**Decision:** **NO-GO for public production launch at this review point.** Continue isolated staging preparation only.

This review is based on the current branch files inspected for the Render Blueprint, Django settings, build script, environment example, payment endpoints, health centre and CI workflows. It is not a live inspection of the user's Render account, production database, DNS, payment merchant accounts or environment secrets.

## 1. What is already prepared in code

- Render Blueprint defines a Django web service, Gunicorn startup, `/health/` liveness route, PostgreSQL database connection and generated application secret.
- Build script installs requirements, checks installed dependency consistency, checks for missing migration files, optionally runs migrations only when `ETG_RUN_MIGRATIONS=true`, then collects static assets.
- Blueprint defaults `ETG_RUN_MIGRATIONS=false`; production schema changes are therefore not silently applied by the normal build.
- Django production mode requires a secret key, enables HTTPS redirect, secure session/CSRF cookies, HSTS, content-type protection and frame denial.
- The database connection uses `DATABASE_URL`; SQLite is only the local fallback.
- Payment initialization is owner-scoped to the authenticated customer and blocks blind retries when a previous provider result is uncertain.
- Stripe signed webhook verification is implemented in the payment endpoint. It checks the signature, event mode and payment identifiers/amount/currency before using the shared confirmation service. MTN and Airtel callbacks remain fail-closed.
- A protected, read-only health centre reports database/migration/configuration observations without exposing secrets.
- CI is configured for Django system checks, dependency consistency, migration drift, static collection and automated tests. A separate security workflow is configured.

These are repository/code observations, not evidence that the live hosting environment has been configured or tested.

- Cash-on-delivery Finance review now checks conditional row updates before emitting approval/rejection events or audit records, including allocation decisions and deposit reversal. A stale or already-reviewed state aborts the surrounding transaction.
- Courier cash declarations now check for an existing order declaration before creating a second claim. A repeat submission returns a controlled validation error rather than surfacing a database uniqueness exception; a regression test verifies no duplicate declaration audit is written. The test still requires execution in CI.
- Courier earning rejection, approval, payout settlement and hold resolution now check that their conditional state transition updated exactly one row before writing event/audit records. A failed transition raises a validation error inside the transaction, rolling back any journal/event changes from that attempt.
- Finance income verification now checks that its conditional status transition updated exactly one recorded row before ledger posting and audit creation. A regression test checks that repeat verification is rejected and only one automatic journal/audit record exists. CI must still execute this test.
- The Finance asset-lifecycle review service now runs inside a database transaction, locks the pending event, checks the conditional status update succeeded, and writes its audit event in the same transaction. A regression test covers repeat-review rejection and duplicate-audit prevention; CI is still required to execute it.
- The protected Health Centre now distinguishes configured email backend from an actually configured SMTP host/sender, reports SMS-provider readiness, requires both durable bucket settings and malware-scanner endpoints for media/trade-evidence readiness, and reports the live-money safety switch. These are configuration indicators only; they do not send test messages, scan files, probe storage or certify a payment provider.

## 2. Blocking items before production

### A. Confirm the actual Render service and hostname

The current `render.yaml` describes a service named `enock-shopping-center` and its corresponding `onrender.com` hostname. Earlier project notes mention a different historical Render URL. The repository cannot establish which service is currently owned, active, paid, connected to this branch or serving customer traffic.

**Required:** open Render Dashboard and verify the exact service, connected repository, branch, latest deployed commit, public hostname, health-check result and deployment history. Do not create a duplicate service or overwrite an existing live service based only on the Blueprint name.

### B. Confirm database plan, persistence and backup

The Blueprint declares a Render PostgreSQL database with a free plan. The account's actual plan, current availability, data-retention/expiry conditions, storage capacity, connection limits and backup options must be checked in Render Dashboard before production use.

**Required:** choose a production-suitable database plan, verify the database belongs to the intended service, configure backups/retention and complete a restore into an isolated database. Do not assume a free development database is suitable for customer production data.

### C. Configure durable private file storage

Django settings show general media storage disabled by default, using local filesystem storage. The Render Blueprint does not provision a persistent disk or object-storage bucket. Render service filesystems should not be treated as durable customer upload storage.

The settings also show product-image uploads, private trade evidence storage/uploads and malware scanning disabled by default.

**Required:** provision a private S3-compatible bucket or another supported durable storage service; configure bucket region, private access, encryption, lifecycle/retention and least-privilege credentials. Configure quarantine and malware scanning before enabling uploads. Test authenticated upload, download, deletion, expiry and access-denial paths. Do not turn upload flags on merely to make the UI appear complete.

### D. Configure real email and OTP delivery

Production defaults to Django's SMTP backend, but the example environment does not supply an SMTP host, sender credentials or a verified delivery provider. An SMTP backend with empty host settings is not a verified delivery service.

**Required:** select an email provider, configure its private credentials and verified sender/domain in Render, and test account verification, password reset, staff invitations and security notifications. Configure an approved SMS provider before claiming SMS OTP works. Check delivery, throttling, abuse prevention and bounce handling.

### E. Complete payment onboarding and end-to-end tests

- Stripe: provide test-mode secret/publishable keys and a test webhook signing secret through Render's private environment settings; register the exact webhook URL; implement/verify customer-side Stripe.js confirmation; test success, cancellation, decline, duplicate delivery, timeout recovery and reconciliation.
- MTN MoMo: obtain current Uganda sandbox/merchant onboarding details and credentials. The repository notes the sandbox's EUR limitation; it cannot validate an UGX customer order. Complete sandbox/provider approval and separately verify the Uganda production One API contract before live use.
- Airtel Money: do not enable until the approved Uganda merchant API contract, credentials, callback authentication, status lookup, replay protection and reversal behaviour are verified.
- Seller/courier/payroll payouts: remain disabled until provider onboarding, dual approval, beneficiary verification, idempotency and reconciliation are complete.
- Keep `ETG_LIVE_MONEY_ENABLED=false` until all relevant approvals and tests are signed off.

Never paste secrets into GitHub, this document or chat. Configure them directly in the private hosting environment.

### F. Complete exact-commit CI and security checks

At the time of this review, the latest known HR/governance commit's Django CI and ETG Security Checks were returned as **queued**, not green. Subsequent health-reporting changes also require fresh checks.

**Required:** inspect the GitHub Actions runs for the final branch head and wait for all required Django CI, dependency audit and CodeQL/security workflows to finish successfully. Fix failures; do not use a green result from an older commit as evidence for a newer commit.

### G. Review domain, CSRF and CORS allowlists

**Code hardening completed on the development branch:** removed the broad `.onrender.com` and `.vercel.app` host suffixes from Django's default allowlist and removed the wildcard Render CSRF origin from the Blueprint. Render's declared service hostname is now listed exactly. A regression test rejects wildcard shared-hosting origins.
**Logistics location-input hardening:** shipment GPS updates reject non-finite coordinates and non-finite/negative accuracy values, and constrain address/status-note text to expected lengths without control characters. Regression tests cover invalid numeric and text payloads; CI execution is still required.
**Shipment OTP concurrency protection:** OTP issuance now locks the shipment row while enforcing the hourly issue cap, and OTP consumption re-reads the challenge under a row lock inside an atomic transaction. This prevents simultaneous requests from bypassing the issue cap and stale challenge objects from reusing a consumed code. A regression test exercises repeated consumption through the same stale instance; CI execution remains required.
**Delivery-proof input validation:** recipient names, methods, and delivery notes must be plain text; recipient names reject control characters, while delivery notes allow only ordinary line breaks/tabs among control characters. Length and allowed delivery-method checks remain enforced. Regression cases cover non-text values and embedded NUL characters; tests still require CI execution.

**Still required:** verify that the actual live service really owns `enock-shopping-center.onrender.com`; the repository cannot confirm the active Render service or domain. Keep `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `CORS_ALLOWED_ORIGINS` restricted to the exact verified production hostnames and approved frontend origins. Test login, checkout, staff actions and API calls over HTTPS from those origins.

### H. Run migration and data-integrity checks safely

The build checks migration-file drift but does not apply production migrations by default. This is intentional. A successful build does not prove the production database has the correct schema.

**Required:** in staging, run:
- `python manage.py check --deploy`
- `python manage.py makemigrations --check --dry-run`
- `python manage.py migrate --plan`
- `python manage.py showmigrations`
- `python manage.py collectstatic --no-input`
- `python manage.py test --verbosity 2`

Review the plan, take a verified backup and rehearse the migration against a disposable/staging copy. Preserve the legacy SQLite data and checksum. Production migration requires a separate approved maintenance window and rollback/recovery plan.

## 3. Operational smoke-test sequence for staging

After CI is green and the staging environment is configured:

1. Confirm `/health/` returns only the minimal liveness response and the protected health centre is inaccessible to customers.
2. Confirm PostgreSQL connectivity and that all intended migrations are applied in staging.
3. Test customer registration, email verification, login, logout, password reset and session expiry.
4. Test seller onboarding, approval, product creation, image quarantine and public catalogue visibility.
5. Test cart ownership, checkout totals, stock reservation/deduction, order ownership and order history.
6. Test QR/OTP delivery verification and ensure a customer cannot verify another customer's order.
7. Test returns, refunds, commission calculations, finance ledger and reconciliation using synthetic data.
8. Test support-ticket privacy, staff role boundaries, staff invitation expiry and offboarding.
9. Test private media access, signed URLs, file-size limits, malware quarantine and retention.
10. Test backup and restore, then reconcile restored orders and payment events.
11. Review logs for secrets, raw provider payloads, private customer details and personal data leakage.
12. Record results, defects, owner and sign-off. Only then prepare a production release proposal.

## 4. CI and release evidence register

| Gate | Evidence available in repository review | Decision |
|---|---|---|
| Render Blueprint exists | `render.yaml` inspected | Prepared; account not verified |
| Build command exists | `build.sh` inspected | Prepared; not executed here |
| Production DB | Blueprint references PostgreSQL | Plan/backup/restore not verified |
| Durable uploads | Local media default; object storage disabled | Blocked |
| Email/OTP | SMTP backend default; provider settings not verified | Blocked |
| Stripe | Signed webhook code exists; browser confirmation/sandbox not complete | Blocked |
| MTN Uganda | Adapter exists; merchant onboarding and sandbox/production tests pending | Blocked |
| Airtel Uganda | Disabled pending verified API contract | Blocked |
| Payouts | No live disbursement approval | Blocked |
| CI/security | Latest observed runs queued; final head needs fresh results | Blocked |
| Migrations | Automatic migrations disabled by default | Staging plan and backup required |
| Recovery | Runbook exists; restore test not evidenced | Blocked |
| Domain/origins | Blueprint and settings have broad platform defaults | Exact production values required |
| Production deployment | Not performed by this review | Not authorised |

## 5. Recommended release path

**Stage 1 — No-cost repository checks:** complete exact-head CI/security, review migration graph and run local/staging checks.

**Stage 2 — Hosting configuration:** verify the existing Render service and PostgreSQL plan, exact domain, durable private storage, email provider, logging and alerting. Do not activate live payments.

**Stage 3 — Staging acceptance:** deploy only to a non-production staging service/database, apply reviewed migrations there, run the full smoke-test and recovery checklist, and fix all critical/high defects.

**Stage 4 — Owner approval:** review the final commit, CI evidence, database backup, migration plan, payment-provider evidence, domain settings, rollback plan and customer-support readiness. Obtain explicit approval for production deployment and separately for production migrations/live payments.

## 6. Actions deliberately not performed

This review did not connect to or modify the Render account, create a database or bucket, add credentials, deploy a service, run production migrations, change customer records, enable uploads, send emails/SMS, activate payment providers, move money, merge the pull request or change `main`.

**Bottom line:** the repository contains meaningful deployment preparation, but it is not yet safe to call production-ready. The largest practical blockers are durable uploads, verified email/OTP delivery, a confirmed production database/backup plan, payment sandbox completion, exact-host security configuration and green CI/security checks on the final commit.

## Customer-care concurrency safeguards — 30 December 2026

- Support-ticket replies now re-read and lock the ticket row inside the write transaction before checking whether a customer may reply. This prevents a stale page request from appending a customer reply after the ticket has concurrently been resolved or closed.
- Staff status changes now lock and re-read the ticket row before updating status, assigning the agent, creating the customer notification, and writing the admin audit entry. These database changes remain in one transaction.
- This is application-level concurrency hardening, not a substitute for exercising the workflow against the production database engine. The automated support tests are present but must be run in CI against the exact release commit before launch.
