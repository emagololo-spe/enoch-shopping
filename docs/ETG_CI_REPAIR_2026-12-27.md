# ETG CI repair — 2026-12-27

## Health Centre authorization regression

The full GitHub Actions test run on commit `a7ed411532c3924719b8baa4c5bd004ace135eb3` ran 758 tests and had one failure: `test_marketplace_customer_cannot_open_health_centre`.

The implementation deliberately distinguishes:
- Unauthenticated visitors: redirect to the ETG staff login route.
- Authenticated users without an ETG operations scope, including marketplace customers and ordinary staff: return HTTP 403.
- ETG superusers, Infrastructure supervisors and Business OS owners: may view the read-only Health Centre.

The failing customer test still expected a redirect (302), contradicting the established authenticated-user denial policy and the ordinary-staff 403 test. Updated the test to expect 403. The view authorization was not weakened or changed.

The staff-directory privacy regression test passed in the same full-suite run. Django system checks and migration-file checks passed. The corrected test must pass in GitHub Actions on the new commit before the repair is considered verified.

No production database, migration, deployment, payment configuration or external integration was changed.
