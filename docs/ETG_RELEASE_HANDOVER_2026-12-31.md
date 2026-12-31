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
