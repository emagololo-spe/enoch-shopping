# ETG Release Handover — 31 December 2026

Parent company: ELEVATE TECHNOLOGIES GROUP (ETG)  
Product: Enock Shopping (separate marketplace experience)  
Release review branch: `etg-release-review-2026-12-31`  
Latest branch head at this handover: `c3a2c15c98cdf1d3313c6daf8bc87a371b827cda`  
Draft review: https://github.com/emagololo-spe/enoch-shopping/pull/2

## Verified application validation

GitHub Actions run `52920560365` completed successfully on application commit `e157f5a6174be9acc85e1204a1f1818bbe9e5c2e`.
- Django system check: passed.
- Dependency consistency check: passed.
- Migration-file check: passed.
- Production static asset collection: passed.
- Automated Django tests: 1,453 passed, zero failures.
- CI job conclusion: success.

The subsequent commit `c3a2c15c98cdf1d3313c6daf8bc87a371b827cda` only updates the security workflow trigger so the release-review branch is included in push and pull-request security checks. A fresh workflow run is expected for that commit; it is not yet evidence of a passing security audit.

## Security status and release blockers

1. **Dependency audit:** Security workflow run `52920560399` failed in “Audit locked application requirements”. The known finding is Pillow 13.0.0 / CVE-2026-137940. Do not suppress the audit, blindly downgrade Pillow, or install an unverified build. Confirm a vendor-fixed release and rerun the audit before release.
2. **CodeQL:** The CodeQL analysis job in run `52920560399` completed successfully, but previous scan results reported 34 new alerts in changed code (1 critical, 1 high, 32 medium). Individual findings have not been fully triaged and remediated. A successful analysis job is not a clean security result.
3. **Render target:** The existing service `enoch-shopping` (`srv-db5qnl4s728c738njh70`) is configured to deploy branch `main`, not this release branch. Its historical build events show successful builds followed by application deploys exiting non-zero. The historical logs are outside Render's 30-day log query window, so the exact old startup exception could not be recovered.
4. **Production environment:** Verify PostgreSQL, backup and restore, Redis/Valkey, allowed hosts/CSRF, secret values, email/SMS delivery, durable private object storage, malware scanning, monitoring and health checks.
5. **Payments:** Keep live collection and disbursements disabled until merchant onboarding, provider credentials, signed callbacks, sandbox end-to-end tests, reconciliation and maker/checker approvals are complete. Payment provider activation, credentials and production payment work are intentionally left for the owner/provider onboarding stage.
6. **Media:** Keep uploads disabled until private durable storage and malware scanning are provisioned and tested.
7. **External operations:** Domain/DNS, broadcast/TV integrations, education partners, international logistics, AI provider credentials and other partner services must be connected and verified before they are described as live.

## Implemented and covered by the current test suite

The current application snapshot contains ETG corporate workspace and marketplace modules for users, sellers, catalog, cart, orders, reviews, messaging, localization, payments, shipping, notifications, commissions, group finance, storefront, education, digital services, advertising, support, integrations and AI assistant.

Recent hardening includes account and invitation validation, OTP/QR protections, role-scoped access, pagination ordering, shared-cache configuration, route/distance validation, quarantined media workflows, payment callback safeguards and integration approval controls.

A module existing in the repository or having passing unit tests is not proof that every end-to-end workflow is production complete. Use the master completion requirements checklist for outstanding acceptance criteria.

## Render diagnosis

The inspected service currently points to `main` and uses:
- Build: `pip install -r requirements.txt`
- Start: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
- No configured health-check path in the live service metadata.
- Free plan, one instance.

The release Blueprint contains a `/health/` liveness endpoint and a separate staff-only operational health centre. The existing live service configuration has not been changed. The Render event history for October 2026 records build success and deploy failure with non-zero process exit. The available log API only permits the last 30 days, so the old failure output is unavailable. Do not guess the exception. A controlled staging deploy on a review branch, with startup logs and a health endpoint, is required before production routing is changed.

## Data and deployment safety

- No merge or production deployment was performed.
- No production database migration or legacy SQLite mutation was performed.
- No live payment collection or payout was activated.
- No production branch or Render service configuration was changed.
- The PR remains draft until the security and infrastructure blockers are cleared.
- Back up and verify restore of authoritative production data before any schema migration.
- Require explicit owner approval for the live deployment, migrations, money movement, paid infrastructure, and external publication.

## Release decision

**NO-GO for production deployment at this handover.** Application CI is green on the preceding application commit, but the dependency audit, CodeQL triage, Render startup, and production service prerequisites remain open. The security workflow now also runs on the release-review branch; this trigger change does not remediate the findings. This is a factual release gate, not a statement that ETG's full global business vision is already implemented.


## Release-branch validation follow-up — 31 December 2026

The CI trigger was updated in commit `0c16f0f403d97b909ef20f0a49a5a5e2fbde4563` so the release-review branch is included in Django CI push runs. This commit also triggered pull-request checks on PR #2.

- Django CI run [52923440813](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52923440813): at the latest inspection, Django system check, dependency consistency, migration-file check, and production static collection had passed; the full automated test step was still running. No final test count or pass is claimed yet.
- CodeQL in security run [52923440812](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52923440812): analysis completed successfully and uploaded results. This is not proof that the code has no alerts. The existing PR review reports more than 20 potential CodeQL problems; previous analysis counted 34 new alerts (1 critical, 1 high, 32 medium). Individual findings still require triage and remediation.
- Dependency audit in security run [52923440812](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52923440812): failed on Pillow 13.0.0 / CVE-2026-137940. The advisory currently lists no patched PyPI release. The issue concerns ImageMath integer division/modulo on crafted signed 32-bit image data and can cause a process crash when that specific operation is performed. Do not suppress the audit or install an unofficial package. Keep the dependency gate open and recheck the official release/advisory.

The release PR remains draft and production remains **NO-GO**. No merge, Render deployment, production migration, live payment activation, paid service purchase, or data mutation was performed. Continue CodeQL alert-by-alert remediation and wait for the exact-head Django test run to finish before considering any release decision.
