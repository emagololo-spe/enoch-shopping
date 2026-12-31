# ETG Release Handover — 31 December 2026

Parent company: ELEVATE TECHNOLOGIES GROUP (ETG)  
Product: Enock Shopping (separate marketplace experience)  
Release review branch: `etg-release-review-2026-12-31`  
Draft review: https://github.com/emagololo-spe/enoch-shopping/pull/2

## Work completed in this continuation

The existing ETG/Enock Shopping repository was extended in place; no replacement project or fresh database was created.

- Added the native JPEG and zlib development packages to the GitHub Actions runner before installing the temporarily pinned Pillow upstream security-fix commit.
- Added root `apt.txt` entries for `libjpeg-dev` and `zlib1g-dev` so Render's native Python build environment can compile the same Pillow source pin.
- Updated the Docker build to install the same native libraries before pip dependencies.
- Aligned `pyproject.toml` with `requirements.txt` so the project metadata no longer describes a different Pillow version range or omits Redis.
- Expanded Django CI pull-request triggers to include the ETG release-review branch.

Commits from this continuation:
- CI native libraries: `fe7f50e8f1109fce5c1f1c14b24abd609eab0563`
- Docker native libraries: `f1c7fb229c356f147e7edfbeba7aad6d9b7d4d8b`
- Package metadata alignment: `18ac5e1c6ef79c4349115919835336e120c9d7a8`
- Render native packages: `502ac528b38de346b62ebf73e438ccb2b99fca72`

These are source changes only. They do not alter the live Render service, production database, payment provider configuration, or customer records.

## Authentication hardening added after the initial handover

- Public session-based customer registration and login now opt back into Django's CSRF middleware; Django REST Framework otherwise exempts APIView callbacks by default.
- Added regression tests that reject registration and login without a CSRF token and accept them when a valid token is supplied.
- The CSRF endpoint remains available to establish the cookie for browser clients.
- These changes are committed on the release-review branch. Their exact-head automated test result must be confirmed by CI before release.

- AI provider configuration and provider-readiness status are now restricted to staff with **AI & Automation division owner** access (or global administrator/superuser access), rather than any staff account. Regression tests cover ordinary-staff denial and authorised-owner access.

## Verified application validation

The latest confirmed full Django CI run before the Pillow source pin was run `52923794451`:
- Django system check: passed.
- Dependency consistency check: passed.
- Migration-file check: passed.
- Production static asset collection: passed.
- Automated Django tests: passed.

A later exact-head run `52925448903` failed during Pillow source installation because JPEG development headers were missing. This continuation adds the missing libraries, but the new exact-head workflow has not yet been confirmed green. Do not infer a successful test run from the source changes alone.

## Security status and release blockers

1. **Pillow / CVE-2026-137940:** ETG temporarily pins to the official upstream fix commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`, not a stable PyPI release. Keep this pin until upstream publishes a patched stable release; then replace it and rerun dependency audit and tests.
2. **CodeQL:** The analysis workflow completed, but previous results reported 34 new alerts (1 critical, 1 high, 32 medium). Individual findings still require triage and remediation. A successful CodeQL workflow is not proof of zero alerts.
3. **Render:** Existing service `enoch-shopping` (`srv-db5qnl4s728c738njh70`) is configured for branch `main`, not this release branch. Historical deploys exited non-zero; old logs are outside the available query window. No live service settings were changed.
4. **Production environment:** Verify PostgreSQL, backup and restore, Redis/Valkey, allowed hosts/CSRF, secrets, email/SMS delivery, durable private object storage, malware scanning, monitoring and health checks.
5. **Payments:** Keep live collection and disbursements disabled until merchant onboarding, provider credentials, signed callbacks, sandbox end-to-end tests, reconciliation and maker/checker approvals are complete.
6. **Media:** Keep uploads disabled until private durable storage and malware scanning are provisioned and tested.
7. **External operations:** Domain/DNS, broadcast/TV integrations, education partners, international logistics, AI provider credentials and other partner services must be connected and verified before they are described as live.

## Existing application scope

The repository contains corporate workspace and marketplace modules for users, sellers, catalog, cart, orders, reviews, messaging, localization, payments, shipping, notifications, commissions, group finance, storefront, education, digital services, advertising, support, integrations and AI assistant.

Recent hardening includes account and invitation validation, OTP/QR protections, role-scoped access, pagination ordering, shared-cache configuration, route/distance validation, quarantined media workflows, payment callback safeguards and integration approval controls.

A module existing in the repository or having passing unit tests is not proof that every end-to-end workflow is production complete.

## Data and deployment safety

- No merge or production deployment was performed.
- No production database migration or legacy SQLite mutation was performed.
- No live payment collection or payout was activated.
- No production branch or Render service configuration was changed.
- Keep PR #2 in draft until the security and infrastructure blockers are cleared.
- Back up and verify restore of authoritative production data before any schema migration.
- Require explicit owner approval for the live deployment, migrations, money movement, paid infrastructure and external publication.

## Release decision

**NO-GO for production deployment at this time.** The missing native build libraries have been added, but exact-head CI must be rerun and verified. CodeQL alerts, Render startup, production services and payment onboarding remain open. This is a factual release gate, not a statement that ETG's full global business vision is already implemented.
