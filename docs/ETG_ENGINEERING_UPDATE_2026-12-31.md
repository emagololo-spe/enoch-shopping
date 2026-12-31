# ETG Engineering Update — 31 December 2026

**Repository:** `emagololo-spe/enoch-shopping`  
**Branch:** `etg-release-review-2026-12-31`  
**Current head:** `bad5c976450b66e21eadd1adddd77dd19cb1a5d3`  
**Draft review:** https://github.com/emagololo-spe/enoch-shopping/pull/2

## Completed and verified on the current code

GitHub Actions run [52900495682](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52900495682) completed successfully against the current PR head. Its Django job completed all setup and validation steps and reports:

- Django system check — passed.
- Dependency consistency — passed.
- Migration-file check — passed.
- Production static asset collection — passed.
- Automated Django tests — **1,449 passed**, zero failures, approximately 351 seconds.

The same code changes were also tested on code commit `e951637166bc8962332f2a89ba68630b6d804b55` by run [52900463199](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52900463199), which also succeeded.

The test log contains a Django `UnorderedObjectListWarning` for the user-account pagination queryset. It did not fail CI, but stable ordering should be added before treating pagination behavior as fully polished.

## Security workflow

Run [52900495678](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52900495678):
- CodeQL source analysis — **passed**.
- Python dependency vulnerability audit — **failed** because requirements resolve Pillow 13.0.0, flagged as CVE-2026-137940. pip-audit reports no fix version.

This finding remains a release gate. Do not suppress the audit or select an unverified Pillow build. Recheck the upstream advisory and installable package metadata before changing the dependency.

## Security and application work included

- Registration throttling is keyed by client IP even after the registration endpoint logs a user in. Regression test cache state is cleared between registration test cases.
- Login, OTP request/confirmation, and customer QR operations have explicit rate limits.
- OTP confirmation serializes at account level and validates exactly six ASCII digits.
- QR verification rejects non-text and oversized payloads; QR revocation is serialized against QR creation.
- ETG dashboard financial aggregates are calculated only for Group Owners and authorized Finance viewers, not merely hidden in templates.
- Direct legacy advertiser/admin media inputs are disabled until the private quarantine and scanning workflow is connected.
- Payment collection and payout remain gated; no live payment or transfer was performed.

## Remaining production blockers

1. **Pillow audit:** CVE-2026-137940 remains unresolved by a verified installable patched release.
2. **Shared throttling cache:** `users/throttles.py` uses Django's configured cache. Without a shared Redis/Valkey cache in production, limits may be per-process and inconsistent across multiple Render workers. Configure and test a shared cache before relying on these limits as a global abuse-control boundary.
3. **Pagination warning:** add deterministic ordering to the affected user queryset and regression-test stable pagination.
4. **Durable media:** provision private object storage and malware scanning before enabling uploads; Render local filesystem is not durable storage.
5. **Email/SMS:** configure and verify delivery providers before production OTP delivery.
6. **Payments:** provider credentials, signed callbacks, reconciliation and explicit owner authorization are still required before live collection or payout.
7. **Operations:** confirm Render environment variables, database backup/restore, monitoring, and production host configuration.

## Release decision

**NO-GO for production deployment and merge at this stage.** The application test suite is green, but the dependency audit and production infrastructure gates remain open. PR #2 remains a draft. No merge, deployment, production migration, legacy database mutation, live payment activation, or external publication was performed.

The current CI validates the code in GitHub Actions; it does not prove that Render, real email/SMS providers, private storage, payment callbacks, or production data are configured and operational.


## Follow-up implementation — shared cache and pagination — 31 December 2026

The latest successful CI log was reviewed for all `UnorderedObjectListWarning` entries. It identified three affected paginated API querysets: shipping shipments, public shipping zones, and the ordinary-staff user profile list.

Implemented on the review branch:
- Added deterministic ordering to the shipping zone list (`name, pk`).
- Added deterministic ordering to shipment lists (`-created_at, -pk`) for both logistics viewers and customers.
- Added deterministic ordering to the self-only user queryset (`-date_joined, -pk`).
- Added regression tests that convert Django REST Framework's unordered-pagination warning into a test failure for the affected endpoints.
- Added `config/cache.py` to select Django's built-in Redis cache when `REDIS_URL` is configured, while retaining a named local-memory cache for development.
- Added the `redis` Python client dependency.
- Added `ETG_REQUIRE_SHARED_CACHE=true` as a production fail-closed option: when enabled, startup rejects a missing `REDIS_URL`. A valid `redis://` or `rediss://` URL selects Django's RedisCache backend with connection timeouts, health checks, and an ETG key prefix.
- Added unit tests for local cache selection, Redis URL selection, and rejection of invalid cache schemes.

**Configuration required before production:** Provision a private Redis/Valkey instance, set `REDIS_URL` using the provider's TLS URL where available, and set `ETG_REQUIRE_SHARED_CACHE=true`. Verify connectivity and throttling behavior in the deployment environment before relying on cross-worker limits. No Redis service has been provisioned or connected by this code change.

## Pillow advisory recheck — 31 December 2026

The upstream and package-index evidence was rechecked. The vulnerability is described as affecting Pillow before 13.1.0, but the PyPI project page still lists 13.0.0 as its latest published release; 13.1.0 appears as development documentation rather than a published installable release. Therefore the dependency was not changed to a version that cannot be verified as installable. Keep the dependency audit gate open until a fixed release is actually published and pip-audit confirms it is clean. The issue is specific to ImageMath integer division/modulo on crafted mode-I TIFF data; this narrows the known trigger conditions but does not replace a vendor fix.

References:
- [PyPI Pillow release metadata](https://pypi.org/project/pillow/)
- [GitHub security advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- [Red Hat vulnerability analysis](https://access.redhat.com/security/cve/CVE-2026-137940)

**Validation:** The cache, pagination, and dependency changes are committed to the draft review branch. A fresh GitHub Actions run is required for the new head; no pass is claimed until that run completes.


## Final CI correction — 2026-12-31

The first validation of the Redis/pagination follow-up reached 1,323 tests but the suite ended with two test-module import errors: `UnorderedObjectListWarning` was imported from Django REST Framework. The warning class is provided by `django.core.paginator`. Both `users/tests.py` and `shipping/tests.py` now import it from the correct Django module. A fresh full Django CI run and security workflow were triggered from the corrected branch head; their results must be checked before release. This correction changes tests only and does not alter production data or application behavior.

The Pillow CVE remains an upstream dependency finding: the published PyPI release remains affected and available advisory sources do not identify a verified PyPI fixed release. Do not suppress the audit or install an unofficial build. The known vulnerable ImageMath path is not used by the application's image processing code, but the dependency audit remains a release gate until an upstream fix is published and verified.


## Corrected-head validation results — 31 December 2026

Validated branch head: `d32acff011c7e59de9c3cf24e24106ec237766ae`.

- Django CI run [52918021530](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52918021530): **PASS**. Django system check, dependency consistency, migration-file check, production static asset collection, and automated tests all completed successfully. The test log reports **1,453 tests, OK**, with no failures.
- CodeQL analysis in security run [52918021528](https://github.com/emagololo-spe/enoch-shopping/actions/runs/52918021528): analysis job **PASS** and results uploaded. A successful analysis job is not a clean security bill of health: the earlier PR analysis reported 34 new alerts (1 critical, 1 high, 32 medium). Individual alert details have not yet been retrieved and remediated; treat this as an open release blocker.
- Python dependency audit in the same security run: **FAIL**. `pip-audit -r requirements.txt` reports Pillow 13.0.0 affected by CVE-2026-137940, with no verified fixed PyPI version available in the advisory metadata. Do not suppress the audit or install an unofficial/unverified build.

The full test pass verifies the latest code head in GitHub Actions only. It does not verify Render production configuration, shared Redis connectivity, private durable object storage, email/SMS delivery, live payment providers, or restore readiness. PR #2 remains draft and the release decision remains **NO-GO** until the security alerts and dependency finding are resolved and production gates are independently verified.
