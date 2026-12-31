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


## Exact-head verification and AI outbound-request hardening — 31 December 2026

### Verified CI on the previous release head

The GitHub Actions runs on branch commit `35b73f2203816ad826d78c0ad6b95fbae22b1c02` completed successfully:

- Django CI run `52927216485`: passed.
- Automated Django suite: **1,455 tests passed** (`Ran 1455 tests`, `OK`).
- Django system check, dependency consistency, migration-file check and production static collection: passed.
- ETG Security Checks run `52927216730`: passed.
- Python dependency vulnerability audit: passed.
- CodeQL source analysis: completed and uploaded SARIF successfully.

A successful CodeQL workflow confirms that the scan ran and uploaded results; it does **not** establish that the repository has zero open CodeQL alerts. The connected GitHub access did not expose the code-scanning alert inventory for individual triage, so the previously reported findings remain a release gate until they can be reviewed in the repository Security tab and each is fixed or documented as a verified false positive.

### Additional AI provider egress protection

A further source review found that Python's default URL opener follows HTTP redirects. An allowlisted AI provider endpoint could therefore redirect a request after the initial host check. The provider adapter now uses a redirect handler that rejects redirects, preventing provider bearer credentials from being forwarded to a different host. Provider URL parsing also rejects malformed port values with a controlled readiness failure. Regression tests cover redirect rejection and malformed ports.

Implementation commits:
- AI redirect hardening: `3f07c819df6b7926867aa4705d510d3b07473bf2`
- AI redirect and malformed-port tests: `b4f1736c5d8048290f25b6d3bce28cc17b9030b8`

**Validation:** the 1,455-test result above applies to commit `35b73f2`, before these two additional AI changes. A fresh exact-head CI and security run is required for `b4f1736` before this follow-up is reported as passed.

### Live Render mismatch confirmed

A read-only inspection of the connected Render workspace confirmed:
- The existing `enoch-shopping` web service is configured to deploy from `main`, not the release-review branch.
- No Render PostgreSQL instance was present in the workspace at inspection time.
- The web service returned no directly configured environment-variable keys; environment-group values, if any, are not established by that response.
- The repository's `render.yaml` describes a separate Blueprint service/database configuration, but this is not proof that the existing live service has been provisioned from that Blueprint.

No Render settings, production database, customer records, or deployment were changed.

### Updated release decision

**NO-GO for production deployment remains in force.** The previous release head has green CI and dependency-audit checks, but the new AI egress hardening still needs exact-head CI. CodeQL alert-by-alert triage, production database provisioning and restore verification, shared cache, durable storage, email/SMS, payment merchant onboarding and end-to-end sandbox verification, and a controlled Render staging deployment remain open. No live money movement or production migration is enabled.


### Production shared-cache fail-closed setting

The production configuration now requires Redis/Valkey through `REDIS_URL` by default. If a production deployment starts without a shared cache, Django refuses startup instead of silently using process-local cache for authentication and AI-agent rate limits. Local development can continue using the in-memory cache, and developers can opt into Redis locally. This is intentional: configure a private shared cache before production deployment.

Regression coverage verifies that production cannot disable the shared-cache requirement through the environment flag, while local development remains usable without Redis.

Implementation commits:
- Production shared-cache requirement: `8f351cb110aa2d4e996320117a7105b2ff419495`
- Regression tests: `070967d013ef8fa4bd81f08f3d0fb5118ed18151`
- Local environment example: `8e374b0868c6c6995814241f46accc08f02337ef`

The AI provider redirect protection and per-user AI agent request throttling are also present on this branch. The exact current head is `8e374b0868c6c6995814241f46accc08f02337ef`; fresh Django CI and security workflow results are required before these latest changes can be marked passed.


### Render Blueprint build-script permission correction

A repository tree inspection found that `render.yaml` invokes `./build.sh`, but Git stored that script with mode `100644` (not executable). This would cause a Blueprint build to fail before running the build steps. The file mode is now `100755`; its script contents were not changed. The Git tree was re-read and confirms the executable bit.

Commit: `bc8de088f939c8bb1b7b0ce7cfd064b713744d1d`.

This corrects the Blueprint script permission only. It does not change the existing Render service's build command, branch, database, environment, or deployment state.


### Production database fail-closed control

The settings previously allowed a production process to fall back to local SQLite when `DATABASE_URL` was missing. That could create an ephemeral or split-brain database on hosted instances. Production now refuses startup unless a managed PostgreSQL `DATABASE_URL` is configured. SQLite remains available only when `DEBUG=True` for local development. Regression tests cover both paths.

Implementation commits:
- Production PostgreSQL requirement: `983674f8a08b31b558ef14942587f96fb04bd053`
- Production database configuration tests: `2c46053e48b00a5f44f677385aa95972e3a436aa`
- Settings cleanup: `ffdb707f1477f0b9e3df9ecd5a5698498a171470`
- Environment example clarification: `986ec9414fb0e356ce956512b204c34a721a0c20`

This intentionally blocks production startup until the database is configured. The existing Render workspace had no PostgreSQL instance when inspected, so no attempt was made to start or migrate the live service.


### Render Blueprint now declares its required production safeguards

The Blueprint now explicitly requires a private `REDIS_URL` (Render prompts for it as an unsynchronised secret) and sets `ETG_REQUIRE_SHARED_CACHE=true`. It also explicitly keeps live money, customer media storage/scanning and private trade storage/scanning disabled. No Redis resource or paid service is created by this change; the owner must provision a suitable private Redis/Valkey service and supply its connection URL in Render before the Blueprint can start successfully.

Commit: `81d1bd07e9271dca7c87d340c0f52edf4115153f`.

This is repository configuration only. It does not update or deploy the existing Render service.


### Production database engine enforcement

The production database guard now validates the URL scheme and rejects SQLite URLs even when a non-empty `DATABASE_URL` is supplied. Production accepts PostgreSQL URL schemes only; local `DEBUG=True` development keeps its SQLite fallback. Tests cover missing URL, SQLite rejection and PostgreSQL acceptance.

Commits:
- Database engine enforcement: `9084f58b9a9289ee8e5e220909cea0b7eb8ae718`
- Regression tests: `1d18260f59455e407f01ae747a2a2b77370fba83`


### CI and CodeQL now exclude the tracked local virtual environment

The repository tree contains a large tracked root `venv/` directory. It is generated third-party runtime content, not application source; checking it out for every workflow inflated CI and caused CodeQL to analyse dependency code as if it were first-party source. The Django CI and both security-workflow checkout steps now use sparse checkout to include the repository root while excluding only `/venv/`. The application, tests, requirements, configuration, migrations and documentation remain included. The tracked virtual environment and legacy database were not deleted or modified.

The security workflow also archives the CodeQL SARIF report for seven days so individual findings can be inspected and remediated rather than relying only on a green scan-job status.

Commits:
- Django CI sparse checkout: `ec1baa4530cd95262fbdaf9059ca3b9228667c84`
- Security/CodeQL sparse checkout and SARIF artifact: `342f192021bd982d7c802faba8045a8cc693d0c0`

The latest exact-head CI and CodeQL runs must complete before these workflow changes are reported as verified.


## Final verification update — 31 December 2026

Verified code revision: `5850a35ba09d33cb2b8bef60848d864ab82eca78`.

### Automated verification

- Django CI: **PASS** — 1,480 tests passed in 360.686 seconds.
- Django system check: **PASS**.
- Installed dependency consistency: **PASS**.
- Migration-file check: **PASS**.
- Production static asset collection: **PASS**.
- ETG Security Checks: **PASS**.
- CodeQL v4: **PASS** — the archived Python SARIF report contains zero findings.
- Python dependency vulnerability audit: **PASS**.
- CodeQL SARIF is archived as a seven-day workflow artifact for review.

### Security and reliability work included

- CSRF enforcement on public registration and login.
- AI provider administration limited to the AI-automation owner role; provider credentials must reference dedicated `ETG_AI_PROVIDER_*` environment variables.
- AI request URLs are rebuilt from server-owned allowlisted hosts and a fixed API path; redirects are disabled.
- AI agent gateway remains read-only and is rate-limited.
- User-controlled byte-range parsing is length-bounded and no longer relies on the vulnerable regular expression.
- Raw exception details are no longer returned from the CodeQL-identified API error paths.
- Staff actions are division-scoped across AI automation, advertising, finance, media moderation, Global Trade, Customer Care and QR verification.
- Trade evidence upload/retrieval and media operations require the correct supervisor scope; verified-seller requirements are covered by tests.
- Production refuses to start without a valid PostgreSQL URL and shared Redis/Valkey cache. SQLite and local cache remain for development; static-only image builds have a narrowly scoped exception.
- Render build script is executable (`100755`); Blueprint requires a private Redis URL and keeps live payments and private media/trade integrations disabled by default.
- CI excludes only the tracked root `venv/` from workflow checkouts; the local virtual environment itself was not deleted. CI uses supported Node 24 action releases and deduplicated pull-request checks.

### Data protection verification

- The PR has 622 changed files, with zero removed or renamed files.
- `db.sqlite3` and `django.log` have the same Git blob hashes on `main` and the release-review branch.
- No production database migration, data deletion, payment movement, or production deployment was performed.

### Outstanding before production release

1. Provision durable managed PostgreSQL with backups and a tested restore; the connected Render workspace had no PostgreSQL instance when checked.
2. Provision private Redis/Valkey and set the required `REDIS_URL` in Render.
3. Configure production `SECRET_KEY`, host/CSRF settings, email/SMS provider credentials and other secrets through Render's secret controls.
4. Complete payment merchant onboarding and sandbox reconciliation; keep live money movement disabled until authorised and verified.
5. Configure private media/trade object storage and malware scanning; these integrations remain disabled.
6. Implement and test staff MFA/WebAuthn/passkey enforcement. Existing OTP/QR flows do not constitute a completed WebAuthn deployment.
7. Deploy to a staging service, run smoke tests and restore tests, then obtain explicit production deployment approval.

The existing Render service still targets `main`, is on the free plan and has not been modified. PR #2 remains a draft release-review PR; do not merge it or deploy production until the outstanding infrastructure and operational gates are completed.

The CI and security results above apply to verified code revision `5850a35ba09d33cb2b8bef60848d864ab82eca78`; this handover update changes documentation only.
