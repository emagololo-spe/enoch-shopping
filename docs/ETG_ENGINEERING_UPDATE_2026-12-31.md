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
