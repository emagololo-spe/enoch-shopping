# ETG Release Gate Status — 2026-12-31

**Repository:** `emagololo-spe/enoch-shopping`  
**Working branch:** `solid-invention`  
**Verified head:** `806d32c1fd0b7e6015612194ef58f5026709e2ba`  
**Release decision:** **NO-GO for merge or production deployment.**

This report records verified GitHub Actions and pull-request metadata. It does not certify the live Render service, production database, DNS, merchant accounts, or payment callbacks.

## 1. Automated validation completed

The Django CI run `52893827309` completed successfully on the verified head.

- Django system check: passed.
- Installed dependency consistency: passed.
- Migration-file check: passed.
- Production static asset collection: passed.
- Automated tests: **1,436 passed**, completed in approximately 303 seconds.
- CodeQL source analysis in security run `52893827331`: passed.

The CI test log ended with `Ran 1436 tests` and `OK`.

## 2. Open security gate: Pillow

The Python dependency vulnerability audit failed because the locked environment contains Pillow `13.0.0`, flagged as **CVE-2026-137940**.

The upstream GitHub advisory currently lists no patched Pillow release. The issue is specific to ImageMath integer division/modulo on signed 32-bit image data when the divisor is -1; it can crash the process. Current source inspection did not identify first-party ETG use of `PIL.ImageMath`, which narrows the apparent attack path but does not clear the dependency finding.

Do not downgrade Pillow, suppress the audit, or claim this is fixed. Recheck the upstream advisory and move to a verified patched release when one is published. Until then, retain this as a documented release gate and avoid adding ImageMath operations to untrusted-image processing.

## 3. Pull request #1 is not reviewable or safe to merge as-is

PR #1 remains open and unmerged. Its current metadata reports:

- 43,436 changed files.
- 3,946 commits ahead of `main`.
- 89,357 additions and 6,875,343 deletions.
- The first 3,000 returned changed paths include 2,384 paths under `venv/`; inspection of an exact file patch confirms these are **deletions from `main`**, not virtual-environment files being added by the new branch.
- `db.sqlite3` is marked **removed** in PR #1; `django.log` and the tracked virtual environment are also present on the `main` base tree and absent from the `solid-invention` snapshot.

This is largely a large cleanup diff against legacy artifacts, but the PR's 43,436-file size and 3,946-commit history make review unnecessarily difficult. The database deletion must still be checked against the legacy-data retention and backup plan before merge; this report does not inspect or alter database contents. A `.gitignore` rule does not untrack files already committed.

### Clean draft review branch created

A new branch, `etg-release-review-2026-12-31`, was created directly from `main` with the current application source snapshot as a single commit. It deliberately preserves the legacy `db.sqlite3`, `django.log`, and `venv/` entries inherited from `main`, so this feature-review PR does not delete them. Its draft PR is #2, currently reporting one commit and 615 changed files. The existing PR #1 and `solid-invention` branch were left untouched.

PR #2 CI is running on its exact head (`6b0fe3fe94952527466797dab2354ba07a58046f`): Django CI run `52895044990` and security run `52895044950`. Wait for these results before treating the new branch as validated. Keep legacy artifact cleanup as a separate, backed-up change. Do not merge either PR until the database retention decision and Pillow audit blocker are resolved.

## 4. Production safeguards

No merge, Render deployment, production migration, database deletion, live payment activation, real-money transfer, or external publication was performed.

Before release, the owner must verify:
1. A restorable backup and retention location for the legacy SQLite data, and the authoritative production database.
2. A clean, reviewable application PR; the current draft #2 preserves legacy runtime artifacts, and any later removal of them must be a separate, backed-up change.
3. A vendor-fixed Pillow version and a passing dependency audit.
4. Render environment, hostname, database, storage, email/SMS, and monitoring configuration.
5. Payment-provider sandbox callbacks, reconciliation, and explicit owner authorization before live collection or payout.

## 5. Verified references

- Django CI run: https://github.com/emagololo-spe/enoch-shopping/actions/runs/52893827309
- Security checks: https://github.com/emagololo-spe/enoch-shopping/actions/runs/52893827331
- Original PR #1: https://github.com/emagololo-spe/enoch-shopping/pull/1
- Clean draft PR #2: https://github.com/emagololo-spe/enoch-shopping/pull/2
- Original working branch: https://github.com/emagololo-spe/enoch-shopping/tree/solid-invention
- Clean review branch: https://github.com/emagololo-spe/enoch-shopping/tree/etg-release-review-2026-12-31
- Upstream advisory: https://github.com/advisories/GHSA-rr9w-vmjp-9cg9

## Follow-up security hardening — 31 December 2026

The release-review branch received an additional account-verification pass after the original gate review:

- Public registration is throttled to five attempts per hour per client IP.
- Malformed login credential types are rejected with a controlled client error.
- ETG staff invitation acceptance rejects non-text and oversized bearer tokens; invitation issuance now validates email, division, role, and lifetime input types.
- OTP consumption now locks the selected code row within a transaction and rejects non-text OTP values without attempting a digest operation.
- OTP issuance serializes per-account requests before applying the issuance cap.
- Customer QR rotation serializes operations on the account row so concurrent refreshes do not intentionally leave multiple active credentials.
- Regression coverage was added for malformed invitation tokens, malformed OTP input, and QR rotation.

**Validation status:** These latest changes are committed to the release-review branch, but a completed CI run for the latest head has not yet been observed. Do not treat these new tests as passed until the exact head is tested.

**Still open:**
- Dependency audit failure for Pillow 13.0.0 / CVE-2026-137940; keep the dependency gate visible until a verified patched distribution is available and CI confirms it.
- Production shared cache must be configured for cross-worker DRF throttling.
- Email/SMS provider credentials and delivery tests remain environment-dependent.
- Durable private object storage and malware scanning must be configured before media upload is enabled.
- Payment provider credentials, signed callbacks, reconciliation and owner approval remain prerequisites to live money movement.
- No production migration, deployment, live payment activation or customer-data mutation is authorized by this review branch.

- A follow-up inspection found that several DRF throttle classes declared a `rate` attribute but did not override DRF's `get_rate()`; those limits could therefore be inactive unless separately mapped in settings. The throttle classes now explicitly return their declared rates, and login, OTP request/confirmation, QR rotation/revocation, and QR verification endpoints have scoped limits. Regression tests cover login and OTP request enforcement.

## Dashboard financial-data isolation — 31 December 2026

A further access-control review identified that the ETG dashboard template hid group sales totals from unscoped staff, but the view still calculated those sales and customer-growth aggregates and placed them in the response context. The view now calculates those aggregates only for Group Owners and staff with Finance viewer access. Unscoped staff receive empty sales rows, zero customer aggregates, and no customer-growth percentage. A regression assertion was added to the existing finance-access test.

This is a defence-in-depth improvement: hiding a value in the template is not treated as sufficient when the value can be omitted from the restricted response entirely.

**Latest implementation commits:** `3fbd21b487eb3ca850e61c774e8ace1d2704362e` and `2a3dfdc5bd260514235d1fd3e1713c5e67852615`.

**Validation:** GitHub Actions for this latest head has not yet returned a visible run. The code and regression test are committed, but the change is not reported as tested or passed until CI completes.

## OTP and QR input-validation follow-up — 31 December 2026

A source-level review of the latest verification changes caught and corrected an OTP-consumption timestamp initialization issue before treating the work as validated. The OTP lookup now initializes its current-time boundary before querying for an unexpired code.

The QR verification endpoint now rejects non-text and oversized payloads before parsing or hashing them. Customer QR revocation also serializes against QR creation by locking the account row within a transaction. Regression tests were added for malformed and oversized QR payloads.

**Implementation commits:** `566029fc8262f588d5ee3543add9857b414de8f7`, `32e6c014b267853e9f71d9d5a258132b8ce09626`, and `4a8d1a485f5d9a55818a1dd00d866a2fd2b3dabd`.

**Validation:** New CI is required for these latest changes. No test pass is claimed until the exact branch head completes Django CI.

## OTP concurrency and strict code-shape validation — 31 December 2026

A further verification review now serializes OTP confirmation at the account level as well as locking the selected OTP row. This reduces the chance that simultaneous confirmations race across multiple outstanding codes. OTP values must now be exactly six ASCII digits before digest comparison; malformed objects, overlong strings and non-ASCII numerals are rejected. Regression coverage was extended for those invalid formats.

**Implementation commits:** `e7b197552a86957d62b180f0ef9c79bb43225c37` and `448427be9c1bccac72ce326a5bd0402506878c5e`.

**Validation:** Awaiting GitHub Actions for the newest branch head. No latest-head test pass is claimed.


## Registration throttle regression correction — 31 December 2026

The first complete CI run on the strict OTP/QR head executed **1,449 tests and exposed four registration-test failures**. The failures showed that the public registration throttle inherited DRF's anonymous-only behavior: a successful registration logs the new user in, after which subsequent registration attempts from the same client were no longer counted. Other registration test cases also shared the test cache and could inherit the rate-limit state.

The registration throttle now uses a client-IP cache key regardless of authentication state, so creating an account and receiving a session does not bypass the per-IP registration limit. Registration test setup clears the shared test cache to keep each test isolated. The existing six-request regression test verifies five accepted attempts followed by a throttled request.

**Correction commits:** `961853d7a6c211db821198cd1aeb32aa44f446d5`, `dab6c60fbc4a5b1e6448e575ffcc9510aa984363`, and `e951637166bc8962332f2a89ba68630b6d804b55`.

**Validation:** A fresh CI run is required for these corrections. The prior run's four failures are not represented as passing.

**Pillow status rechecked 31 December 2026:** GitHub's reviewed advisory still lists no patched versions for CVE-2026-137940. Do not change the Pillow lower bound to an unverified version or suppress the finding. Keep the audit as a release gate until the upstream advisory and an installable distribution confirm a fixed release. [GitHub advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
