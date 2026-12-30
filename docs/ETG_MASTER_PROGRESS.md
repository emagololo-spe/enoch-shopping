## Full-system completion register — 2026-12-27

Created `docs/ETG_FULL_SYSTEM_COMPLETION_REQUIREMENTS.md` as the master acceptance register for all ETG delivery gates: source/data safety, ETG identity and Business OS, Enock Shopping, finance, divisions/products, security/reliability, and launch readiness. The existing dashboard image-parity checklist remains the detailed visual reference. Each requirement must be verified end-to-end and on the exact CI-passing commit; external dependencies remain clearly labelled. Current known blockers and no-production-change safeguards are recorded in the register.

# ETG Master Progress

## Current implementation phase

Phase 1 — Foundation and protection. Current-app migration baseline is
generated and verified against an isolated fresh SQLite database. Legacy
database upgrade/import remains blocked pending backup and conflict decisions.

## Audit update — 2026-12-24

Deployment/build migration execution is now gated. `build.sh` performs
`makemigrations --check --dry-run` and only runs `migrate --noinput` when
`ETG_RUN_MIGRATIONS=true`; Render explicitly sets the gate to `false`.

### Findings

- The project is a Django 5.2 application. Its current Django app labels include
  `users`, `sellers`, `catalog`, `cart`, `orders`, `reviews`, `messaging`,
  `localization`, `payments`, `shipping`, and `notifications`.
- At audit start, only `shipping/migrations/0001_initial.py` contained current
  project migration operations. Current-app initial migrations have now been
  generated for all installed apps with models.
- `shipping/migrations/0001_initial.py` depends on
  `("orders", "0001_initial")` and `("users", "0001_initial")`. Both nodes
  now exist as real generated migrations. No historical current-app orders
  migration was recovered; the new file represents current model state.
- The remote history does contain the removed legacy
  `shop/migrations/0001_initial.py`. It is not a substitute for either missing
  migration: it has a different app label and belongs to the old `shop_*`
  schema. The legacy `shop` source is absent from the current checkout.
- Local `db.sqlite3` is tracked, has `shop_*` tables, and records 17 applied
  migrations under the old `shop` label (`0001_initial` through `0017_faq`).
  It contains existing records, including 3 users, 7 products, 1 order,
  2 carts, and other customer, commerce, and account data. Only the old
  `shop.0001_initial` file was found in the pre-deletion Git tree; the later
  recorded migration files are not present in that tree. The current models
  instead target new tables such as `users_user`, `catalog_product`, and
  `orders_order`, so the legacy records are not represented by the current
  application schema.
- No `DATABASE_URL` is configured in this environment and `psql` is
  unavailable. The Render Blueprint declares a managed PostgreSQL database,
  but its live state, migration ledger, and data could not be queried. No
  conclusion about production migration state is possible from this audit.
- The local Git checkout is shallow and contains only commit
  `892a37b89ec366dec35086e963ae6b89f6846f5b`; remote GitHub history was
  inspected read-only to check for the missing migration.

### Root cause and impact

The current marketplace apps were introduced without their real initial
migrations, while a shipping migration was added with dependencies on two
migrations that were never committed. This is a broader incomplete migration
baseline, not merely one missing orders file. Existing SQLite business data is
present and remains untouched, but the current app models do not map to its
legacy `shop_*` tables. Running migrations without an explicit data plan could
create a second, empty schema and leave legacy data inaccessible to the
application. Production PostgreSQL impact remains unknown.

### Files and records examined

- `config/settings.py`
- `*/migrations/*.py` for project apps
- `shipping/migrations/0001_initial.py`
- `orders/apps.py`, `users/apps.py`, and other app labels
- `db.sqlite3` schema, row counts, and `django_migrations` records (read-only)
- Local Git refs/history and remote GitHub migration-file history (read-only)
- `render.yaml` database configuration

### Diagnostics

- `manage.py check`: passed, no issues.
- `manage.py showmigrations --plan`: blocked with
  `ValueError: Dependency on app with no migrations: users`.
- `manage.py migrate --plan`: blocked with the same missing-users-migration
  error; no migration was run.
- `manage.py makemigrations --dry-run --check`: blocked with
  `NodeNotFoundError`, because `shipping.0001_initial` depends on missing
  `orders.0001_initial`.
- `manage.py check --deploy` under the audit's `DEBUG=True` environment:
  reported six deployment-security warnings (debug mode, insecure audit-only
  secret, and unset deployment-only HTTPS/cookie settings); no configuration
  errors. This is not a production-settings assessment.
- `manage.py test commissions` against an isolated temporary SQLite URL:
  failed before tests ran because `commissions` is not in `INSTALLED_APPS`.
- No production database or external provider was contacted. No migrations,
  database writes, data transformations, or Git history changes were made.

## Recommended recovery sequence — approval required before database changes

1. Confirm the owner and deployment status of the Render PostgreSQL database;
   arrange read-only access for inspection. Do not run migrations against it.
2. Make verified, restorable backups of every database in scope. For SQLite,
   use a consistent SQLite backup and record a checksum. For PostgreSQL, take
   a managed snapshot or verified `pg_dump`; test restoration to an isolated
   database.
3. Recover and inventory the legacy `shop` schema and all migration history
   available from database records and GitHub. Compare table/column schemas,
   foreign keys, row counts, and representative relationships with the current
   models. Establish an explicit mapping for users, products, orders, and
   related records before moving data.
4. In an isolated worktree and disposable database, generate and review
   non-empty initial migrations for every installed app from the current
   models. Resolve migration ordering so real `users` and `orders` initial
   migrations exist before shipping depends on them. Do not create empty
   migrations or fake applied records.
5. Verify the complete graph and run migrations only on a disposable fresh
   database. Separately rehearse any legacy-data import against a restored
   backup, checking row counts, relationships, and application behavior.
6. Present the migration files, backup/restore evidence, data mapping, and
   deployment plan for explicit approval before changing any existing or
   production database.

## Outstanding tasks and limitations

- No migration repair or legacy-data conversion has been implemented.
- Production PostgreSQL status and data are unverified.
- Full source history is not present in this shallow checkout.
- No historical current-app `orders` migration exists in Git; the generated
  initial migration represents current model state, not a recovered file.

## Migration and legacy-data recovery plan — 2026-12-24

A complete planned recovery report is in
`docs/ETG_MIGRATION_RECOVERY_REPORT.md`.

Key findings:

- Legacy `shop_*` tables form a working old schema and include core business
  records. Current models do not read those tables directly.
- User IDs 1 and 2 share a legacy email; both have `is_verified=False` and
  non-null verification tokens. Historical model source identifies this flag
  as email verification, so neither account has a previously verified email
  in the available records. No evidence establishes ownership. Both are
  `PENDING_IDENTITY_REVIEW` in the recovery plan only; no database fields or
  password-recovery behavior were changed.
- Preserve IDs 1 and 2 and all related records. Do not merge, delete, rename
  or overwrite either account. Keep shared-email recovery from authorizing
  both accounts; after human verification, retain the email only for its
  verified owner and require an independently verified replacement for the
  other account. Hold unresolved records in restricted source/staging; no
  address was invented.
- No password-reset implementation was found in current `users` or `config`
  Python modules, and no recovery behavior was changed. Enforce the
  shared-email restriction before enabling recovery for transferred accounts.
- Relationship counts for the three accounts and handling steps are in
  `docs/ETG_MIGRATION_RECOVERY_REPORT.md` and
  `docs/ETG_LEGACY_DATABASE_MIGRATION.md`.
- Legacy migration names recorded in `django_migrations` do not match migration
  source files found in GitHub history. The 0001 legacy migration and alternate
  0002-0009 source files are recoverable, but the 17-name ledger sequence
  cannot be reconstructed completely from available source history.
- The source legacy migrations should not be restored as current migrations:
  they describe a deleted `shop` application and may conflict with the current
  custom user model.

Generated current-model migrations for users, sellers, catalog, orders, cart,
reviews, messaging, localization, payments, notifications and commissions.
Django split circular relations across initial and add-field migrations.
`shipping.0001` was not edited. `commissions` is now registered and its existing
ledger model has a real `0001_initial` migration. `advertising` remains outside
`INSTALLED_APPS`.

Verification on a fresh disposable SQLite database:

- `manage.py check`: passed.
- `makemigrations --check --dry-run`: passed, no changes detected.
- Full migration graph: applied successfully.
- SQLite `integrity_check`: `ok`.
- SQLite `foreign_key_check`: zero rows.
- Legacy `db.sqlite3` checksum after diagnostics:
  `d545f595637b5989e2f6b30d19bf10236c97fbde60d332129688609cff8357c9`.
- No migration was run against `db.sqlite3`; no PostgreSQL connection was
  configured or tested.
- A disposable backup-copy upgrade rehearsal was blocked before changes:
  `admin.0001_initial` is recorded applied before its current dependency
  `users.0001_initial`. The temporary copy was removed. Keep the legacy DB as
  the source and apply current migrations only to a new target; do not fake or
  rewrite the applied history.
- The full Django test suite now passes on a disposable SQLite database:
  2 tests discovered and passed. A fresh migration run passed; SQLite
  `integrity_check` returned `ok` and `foreign_key_check` returned zero rows.
  No PostgreSQL configuration or `psql` was available.
- The user approved an identity-preserving policy for shared legacy email:
  preserve both accounts and IDs, verify ownership, retain the address only on
  the verified account, require a verified replacement for the other, and
  hold unresolved accounts and dependent rows in restricted recovery with an
  audit mapping. Legacy user ID 3 also has an empty email and must not receive
  an invented address; detailed relationship counts are in the recovery
  report.
- Deployment migration execution is gated: Render sets
  `ETG_RUN_MIGRATIONS=false`, and `build.sh` only runs migrations when that
  environment variable is explicitly `true`. No migration or deployment was
  triggered against a production database.

The exact remaining sequence is documented in
`docs/ETG_MIGRATION_RECOVERY_REPORT.md` and
`docs/ETG_LEGACY_DATABASE_MIGRATION.md`. Existing-database upgrade and data
transfer require checksummed backups, explicit duplicate-email/status mapping,
restored-database rehearsal, and separate approval.

## Follow-up — 2026-12-24

- Verified commit `52b2ad53fa254c131d15b8c575f7030f131aa553` on
  `emagololo-spe/enoch-shopping`, branch `solid-invention`. The local worktree
  was clean at the start of this follow-up.
- Re-ran `manage.py check`, `makemigrations --check --dry-run`, and
  `manage.py test commissions`: all passed; the commission suite had 2 tests
  before the follow-up change.
- Confirmed `db.sqlite3` remains tracked with SHA-256
  `d545f595637b5989e2f6b30d19bf10236c97fbde60d332129688609cff8357c9`;
  no database changes or legacy transfer occurred.
- Commission ledger entries now require an explicit rate instead of silently
  defaulting to 5%. Tests cover the required rate, duplicate prevention, math,
  and an explicit 0% agreement. Added migration
  `commissions.0002_alter_commission_commission_rate`.
- After the commission change, all 4 commission tests pass and
  `makemigrations --check --dry-run` reports no model changes.
- Remaining migration blockers: the legacy database's historical migration
  ledger is inconsistent with the current custom-user dependency; in-place
  upgrade remains prohibited. Legacy identity IDs 1 and 2 are still unresolved,
  user ID 3 has no email, and dependent legacy rows remain untransferred.
  Production PostgreSQL is unavailable for inspection or validation.
- No test failures remain in the available suite. PostgreSQL, full restored
  backup upgrade and data-transfer rehearsal remain untested.
- Next steps: verify a restorable source snapshot and isolated target; define
  human-approved identity and role mapping; implement a dry-run-only transfer
  manifest with conflict/orphan checks before any apply path; rehearse with
  restored data. Do not enable production migrations or transfer unresolved
  identities.


## Follow-up engineering work — 2026-12-25

### Repository hygiene and runtime alignment

- Removed tracked `db.sqlite3`, `django.log`, and `venv/` from the current
  `solid-invention` branch tree. A fresh recursive tree inspection confirmed
  these paths are absent from the branch tip.
- Expanded `.gitignore` so runtime databases, logs, virtual environments,
  secrets, and generated files are ignored in future changes.
- Added `docs/ETG_SECURITY_CLEANUP_2026-12-25.md`. Earlier Git history still
  contains the removed blobs; history rewriting and any credential rotation
  remain separate security tasks.
- Aligned `.python-version` and the package Python range with the Python 3.12
  runtime declared by Render. GitHub Actions uses the maintained Python 3.12
  patch release rather than pinning to Render's exact patch version.

### Marketplace defects fixed

- Cart and checkout now query `Product.Status.ACTIVE`; the previous code
  queried a nonexistent `active` field and could fail at runtime.
- Platform-owned products can be checked out without dereferencing a null
  seller relationship.
- Cart quantity parsing now returns a validation response for non-numeric
  values, and creating a cart item no longer adds an unintended extra unit.
- Checkout validates the item payload and supported payment method.
- Client-submitted shipping and tax amounts are ignored. Both currently remain
  zero until ETG implements server-side shipping and tax calculation. Do not
  advertise final shipping/tax pricing until those rules are configured.

### Automated verification

- Added `orders/tests.py` for cart and checkout regressions.
- Added `users/tests.py` for user-role escalation protections.
- Added `.github/workflows/django-ci.yml` to run system checks, migration
  consistency checks, and the full Django test suite on pushes and pull requests.
- GitHub Actions run
  `51783450384` on commit `c0e9ea04e1357b05df9e080de6598a6af9793b54`
  completed successfully.
- Results: Django system check passed; `makemigrations --check --dry-run`
  reported no changes; all 12 discovered tests passed.

### Still not done

- The CI run used a fresh in-memory SQLite test database. It does not validate
  the Render PostgreSQL database or the legacy-data migration.
- No production database was accessed, no production migration was run, and
  no Render deployment was initiated.
- The database/log blobs remain in earlier Git history until a separately
  planned history cleanup is approved and coordinated.
- Shipping and tax calculation, provider payment verification, and the wider
  API permissions audit remain open.


### Additional order integrity protection

- Changed the order API to read-only for ordinary list/detail operations.
  Customers cannot use generic update endpoints to change shipping addresses,
  payment methods, or order status after checkout. Dedicated checkout and
  refund-request actions remain available.
- Added a regression test proving a customer cannot edit an order after
  checkout.
- GitHub Actions run
  `51783595673` on commit `0d0dd6561a5c2a5be35f26521b14b9d71161bf02`
  completed successfully: Django system check passed, migration consistency
  check passed, and all 13 tests passed.


## Follow-up security hardening — 2026-12-25

### Seller profile protection
- Seller profile API fields are now explicitly allow-listed. Seller ownership,
  verification status, commission rate, and timestamps are read-only.
- New seller profiles remain pending verification; API clients cannot approve
  themselves or set their own commission agreement.
- Sellers can update only their own profile. Added regression tests for
  self-verification, commission tampering, and cross-seller profile edits.

### Product ownership and moderation protection
- Product ownership, publication status, commission rate, and featured status
  are read-only through the seller-facing product serializer.
- Product seller-verification display now reads the actual
  `SellerProfile.status` field rather than a nonexistent `verified` field.
- Non-staff users cannot edit platform-owned products (which have no seller
  profile); this also prevents a null-seller permission-check error.
- Added tests for product ownership, moderation, and commission-field
  tampering.

### Verification
- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51784016391
  completed successfully on commit
  `cefe54c752ddd2c30bd2d94ab2a195e5794cf74d`.
- Django system check passed.
- `makemigrations --check --dry-run`: no changes detected.
- All 18 tests passed, including the new seller and product security tests.
- Tests ran against a fresh in-memory SQLite database. This is not a
  PostgreSQL or production-data validation.

### Next security work
- Review payment status reconciliation and ensure a provider-confirmed payment
  updates its order only after amount, currency, and provider transaction
  identity are verified. Webhooks remain fail-closed until provider-specific
  authentication is implemented.
- Continue the seller payout/commission lifecycle audit. Do not enable
  automated payouts until ledger reconciliation, approval controls,
  idempotency, and provider settlement evidence are tested.
- No production deployment or production database migration was performed.


## Payment and commission controls — 2026-12-25

### Payment reconciliation hardening
- Payment records are read-only through the public API; clients cannot change
  payment amount, provider reference, metadata, or status.
- Payment initialization now checks that the provider matches the order's
  selected payment method and that the order is still pending.
- Repeated initialization of an already-pending payment returns the existing
  attempt instead of starting another provider collection request.
- MTN MoMo status refresh now compares the provider-confirmed amount, currency,
  and external order reference against the stored payment before it can mark
  the payment successful and transition a pending order to paid.
- A mismatch or incomplete provider response leaves the payment and order
  pending for manual investigation.
- Provider webhooks remain fail-closed; no unverified callback can mark an
  order paid. Airtel and card status reconciliation are not yet implemented.

### Commission settlement controls
- Removed the admin shortcut that could mark commission entries paid without
  proof of settlement.
- Commission records are read-only in the admin change form; staff can approve
  pending entries for later settlement, but cannot use this screen to record a
  payout as completed.
- Automated payout execution remains disabled. The existing SellerPayout model
  still needs a reconciled ledger, settlement references, approval workflow,
  idempotency, and provider-specific evidence before real payouts.

### Tests added
- Added payment tests for repeated-initialization idempotency, matching and
  mismatched provider confirmations, fail-closed webhooks, and read-only API
  behavior.
- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51784530284
  was started for the payment test change. Final result must be checked before
  treating this change set as verified.
- No live payment credentials, provider endpoints, production database, or
  Render deployment were used.


### Final verification — payment hardening
- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51784704642
  completed successfully on commit
  `b1c973e40ba393b4d64f1d229e113bf449a69144`.
- All 24 automated tests passed, including the new provider idempotency test.
- Django system check passed and the migration consistency check reported no
  pending model changes.
- MTN MoMo collection now derives a stable provider transaction UUID from the
  payment's external reference, so retrying a request after an ambiguous
  network failure reuses the same transaction identifier.
- The commission admin screen no longer offers a manual "mark paid" shortcut.
  Payout settlement remains a separate, not-yet-enabled workflow.
- These tests ran against a fresh in-memory SQLite database and mocked provider
  calls. They do not certify live MTN, Airtel, Stripe, PostgreSQL, or Render.


## Financial reporting and group architecture — 2026-12-25

- Corrected the seller dashboard revenue snapshot: it now sums saved order-item
  unit price multiplied by quantity, and includes only paid, processing,
  shipped and delivered orders. Pending, cancelled and refunded orders are
  excluded. This is gross merchandise value for eligible orders, not the
  seller's post-commission payout balance.
- Added a dashboard regression test covering quantity multiplication and
  exclusion of cancelled orders.
- Added docs/ETG_GROUP_ARCHITECTURE_AND_ROADMAP.md to preserve the parent
  company vision and independent divisions: commerce/fintech, AI/software,
  connectivity/infrastructure, hardware/IoT, media/communications,
  partnerships/distribution and digital services. It defines shared platform
  capabilities, security rules and staged delivery from Uganda to international
  markets.
- Commission creation is deliberately not yet attached to checkout or payment
  success. The current commission model is one record per seller/order, while
  the marketplace must first support order-item-level rate snapshots,
  COD collection confirmation, refunds/partial reversals and settlement
  evidence. Creating payable commission before those rules exist could
  overstate seller liabilities. The next finance phase must implement these
  controls rather than treating approval as payment.
- No payout execution, live provider call, production database migration,
  merge to main, or Render deployment was performed in this work batch.


## Order-item commission ledger foundation — 2026-12-25

- Added an explicit seller commission-agreement approval flag. The seller's
  displayed rate is not used for ledger creation until a staff administrator
  approves the agreement; sellers cannot approve their own agreement through
  the API. The admin has explicit approve/revoke actions.
- Added immutable `CommissionEntry` snapshots, one per seller-owned order
  item, with seller, buyer, order reference, currency, gross line amount,
  agreement rate, platform commission, seller net amount, eligibility event,
  unique idempotency key and approval audit fields.
- Commission entries are created only after verified successful payment for
  non-COD orders, or a staff-confirmed COD delivery. Platform-owned products
  are excluded. Unverified, unapproved or suspended seller accounts are
  excluded. Repeated processing is idempotent.
- Snapshot values are protected against ordinary model-save edits. Admin
  review can approve entries for a later payout review, but cannot mark them
  paid. Actual payouts and settlement evidence remain disabled.
- The existing legacy order-level Commission model/service remains intact for
  compatibility; the new order-item ledger is the authoritative foundation
  for future payout work. Refund/partial-refund reversal entries are not yet
  implemented, so finance must not treat the approved subtotal as final
  withdrawable cash.
- No live provider calls, production migration, existing-database migration,
  merge to main or Render deployment was performed.


### Commission agreement evidence requirement

- Commission agreement approval now requires a staff-recorded reference to the
  seller-accepted agreement or signed document. The approval action refuses to
  approve sellers with a blank reference and reports the skipped records.
- The commission recording service independently checks seller verification,
  explicit approval and a non-empty agreement reference before creating a
  financial snapshot. This prevents a bare default rate from being treated as
  an agreed rate.


### Seller commission ledger and statement API — 2026-12-25

- Added a staff-managed seller commission agreement reference and approval
  flag. The reference is read-only to sellers through the API. The admin
  approval action skips sellers without a recorded agreement reference.
- The commission service independently requires a verified seller, approved
  agreement and non-empty agreement reference. A default profile rate is not
  treated as an accepted agreement by itself.
- Added immutable `CommissionEntry` snapshots at order-item level. Each entry
  stores the order item, seller, buyer, order reference, currency, gross line
  value, agreement rate, commission amount, seller net amount, eligibility
  event and unique idempotency key. Historical snapshot values are protected
  against normal model-save edits.
- Verified non-COD payment confirmation now creates eligible commission
  snapshots inside the payment transaction. The COD admin action records
  commissions only after staff confirms delivery. Platform-owned products,
  unverified/suspended sellers, and sellers without approved agreement
  evidence are excluded.
- Added the read-only `/api/commissions/` seller statement endpoint. It scopes
  entries to the authenticated seller and exposes line-item totals and review
  status; sellers cannot update or approve entries.
- Admin can approve entries for later payout review, but this is not a payout
  or settlement. No seller payout API or provider settlement action is enabled.
  Refund and partial-refund reversal entries, payout requests, reconciliation
  and settlement evidence remain outstanding.
- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51786472848
  completed successfully on the development branch:
  - Django system check: passed.
  - `makemigrations --check --dry-run`: passed with no model changes.
  - All 36 automated tests passed.
  - Test database was fresh in-memory SQLite; provider interactions were
    mocked. PostgreSQL and live payment rails were not tested.
- No production database migration, live payment call, merge to `main`, or
  Render deployment was performed.


### Seller payout request and finance review foundation — 2026-12-25

- Added a seller-authenticated payout request/list endpoint at
  `/api/sellers/payouts/`. Sellers can see only their own payout requests.
- A request requires a client-supplied `Idempotency-Key`, positive amount,
  three-letter currency and optional payout method/destination reference.
  Destination data is documented as masked reference only; never store PINs,
  passwords or full payment credentials.
- The payout calculation uses approved order-item commission seller-net
  entries, subtracts pending/processing/paid payouts as reserved funds, and
  serializes concurrent requests by locking the seller row. Failed/cancelled
  requests release the reservation. Currency balances are kept separate.
- Added finance-admin review fields and settlement audit references. A payout
  cannot be marked paid unless an external settlement reference, evidence
  reference, settling staff member and settlement timestamp are recorded.
  No provider transfer is initiated by this workflow.
- Important limitation: refund and partial-refund reversals are not yet
  implemented. The available balance is therefore a preliminary approved
  commission balance, not a final refundable/withdrawable balance. Finance
  must not execute real payouts until refund adjustments, reconciliation and
  provider settlement controls are complete.


- Additional payout settlement safeguard: marking a payout paid now also requires
  a recorded refund-reconciliation reference. This is an explicit finance
  evidence gate while refund/partial-refund reversal entries are still being
  built; the API never initiates a transfer. A reused idempotency key with
  different request details is rejected with HTTP 409.


### Seller payout workflow CI verification

- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51787514570
  completed successfully on the development branch.
- Django system check passed; migration consistency check passed; all 40
  automated tests passed, including payout balance reservation, retry
  idempotency, release of failed reservations, settlement evidence gating and
  the existing marketplace/security/commission tests.
- A route-ordering issue found by the first test run was corrected: the payout
  route now precedes the seller router's catch-all detail route.
- The test database was fresh in-memory SQLite. This does not validate
  PostgreSQL row-lock behavior, existing production data, live provider
  transfers or Render deployment. Payout execution remains manual and disabled
  without recorded settlement and refund-reconciliation evidence.


### Confirmed refund and partial-refund financial reversals — 2026-12-25

- Added an append-only `RefundAdjustment` ledger linked to each immutable
  order-item `CommissionEntry`. Original commission snapshots are never
  overwritten when a customer refund is recorded.
- Finance-only endpoint:
  `POST /api/commissions/refund-adjustments/`. It requires a staff account,
  commission entry ID, refund amount, reason, internal refund reference,
  provider transaction reference, evidence reference and an
  `Idempotency-Key`.
- The recording service is evidence-only: it does not initiate a customer
  refund or call a payment provider. Finance must first verify the refund with
  the provider and then record the evidence.
- Partial refunds proportionally reverse the platform commission and seller
  net amount using the original agreed commission-rate snapshot. Multiple
  refunds are supported, but cumulative refunded gross cannot exceed the
  original order-item gross. Idempotency keys and provider refund references
  prevent duplicate financial recording.
- Refund adjustment records are immutable and cannot be edited or deleted in
  Django admin. Staff can inspect the audit records.
- Seller payout availability now subtracts recorded seller-net refund
  reversals. Payout creation locks the seller and eligible commission rows;
  refund recording locks the relevant commission entry, reducing the risk of
  a payout request racing a refund reversal.
- Added tests for proportional partial refunds, cumulative refund limits,
  idempotent retries, immutable records, required evidence, staff-only access
  and reduced payout availability.
- Limitation: customer refund initiation, provider refund execution, automated
  webhook verification, dispute/chargeback handling and refund-to-order
  status reconciliation are not implemented. This work records only
  provider-confirmed refunds; it must not be described as a live refund
  integration.
- No production migration, live provider call, merge to `main`, or Render
  deployment was performed. CI and migration consistency must pass before
  this batch is treated as verified.


### Refund reversal CI verification

- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51788616336
  completed successfully on the development branch.
- Django system check passed; migration consistency check passed; all 47
  automated tests passed.
- The test suite covers partial refund allocation, cumulative refund caps,
  idempotency, immutable adjustment records, finance-only access, and
  deduction of confirmed seller-net reversals from payout availability.
- A migration-state index-name mismatch was detected by the first CI attempt
  and corrected with a follow-up index rename migration. The successful run
  includes that correction.
- Verification used a fresh in-memory SQLite database and did not exercise
  PostgreSQL concurrency, production data, or real provider refund execution.


### Customer refund requests and staff review — 2026-12-25

- Replaced the old order-level refund shortcut, which could mark any non-cancelled
  order as refund-requested without checking payment or capturing an amount.
- Added customer-owned, order-item-level refund requests with a positive amount,
  reason, pending/approved/rejected/provider-confirmed status and reviewer audit
  fields. Customers can see only their own requests and cannot edit or delete
  requests or set review fields.
- Requests are allowed only for online orders with a succeeded payment, or
  cash-on-delivery orders whose delivery has been confirmed. The requested
  amount cannot exceed the remaining refundable item value after confirmed
  refunds and other pending/approved reservations.
- Staff review is available through the refund-request detail `review` action.
  Approval only authorizes finance to proceed; it does not send money. Rejection
  requires a recorded explanation.
- Confirmed refund adjustment recording now requires an approved request ID,
  exact order-item/commission-entry match and exact approved amount. A successful
  provider-evidence adjustment links to the request and marks it provider-confirmed.
  The existing evidence requirements and idempotency controls remain in force.
- This workflow does not call MTN, Airtel, card or bank refund APIs. Finance must
  verify the external refund first and then record the provider/evidence references.


### Customer refund workflow CI verification

- GitHub Actions run https://github.com/emagololo-spe/enoch-shopping/actions/runs/51789834896
  completed successfully on commit `2b1bed8cc296d63d2349dd679f81523433abf8ab`.
- Django system check passed; migration consistency check passed; all 54
  automated tests passed, including customer ownership, refundable-value
  reservations, staff review permissions, approval audit fields and linking
  a provider-confirmed adjustment to its approved request.
- The CI database was fresh in-memory SQLite. PostgreSQL row-lock concurrency
  and live provider refunds have not been tested. The refund API only records
  externally confirmed provider evidence; it does not initiate transfers.
- No production migration, merge to `main`, or Render deployment was run.


### Seller wallet statements and group finance dashboard — 2026-12-25

- Added a read-only seller wallet statement at `GET /api/sellers/wallet/`.
  It is scoped to the authenticated seller and returns approved commission
  entries, provider-confirmed refund reversals, payout history and per-currency
  balances. Optional currency and bounded result-limit filters are supported.
- Wallet balances separately show approved seller earnings, refund reversals,
  pending and processing payout reservations, settled payouts, unpaid seller
  liability and available balance. Failed/cancelled payout requests do not
  reserve funds. Refund reversals are included only for approved commission
  entries in the wallet balance.
- Added a staff-only, read-only group finance endpoint at
  `GET /api/admin/finance/`. It groups by currency and reports eligible paid
  order value, approved platform commissions, commission reversals, seller
  earnings, seller refund reversals, settled/pending/processing payouts,
  unpaid seller liabilities and available seller balances.
- The dashboard explicitly identifies its accounting basis and limitations.
  It is not audited profit: operating expenses, taxes, provider fees, legacy
  order-level commissions and unrecorded refunds are excluded. It does not
  initiate provider payments or refunds.
- Added regression tests for staff-only access, currency-level ledger totals
  and seller wallet reconciliation after a refund and payout reservation.
- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51790372168
  completed successfully on commit
  `fc28d13bdc00905e341a3ff75e146c39045ea618`: Django system check passed,
  migration consistency passed, and all 57 automated tests passed.
- CI uses a fresh in-memory SQLite database. PostgreSQL row-lock concurrency,
  production data, statutory accounting and live provider settlement remain
  unverified. No production migration, merge to `main`, or Render deployment
  was performed.


## ETG parent-company finance foundation — 2026-12-25

### New `group_finance` application

- Added a dedicated ETG group-finance application, separate from marketplace
  seller commissions and payouts. This is the parent-company finance layer
  for multiple independent ETG divisions.
- Seeded six divisions: ETG Head Office, Enock Shopping Center, Enock Smart
  POS, Enock FreeNet, Enock Digital & Marketing Agency, and ETG Research &
  Development.
- Seeded operating expense categories covering operations, cloud/software,
  connectivity, hardware, marketing, logistics, professional services,
  staff costs, taxes/licences, utilities and other costs.
- Added budget records with division, optional category, date range, amount,
  currency, creator and approval evidence. Budgets begin as drafts and require
  a separate staff member to approve them.
- Added expense records with division, category, description, date, amount,
  currency, submitter, reviewer, decision, payment reference and evidence.
  Expense submission, review and payment are separate transitions.
- Enforced dual control: a budget creator cannot approve that budget; an
  expense submitter cannot review their own expense; and an expense reviewer
  cannot settle that same expense. Paid expenses require both a payment
  reference and an evidence reference.
- Added append-only finance audit events for budget approval and expense
  review/settlement. Budget and expense records cannot be altered or deleted
  through Django admin; audit events are read-only.
- Added staff-only endpoints under `/api/admin/group-finance/`:
  - `GET /dashboard/` — division and currency budget/expense summary.
  - `GET /divisions/` and `GET /categories/` — active classifications.
  - `GET|POST /budgets/` and `POST /budgets/<id>/approve/`.
  - `GET|POST /expenses/`, `POST /expenses/<id>/review/`, and
    `POST /expenses/<id>/settle/`.
  - `GET /audit-events/` — finance audit history.
- Added validation for positive amounts, valid budget periods, active
  divisions/categories and three-letter currency codes. The dashboard
  reports separate totals per division and currency; it does not combine
  UGX, USD or other currencies into a misleading single total.

### Verification

- GitHub Actions run
  https://github.com/emagololo-spe/enoch-shopping/actions/runs/51793069445
  completed successfully on commit
  `8ca2e934954e24415c0ff4531d0d0bcecb2646af`.
- Django system check passed; migration consistency check passed; all 65
  automated tests passed, including seeded divisions, staff-only access,
  budget approval, expense submission/review/payment, evidence requirements,
  audit immutability and dual-control rules.
- CI ran against a fresh in-memory SQLite database. PostgreSQL concurrency,
  real bank/mobile-money settlement, tax, payroll, depreciation, inventory
  valuation, income recognition and audited statements are not yet verified
  or implemented.
- No production database migration, merge to `main`, or Render deployment
  was performed.

### Next ETG finance work

1. Add a controlled income/revenue register for non-marketplace divisions.
2. Add an asset register and depreciation schedules for equipment and
   infrastructure.
3. Add bank/mobile-money reconciliation and a double-entry general ledger
   before presenting consolidated profit or statutory financial statements.
4. Add tax and payroll workflows only after jurisdiction-specific rules and
   approvals are defined.


### ETG Business OS permission-aware navigation — 2026-12-25

- Updated the read-only Business OS overview so administration shortcuts are displayed only when the signed-in staff member has the corresponding Django model permission: division add/change, access-group change, or user view/change.
- This is a user-interface safeguard only. Django admin remains responsible for enforcing permissions on every destination; hiding a link is not treated as an access-control boundary.
- No database schema, financial record, or user/group assignment was changed.
- Verification is pending on the next GitHub Actions run; no production migration, merge to main, or Render deployment was performed.


### ETG group-finance income register — 2026-12-25

- Added an evidence-backed income register for non-marketplace revenue at
  division level. Staff can record an item with currency, date, source
  reference and supporting evidence reference.
- Income begins in a pending-verification state. A different staff member must
  verify it; self-verification is blocked. Verification requires evidence,
  while rejection requires a reason.
- Income records are immutable after creation and cannot be deleted. Status
  transitions use a locked service workflow and create append-only finance
  audit events.
- The group-finance dashboard reports verified income separately for each
  division and currency. It does not net income against expenses or label the
  result as profit. A double-entry general ledger and bank reconciliation
  remain future work.
- API routes: `GET|POST /api/admin/group-finance/income/` and
  `POST /api/admin/group-finance/income/<id>/review/`.
- Migration `group_finance.0002_incomerecord` adds the income table. It has
  not been applied to an existing or production database. CI and migration
  consistency checks must pass before any deployment decision.


### ETG physical and digital asset register — 2026-12-25

- Added a staff-only asset register for equipment, devices and infrastructure
  owned by an ETG business division.
- Each acquisition records a unique asset tag, asset type, name, manufacturer
  and model details, serial number, acquisition date and cost, currency,
  condition, location, custodian, source reference and evidence reference.
- Asset records are immutable and cannot be edited or deleted through the
  model or Django admin. New asset records create append-only finance audit
  events.
- API: `GET|POST /api/admin/group-finance/assets/`; supports filtering by
  division, condition, asset type and currency.
- Migration `group_finance.0003_assetrecord` creates the asset table. It has
  not been applied to production or an existing deployment database.
- Depreciation schedules, asset transfers, maintenance work orders, disposal
  approval and physical verification remain separate future workflows. The
  acquisition register is not a full fixed-asset accounting system.

### ETG asset lifecycle and independent review — 2026-12-25

- Added append-only asset lifecycle events for custody transfers, maintenance,
  condition reviews and disposal requests. Each event is linked to an immutable
  asset acquisition record and requires source and evidence references.
- Custody transfers require the incoming custodian and destination location;
  maintenance records require a service provider; condition reviews require an
  assessed condition.
- Lifecycle events begin pending and require a different staff member to
  approve or reject. Rejection requires a reason. Submission and review create
  append-only finance audit events.
- API: `GET|POST /api/admin/group-finance/asset-events/` and
  `POST /api/admin/group-finance/asset-events/<id>/review/`. Filters support
  asset, event type and review status.
- Asset event history is retained rather than overwriting acquisition details.
  This release records approved events but does not automatically rewrite the
  asset's current custodian/location, execute disposal, schedule maintenance,
  or calculate depreciation. Those require further controlled workflows.
- Asset creation and its audit event now share a database transaction.
- Migration `group_finance.0004_assetevent` is required; it has not been
  applied to production or an existing deployment database.

### Global market readiness foundation — 2026-12-25

- Added a country-level market profile with planned, pilot, live and suspended
  stages. New profiles default to planned; creating a profile does not enable
  sales, payments, shipping or third-party providers.
- Live launch validation requires verified legal, privacy, tax, payment and
  customer-support gates; logistics must be verified or explicitly marked not
  applicable. Public terms and privacy URLs, support contact, supported
  languages/currencies and payment methods are required.
- Added staff-only market profile administration and API:
  `/api/localization/market-profiles/`. The endpoint does not permit deletion.
- Hardened currency conversion input validation to reject malformed, zero,
  negative and non-finite amounts. Exchange rates remain manually configured;
  no live FX feed or rate guarantee is claimed.
- Added automated tests for staff-only access, launch-gate enforcement and
  invalid FX input, plus `docs/ETG_GLOBAL_MARKET_READINESS.md` covering legal,
  privacy, tax, payments, logistics, localisation, security, partner and
  support launch checks.
- No external payment, carrier, tax, identity, FX or compliance provider was
  connected. No production market was activated and no production migration
  was applied. Migration `localization.0002_countrymarketprofile` is pending
  CI verification and a separately approved deployment plan.


### ETG jurisdictional tax-rule registry foundation — 2026-12-25

- Added a country-linked tax-rule register for VAT, GST, sales tax, excise,
  withholding and other jurisdiction-specific rule types.
- Each draft records its percentage, inclusive/exclusive treatment, shipping
  applicability, effective dates, legal source reference and evidence reference.
- Tax rules are staff-only. New rules start as drafts and require approval by
  a different staff member. Approved rules are immutable; corrections should
  be entered as a new effective-dated rule. Deletion is blocked.
- API: `GET|POST /api/localization/tax-rules/` and
  `POST /api/localization/tax-rules/<id>/approve/`.
- Added validation for percentage bounds, effective periods, and independent
  approval, with automated tests and an admin register.
- This is a governed configuration registry only. It does not calculate or
  collect tax, determine legal obligations, or alter marketplace checkout.
  No country rate has been asserted as legally correct. Checkout tax snapshots,
  tax invoices, exemptions, returns and jurisdiction-specific calculations
  remain future work after legal/accounting review.
- Migration `localization.0003_taxrule` is pending CI verification. It has
  not been applied to production. No provider integration, main-branch merge
  or Render deployment was performed.


### ETG currency-rate provenance and validity controls — 2026-12-25

- Extended configured currency rates with a source classification, optional
  source/evidence reference, effective timestamp, optional expiry and active
  switch. Existing records receive safe defaults through the migration.
- Currency codes are normalized to uppercase and validated as three-letter
  alphabetic codes; rates must be positive and finite; expiry must be later
  than the effective timestamp. Equal-currency pairs are not stored as rates.
- Conversion now selects only active rates whose effective time has arrived
  and whose expiry has not passed, preferring the newest effective quote.
  The response returns rate provenance and validity timestamps.
- Admin list filters and search expose rate source and active/validity metadata.
- Automated tests cover expired, future, inactive and current quotes, invalid
  currency pairs/rates and expiry windows.
- This remains a manually/configurably maintained rate register. No central
  bank, market-data provider, bank, mobile-money or trading feed is connected;
  rate freshness and legal/financial suitability must be independently checked.
- Migration `localization.0004_currencyrate_metadata` is required and has not
  been applied to production. No merge to `main` or Render deployment was run.


### Order-time tax assessment snapshots — 2026-12-25

- Added an immutable, one-per-order tax assessment snapshot and exposed it as
  read-only order response data. It records the shipping-country text supplied
  at checkout, currency, taxable subtotal/shipping, tax amount, assessment
  status and explanatory note.
- New checkout orders are explicitly marked `not_configured` with zero tax.
  The snapshot states that tax was not calculated or collected because the
  current checkout lacks verified jurisdiction mapping and an approved
  applicable rule. Client-supplied tax values remain ignored.
- Snapshot records cannot be edited or deleted through the model or Django
  admin. Existing historical orders are not backfilled or altered.
- This is an audit foundation, not a tax calculator. Approved rule matching,
  legal nexus/jurisdiction decisions, exemptions, inclusive/exclusive
  calculations, tax line items, invoices and tax collection remain disabled
  until reviewed and implemented. The existing checkout total is unchanged.
- Migration `orders.0004_ordertaxsnapshot` is required. It has not been
  applied to production. CI verification is pending.


### Order tax snapshot CI correction — 2026-12-25

- CI identified a serializer configuration error: the model serializer's
  read-only field list was derived from the literal `"__all__"` value rather
  than the model's actual fields. Corrected it to enumerate
  `OrderTaxSnapshot._meta.fields`.
- Previous run: Django system check and migration consistency passed; the
  automated suite reported five errors at order serialization. The correction
  is committed separately and awaits a complete CI rerun.


### Payment lifecycle audit trail — 2026-12-25

- Added an append-only `PaymentEvent` record linked to each payment. It records
  initialization, verified success/failure and provider-detail mismatches.
- Events retain status transitions, provider reference and a short explanatory
  note. Event metadata accepts only allowlisted diagnostic keys; raw provider
  payloads, access tokens, card details, OTPs and credentials are not stored.
- Payment event records reject model-level updates and deletion. Django admin
  exposes them read-only and prevents manual creation, editing and deletion.
- A provider amount/currency/external-reference mismatch is recorded while the
  payment remains pending; it does not mark the order paid.
- Migration `payments.0002_paymentevent` is required. It has not been applied
  to any existing or production database.
- Automated coverage was added for event immutability, metadata allowlisting,
  successful verification and mismatch recording. GitHub Actions run
  `51804123456` was queued at the time of this update; final CI status must be
  checked before treating this milestone as verified.
- This is an application-level audit foundation, not a bank-grade immutable
  ledger or cryptographically signed event store. QuerySet bulk operations and
  direct database access remain outside the model-level guard. Provider
  webhooks remain disabled until signature verification and replay protection
  are implemented and tested.


### Payment audit CI and API metadata protection — 2026-12-25

- Payment event migration dependency corrected to follow existing
  `payments.0002_initial`; GitHub Actions run `51804201300` passed the Django
  system check, migration consistency check and automated test suite.
- Payment API serializer now redacts raw provider metadata for mobile money and
  exposes only the card `client_secret` to the authenticated payment owner,
  where it is needed to complete the checkout flow. Provider payloads,
  external IDs, verification response objects and access tokens are not
  serialized to the client.
- Added regression tests for non-card metadata redaction and the card-only
  client-secret allowlist. New CI result is pending.

- Provider initialization and status-refresh API errors now return generic
  messages instead of raw processor exception details. A regression test
  ensures processor secrets in exception text are not returned to clients.
  Latest full CI run for the serializer changes is still being checked; the
  provider-error hardening commit has its own CI run pending.

### Payment confirmation guard for cancelled orders — 2026-12-25

- Strengthened MTN payment status verification so a provider-reported success
  cannot automatically mark a cancelled, refunded, processing or otherwise
  non-payable order as paid, and cannot create seller commission entries for
  that order.
- The order row is locked and checked before the payment transitions to
  succeeded. Only pending orders and already-paid orders are accepted by this
  automatic success path. A late success against any other order state leaves
  the payment pending, records a sanitised verification-mismatch event and
  returns a manual-review response.
- Added a regression test for a provider success arriving after order
  cancellation. The test verifies that the payment and cancelled order remain
  unchanged and that the mismatch is audited.
- The preceding payment hardening baseline passed GitHub Actions run
  51804419675 (system check, migration consistency and automated tests).
- The new late-payment guard and regression test are committed on
  solid-invention; a workflow result for those new commits has not yet been
  returned by the connected GitHub run lookup, so this change is not yet
  marked CI-verified.
- No production migration, merge to main, live payment collection or
  Render deployment was performed.
### Payment initialization retry protection — 2026-12-25

- Provider configuration is checked before a collection reference is committed,
  so missing credentials do not create a false attempted collection.
- If a provider call fails after submission may have occurred, the payment
  retains its stable reference, records a sanitised initialization-uncertain
  audit event and blocks automatic retry. This avoids blindly creating a
  duplicate mobile-money collection after an ambiguous timeout.
- Terminal failed/refunded payment attempts are not silently reused for a new
  collection. A new attempt requires separate review rather than automatic
  reuse of the same order payment record.
- Added regression coverage proving an uncertain provider failure is called
  only once and the second initialization is rejected for manual review.
- Commits: 5106fcc (retry guard) and fe7016e (regression tests).
- GitHub Actions run 51806141167 completed successfully: Django system check,
  migration consistency check and the full automated test step all passed.
- This remains application-level protection. Provider-side idempotency and
  reconciliation still need provider-specific official confirmation; Airtel
  status refresh and live credentials/sandbox tests are not configured.
- No production deployment, main-branch merge or production migration.

### Accelerated ETG completion sprint — 2026-12-25

- Verified GitHub Actions run 51806141167 on the active `solid-invention`
  branch: all workflow steps completed successfully, including Django system
  checks, migration consistency and automated tests.
- Reviewed the seller payout request path. It authenticates the seller, locks
  the seller row, requires an idempotency key, rejects reuse of a key with
  changed request details, checks approved commission entries, subtracts
  refund reversals, and reserves pending/processing/paid payouts before
  accepting another request.
- Payout settlement remains a staff/admin evidence workflow. Marking a payout
  paid requires provider, settlement-evidence and refund-reconciliation
  references plus settlement actor/time. No live bank or mobile-money payout
  provider is connected. The payout record currently lacks a separate
  append-only status-event ledger; add that before treating payout operations
  as fully auditable.
- Seller wallet balances are separated by currency and report approved
  earnings, refund reversals, pending/processing reservations, settled
  payouts, unpaid liability and available balance. These are operational
  seller-ledger figures, not a double-entry general ledger or consolidated
  group profit.
- Production `main`, existing Render service and production data remain
  untouched. Staging deployment remains blocked until Render billing
  verification permits creation of the separate staging resources.


### Seller payout input hardening — 2026-12-25

- Added model-level validation so seller payout amounts must be finite and
  strictly positive, and payout currencies must be uppercase three-letter
  ASCII alphabetic codes.
- This closes a gap where API validation existed but admin or internal model
  callers could still attempt zero-value payouts or malformed currency codes.
- Added regression tests for zero, negative and non-finite amounts and
  malformed/lowercase currency codes.
- Code and tests are committed on `solid-invention`. A new GitHub Actions run
  has not yet been returned for these commits; this change remains pending
  CI verification. No database migration is required.


### Accelerated payout and Business OS hardening — 2026-12-25

- Hardened the seller payout API against non-finite decimal values before
  quantization, including NaN and positive/negative infinity. Malformed,
  lowercase, non-ASCII and non-alphabetic currency codes are rejected.
- Added API regression tests for non-finite amounts and invalid currency codes.
  The payout model independently enforces positive finite amounts and strict
  currency formatting as a second validation boundary.
- Connected the staff-only Business OS page to verified income and paid
  expense registers. Results are grouped by division and currency; currencies
  are never combined. Unverified income is excluded.
- Added template regression checks for the finance register and honest empty
  states. This report is operational visibility only, not audited profit,
  statutory reporting or double-entry accounting.
- Relevant commits: payout API validation and tests, plus Business OS finance
  integration and view tests, are on `solid-invention`. GitHub Actions run
  51807088956 was in progress for the Business OS changes at the time of this
  update. Verify the latest full run after all sequential commits before
  considering this sprint verified.
- No production database migration, main-branch merge, live payment transfer
  or Render deployment was performed.


### Payout validation CI follow-up — 2026-12-25

- GitHub Actions run 51807088956 tested the preceding commit and failed three
  payout request edge cases: lowercase currency was normalised before strict
  validation, and infinity values were quantized before the finite-number
  check. Django system checks and migration consistency passed; 98 tests ran.
- Corrected the request path to reject non-finite values before quantization
  and to validate the supplied currency string without silently uppercasing
  invalid lowercase input. These corrections are committed after the failed
  run on `solid-invention`.
- The failed run does not include the final correction commit. A CI run for the
  final commit has not yet been confirmed, so payout request edge-case tests
  remain pending verification. Do not treat the sprint as fully green yet.


### Payout idempotency retry validation — 2026-12-25

- Closed an additional edge case in the existing-payout replay path: retries
  now validate the supplied currency string strictly instead of silently
  converting lowercase input to uppercase.
- Added a regression test proving a lowercase currency cannot replay an
  existing payout idempotency key.
- Code and test commits: `85415f76` and `0b68c5e5` on
  `solid-invention`. GitHub Actions run `51807500803` was confirmed in progress;
  source checkout completed and Python setup was underway. Final test result
  must be checked before this change is marked CI-passed.


### Seller payout audit history — 2026-12-25

- Added `SellerPayoutEvent` and migration
  `sellers.0006_sellerpayoutevent`. Payout requests create a `requested`
  event; staff status changes create a `status_changed` event with actor,
  previous/new status, timestamp and a bounded operational note.
- Seller payout responses now include their own read-only event history. The
  list query prefetches events; payout records remain filtered to the signed-in
  seller.
- Django admin exposes payout events as read-only and blocks add/change/delete.
  Payout status transitions are constrained: pending can move to processing or
  cancelled; processing can move to paid, failed or cancelled; paid, failed
  and cancelled are terminal.
- Added tests for immutable event save/delete, seller-visible history and
  invalid same-status events.
- Important limitation: model-level save/delete guards and admin restrictions
  do not prevent privileged direct SQL or bulk QuerySet updates. Database-level
  tamper evidence/immutability is not yet implemented.
- CI run `51807500803` completed successfully after the strict payout retry
  validation changes: system check, migration consistency and automated test
  steps all passed. This run predates the new payout audit event implementation.
- The audit-event migration and tests are committed on `solid-invention`.
  GitHub Actions run `51807749576` completed successfully: Django system
  check, migration consistency and the full automated test step passed.
- No production database migration, main merge, provider payout transfer or
  Render deployment was performed.


### Business OS operational queues — 2026-12-25

- Added live pending counts for recorded income, submitted expenses, pending
  asset lifecycle events and draft budgets.
- Added direct staff API register links for the income, expense, asset-event
  and budget queues. The page clearly labels these as review queues; it does
  not itself approve, reject or settle records.
- Extended Business OS tests to assert the new queue section and labels.
- This remains a staff-only overview. Review actions continue to use the
  existing dedicated staff APIs and independent-review rules.
- Payout admin now makes paid, failed and cancelled records fully read-only,
  preventing edits to terminal settlement evidence or timestamps.
- CI run `51807855077` completed the system check and migration consistency
  steps and was running the full automated test step at last inspection.
  The prior payout audit implementation passed run `51807749576`.


### API default-permission hardening — 2026-12-25

- Changed Django REST Framework's default permission from `AllowAny` to
  `IsAuthenticated`. Newly added API views now fail closed unless their
  public access is explicitly declared.
- Preserved intended public read endpoints explicitly: catalogue/category
  reads, reviews, shipping-zone lookup, public shipment tracking, country and
  currency-rate lookup. Registration, login, CSRF bootstrap and the currently
  fail-closed payment webhook retain their explicit public access declarations.
- Audited the current API view modules for explicit permission declarations:
  account, seller, cart, order, payment, messaging, notification, shipping
  shipment/return, commission, tax/market governance and group-finance
  endpoints have explicit authentication or staff controls.
- Added regression tests for anonymous shipping-zone lookup, protected shipment
  listing, public tracking not-found behavior, and public country/rate lookup.
- CI run `51807855077` passed the Business OS operational queue tests;
  run `51807912512` passed after terminal payout admin locking. Both completed
  system checks, migration consistency and automated test steps.
- CI run `51808094781` completed successfully: system check, migration
  consistency and automated tests all passed for the default-permission
  hardening and public/private endpoint tests.


### Public tracking privacy hardening — 2026-12-25

- Public shipment tracking now returns only coarse shipment status, carrier,
  estimated delivery, last update time and a minimal event timeline.
- Removed customer delivery address, exact GPS coordinates, raw location
  descriptions and location notes from the unauthenticated tracking response.
  Authenticated shipment access remains restricted to the order owner or staff.
- Added a regression test with private address/GPS/location-note data and
  assertions that none of those fields are exposed publicly.
- API default-permission CI run `51808094781` passed. Public tracking privacy
  test run `51808180126` was still installing dependencies at last inspection;
  its final result remains pending.


### ETG dashboard verified marketplace metrics — 2026-12-25

- Replaced the dashboard's static group-sales/customer/partner/balance placeholders
  with real marketplace indicators: paid-order sales by currency, distinct
  customers with paid orders, verified seller profiles and active products.
- Sales include only orders in the `paid` state. Currency groups are rendered
  separately and are never added together. Pending/unpaid orders do not
  contribute to sales. The customer count is distinct across paid orders.
- The dashboard does not show a wallet or group available-balance figure;
  those require a separately reconciled and authorised finance calculation.
  Verified marketplace metrics are not a group-wide profit statement.
- Added a regression test with paid UGX and USD orders plus an unpaid UGX
  order to verify currency separation and exclusion of unpaid sales.
- Shipment tracking privacy run `51808180126` completed successfully:
  Django system check, migration consistency and automated tests all passed.
- The new dashboard metrics commits `922332b`, `3b2e2a2` and test commit
  `8c4a608` have been pushed to `solid-invention`. A fresh CI result for
  these latest dashboard changes has not yet been confirmed.
- No production database migration, main merge or Render deployment was made.


### Business OS commission and refund oversight — 2026-12-25

- Added staff-only aggregation of immutable order-item commission snapshots,
  grouped by currency and commission status. The view shows entry count, gross
  amount and commission amount without treating ledger snapshots as cash paid.
- Added provider-confirmed refund adjustment totals by currency, including
  refund count, refunded gross and commission reversal.
- Business OS now explicitly states that seller net values are preserved in
  their ledgers and that payout requests/settlement evidence are separate.
  This avoids presenting commission accruals as a bank balance or payout.
- Added a staff Business OS regression test covering a UGX commission snapshot
  and a provider-confirmed partial refund adjustment.
- ETG dashboard metrics run `51808475820` passed all steps, including system
  check, migration consistency and automated tests.
- The newer commission oversight code/test commit `581026a` is pushed to
  `solid-invention`. CI run `51808623351` passed all steps, including Django
  system check, migration consistency and the complete automated test suite.

## Stock reservation lifecycle audit — 2026-12-25

### Verified current behavior

- Checkout locks each active product row, checks available quantity, creates the order and order items, then immediately decrements `Product.stock_quantity`.
- There is no stock-reservation model, reservation expiry field, order-cancellation endpoint, or stock-restoration service in the current order app.
- Mobile-money/card payment initialization creates a single `Payment` per order. It can remain `created` or `pending`; a provider request timeout is recorded as an uncertain outcome and deliberately blocks automatic retry.
- MTN status verification marks an order paid only after amount, currency and external reference match. A late success cannot pay an order that has left the pending/paid state.
- Cash-on-delivery orders are created as pending and do not use the online payment initialization flow.

### Safety decision before implementation

The existing stock decrement prevents overselling, but abandoned orders can hold stock indefinitely. A naive timeout that releases every unpaid order is unsafe: a mobile-money request may have reached the provider even when the application cannot confirm its result. Releasing stock in that state could allow a second buyer to purchase the same unit while the first provider transaction later succeeds.

The implementation must therefore use an explicit, idempotent reservation ledger and distinguish these cases:

1. COD orders: no automatic payment timeout; retain the stock allocation through fulfilment or an explicit cancellation workflow.
2. Online orders with no payment attempt: eligible for expiry after the reservation window.
3. Online orders with a provider-confirmed terminal failure: eligible for release after the order is safely cancelled.
4. Online orders with a created/pending payment, provider timeout, or uncertain outcome: do not auto-release. Require provider reconciliation or an explicit reviewed resolution.
5. Verified successful payment: consume the reservation; never restore stock as part of payment confirmation.
6. Cancellation/release: lock the order, reservation and product rows; restore stock exactly once; write an audit event; make retries harmless.

### Current milestone status

- Audit completed; no stock or order data changed.
- Automatic expiry is not enabled.
- The next code batch is the reservation model and migration, transactional release/consume service, management command, checkout/payment integration, and regression tests. Schedule it only after CI passes; no Render cron or production deployment is authorized by this audit.



### Stock reservation ledger implementation — 2026-12-25

- Added `StockReservation` and `StockReservationEvent` models plus migration
  `orders.0005_stockreservation`. Each checkout line now receives one explicit
  reservation linked to its order item; the existing product-stock decrement
  remains in place, so the current oversell protection is preserved.
- Online mobile-money/card reservations receive a 30-minute expiry. Cash-on-
  delivery reservations have no automatic expiry.
- Added transactional consume/release services and the
  `expire_stock_reservations` management command. A verified successful
  payment consumes active reservations without restoring stock. Expiry restores
  stock only for pending online orders with no payment record or a
  provider-confirmed `FAILED` payment.
- The release path skips `CREATED`, `PENDING`, `SUCCEEDED` and `REFUNDED`
  payment records, including uncertain provider outcomes. COD orders are
  excluded. Reservation state changes and immutable model-level event records
  make repeated release/consume calls harmless.
- Added checkout, expiry, COD, failed-payment, ambiguous-payment, idempotent
  release and verified-payment consumption regression tests.
- Implementation commits are on `solid-invention`; latest test commit:
  `d18a7d052e5bcc26e89e12259ef88ea0111b3169`.
- GitHub Actions workflow lookup and combined commit status currently return no
  run/check records for the latest commit. Therefore this implementation is
  **not yet CI-verified**. Do not apply migration to production or schedule the
  expiry command until CI passes and a staging database migration rehearsal is
  completed.
- No Render cron was configured, no database migration was applied, no merge
  to `main`, and no production deployment or order/stock data was changed.


### Stock reservation hardening follow-up — 2026-12-25

- Payment/expiry concurrency review found that stock release must serialize with
  provider status refresh. The release service now locks the payment row before
  the order row, matching the payment verification lock order; when no payment
  exists it rechecks after acquiring the order lock to catch an initialization
  committed while it waited.
- The COD delivery admin action now consumes its held reservation when delivery
  is confirmed. This closes the non-expiring COD reservation lifecycle without
  restoring stock.
- Added read-only Django admin registers for reservations and reservation
  events, plus a regression test for COD delivery consumption.
- Follow-up commits: `00a7bac` (payment/expiry serialization),
  `03e891e` (admin audit and COD consumption),
  `d90b9eb` (COD delivery regression test).
- GitHub Actions still reports no workflow run/status for the latest branch
  commits despite the workflow declaring push triggers for this branch. Treat
  all newly added stock lifecycle tests as unverified until an actual CI run or
  local test execution is available.


### Customer order cancellation and shipment lifecycle — 2026-12-25

- Added authenticated `POST /api/orders/{id}/cancel/` for the owning customer.
  It accepts cancellation only while the order is pending and the shipment has
  not left the pending/pre-pickup state.
- Cancellation locks payment, order, shipment, reservation and product rows;
  rechecks for a payment attempt after acquiring the order lock; and blocks
  created/pending/uncertain/succeeded/refunded payment states. No payment or a
  provider-confirmed failed payment is eligible.
- Cancellation requires a complete set of active reservation records. It
  restores each product quantity once, marks reservations released, records
  reservation events, cancels the shipment and adds a shipment event.
  Repeated cancellation requests return a conflict and cannot restore stock
  twice. Orders already in fulfilment require support review.
- Added explicit cancelled shipment and shipment-event choices with migration
  `shipping.0002_shipment_cancellation_status`. The delivery-location endpoint
  cannot bypass the order cancellation workflow by directly setting this state.
- Added regression tests for COD and online cancellation, repeat requests,
  ownership isolation, ambiguous and successful payments, provider-confirmed
  failure, and shipment pickup.
- Commits: `cd298bf` (shipment state), `45795a0` (API),
  `c7fabd3` (transactional cancellation service),
  `c26fceb` (migration), `9998ce1` (tests),
  `791dbeb` and `b52124f` (payment race recheck/call),
  `fc0b990` (payment safeguard tests).
- GitHub Actions lookup currently returns no workflow run or status checks for
  the latest commit. New cancellation code and migration are therefore
  **committed but not CI-verified**. Do not apply the migration to production,
  enable expiry scheduling, merge to `main`, or deploy until CI and a staging
  database migration rehearsal pass.
- Existing production Render service and data remain untouched.


### Shipment fulfilment state machine — 2026-12-25

- Added a staff-only shipment transition endpoint:
  `POST /api/shipping/shipments/{id}/transition/`.
  The permitted path is pending → processing → picked up → in transit →
  out for delivery → delivered. Out-of-order and terminal-state jumps are
  rejected.
- Order state is synchronized: processing starts the order's processing
  state; pickup and subsequent transit stages mark it shipped; delivery marks
  it delivered and records the actual delivery date.
- Online orders cannot enter fulfilment until payment is recorded as paid.
  Pending COD orders may enter processing.
- Delivery confirmation consumes any remaining stock reservations without
  restoring inventory. COD delivery also invokes the existing commission
  eligibility service. This does not initiate a provider payout.
- Shipment events now record the authorised staff actor. Actor IDs are kept
  out of customer-facing tracking serialization; event history remains
  available through the authenticated shipment history and staff admin.
- Location updates can no longer skip fulfilment states. They update location
  only for the shipment's current state; status changes must use the guarded
  transition endpoint. Shipment status is read-only in Django admin, and shipment event records
  cannot be added, edited or deleted there, preventing admin-side bypass or
  alteration of the event history.
- The COD admin delivery action now routes through the same state machine and
  only confirms a shipment already marked out for delivery.
- Added migrations `shipping.0003_fulfilment_state_and_event_actor`,
  `shipping.0004_processing_event_type`, and
  `shipping.0005_shipmentlocation_processing_choice`, plus tests for the
  legal lifecycle, order synchronization, actor audit, customer denial,
  invalid jumps, cancellation protection and online payment gate.
- This is an authorised-staff fulfilment workflow, not yet a seller-specific
  fulfilment portal. Seller-to-order-item assignment, seller-specific access,
  carrier integrations, proof-of-delivery capture and automated customer
  notifications remain future work.
- Lock ordering was aligned with order cancellation: order is locked before
  shipment in the fulfilment service. No production database migration or
  deployment has been performed.
- Latest test commit `f9a0bbe` triggered GitHub Actions Django CI run
  `51811080596`, which was in progress at the last check. Do not mark this
  milestone CI-passed until the run completes successfully.


### Fulfilment CI failure analysis and test-fixture correction — 2026-12-25

- Django CI run `51811080596` completed with failure on commit
  `f9a0bbe`. The Django system check and migration consistency steps passed,
  and all five shipping migrations applied successfully in the test database.
- The test step ran 129 tests and failed because the new order-cancellation
  and fulfilment test fixtures created users without unique email addresses;
  the custom user table enforces unique email values. A pre-existing COD admin
  delivery test also needed its shipment placed in the required
  `out_for_delivery` state before invoking the guarded delivery action.
- Corrected both test fixture sets with unique test email addresses and
  updated the COD delivery test to begin from `out_for_delivery`.
  Corrections are committed on `solid-invention`:
  `4a8d1b7`, `dead843`, and `ba78d25`.
- The failed run is not evidence of a production defect in migration loading;
  it is a genuine failing test suite and must remain recorded as such. A new
  CI run for the corrected latest commit has not yet appeared in the GitHub
  Actions lookup. Recheck before declaring tests green.
- No production migration, main merge, Render deployment, or data mutation
  was performed.

- Follow-up commit `b56057f` makes shipment event history fully read-only in
  Django admin. CI for the latest fulfilment/test-fix commits is still not
  visible; the last confirmed run remains failed as described above.


### Seller-specific item fulfilment workspace — 2026-12-25

- Added per-order-item seller fulfilment records for marketplace products owned
  by outside sellers. Checkout creates a seller task and an initial audit event
  for each seller-owned line; Enock Shopping Center platform-owned products do
  not receive seller tasks.
- Added seller queue API at
  `GET /api/shipping/seller-fulfilments/` and guarded transition API at
  `POST /api/shipping/seller-fulfilments/{id}/transition/`. Only the owning,
  verified seller can advance an item through pending → accepted → preparing →
  ready → handed over. The seller cannot skip a state.
- The queue exposes the seller's own item name, quantity, order reference,
  currency, order/payment state and its audit events. It intentionally excludes
  customer names, delivery addresses, phone numbers and GPS coordinates.
- Online items cannot enter seller preparation while their order is unpaid.
  Cancelled/refund-review orders are blocked. Staff shipment control remains a
  separate workflow: seller handover does not mark the order shipped/delivered,
  change the central shipment, confirm COD collection, or trigger commission
  payout.
- Mixed-seller orders are represented as independent item tasks, so one seller
  cannot advance another seller's items. The central staff/carrier shipment
  workflow remains responsible for shipment pickup and delivery.
- Added model-level immutable fulfilment event records and read-only admin
  registers. As with other application audit records, this is not protection
  against privileged direct SQL or bulk QuerySet updates.
- Migration `shipping.0006_seller_item_fulfilment` and regression tests cover
  seller ownership, private-data exclusion, verified-seller gating, unpaid
  online orders, legal transitions, handover isolation and event immutability.
- This change is committed to `solid-invention` only. CI result must be checked
  before treating the new seller workspace as verified. No production database
  migration, main merge, or Render deployment was performed.


### Seller fulfilment CI correction — 2026-12-25

- The first seller-fulfilment CI run failed at Django system checks before
  migrations/tests because the new database index name exceeded Django's
  30-character cross-database identifier limit.
- Shortened the index identifier consistently in the model and migration.
  The failed run did not apply migrations to any persistent database; it used
  the CI test environment only. A fresh run for the corrected latest commit
  must pass all checks and tests before this milestone is considered verified.


### Seller fulfilment migration consistency fix — 2026-12-25

- Corrected CI run 51811964882 reached Django checks successfully but failed
  migration consistency because changing the index name in migration 0006
  caused Django to detect a missing index rename migration.
- Added explicit migration
  `shipping.0007_rename_seller_fulfilment_index` to rename the original
  migration-created index to the shortened cross-database-safe identifier.
  This preserves a valid migration history for fresh databases and databases
  that have already applied 0006.
- CI must rerun against the latest branch tip; automated tests were skipped in
  the failed migration-consistency run. No production database was touched.


- Follow-up run 51812162683 passed Django system checks and migration
  consistency, then exposed that the temporary 0007 index rename was invalid
  on a fresh database because corrected migration 0006 already creates the
  short index name. Removed the redundant 0007 migration. The final migration
  history now keeps the cross-database-safe index name in 0006 and has no
  unnecessary rename step. Rerun CI and confirm the full suite before calling
  seller fulfilment verified.


### Seller fulfilment workspace UI and security test corrections — 2026-12-25

- Added a mobile-responsive seller fulfilment page at
  `/seller-center/fulfilments/`, linked from the seller orders page. It reads
  the seller-scoped API, displays item status/progress history, filters by
  status, and allows the seller to advance only the next legal item state.
- The page does not display customer contact details, delivery address or GPS.
  It uses same-origin authenticated requests and CSRF protection for updates.
- CI run 51812268984 passed Django system checks and migration consistency,
  applied the shipping migrations in its disposable test database, and ran 137
  tests. Two new seller tests failed: one assumed an unpaginated response and
  one showed that the transition action returned 409 for another seller's item
  instead of a non-disclosing 404.
- Corrected the test to inspect paginated `results`, and made the transition
  action resolve the object through the seller-scoped queryset before invoking
  the service. The latest branch commit must pass a new CI run before this
  milestone is considered verified.
- All changes remain on `solid-invention`. No main merge, production migration
  or Render deployment has occurred.


### Seller fulfilment workspace verification — 2026-12-25

- Corrected seller API isolation: detail reads and transitions now resolve via
  the seller-scoped queryset first, returning 404 for another seller's item.
- Corrected queue regression coverage to read DRF's paginated `results` list.
- GitHub Actions Django CI run `51812526740` completed successfully on the
  seller-workspace implementation: Django system check passed, migration
  consistency passed, and all 137 automated tests passed.
- Follow-up CI run `51812565068` also completed its test step successfully
  after the seller workspace CSRF cookie parsing correction. The latest
  seller-specific backend, migration and UI changes are therefore CI-verified.
- Seller workspace URL: `/seller-center/fulfilments/`; API list and transition
  endpoints remain `/api/shipping/seller-fulfilments/` and
  `/api/shipping/seller-fulfilments/{id}/transition/`.
- No production migration, main merge or Render deployment has occurred.


### In-app order notifications — implementation awaiting CI — 2026-12-25

- Added a validated internal notification creation service. Seller-owned items
  created at checkout notify the seller; COD items can proceed to preparation,
  while online items are clearly marked as awaiting verified payment.
- Seller transitions (accepted, preparing, ready, handed over) create in-app
  order notifications for the customer who placed the order. No external SMS,
  email, push provider or paid integration is claimed or invoked.
- Exposed the existing notifications app at `/api/notifications/`.
  Notifications are read-only to clients except for explicit mark-read and
  mark-all-read actions. All reads are restricted to the authenticated owner.
- Added tests for notification ownership, cross-user 404, read-state updates,
  prevention of client-created notifications, seller checkout notices and
  customer fulfilment progress notices.
- CI for the notification milestone is pending; do not consider it verified
  until Django checks, migration consistency and all tests pass.


### In-app order notifications verification — 2026-12-25

- GitHub Actions Django CI run `51812864745` completed successfully.
  Django system check passed, migration consistency reported no changes, and
  all 146 automated tests passed.
- Coverage includes authenticated notification ownership, non-disclosing
  cross-account reads, mark-read/mark-all-read, disabled client-created notices,
  seller checkout notifications, and buyer updates across seller item states.
- Notification delivery is in-app/database-backed only. SMS, email, push and
  third-party provider delivery are not configured or claimed.
- No production database migration, main merge or Render deployment occurred.


### Notification center interface — implementation awaiting CI — 2026-12-25

- Added a responsive notification center page at `/notifications/` with unread
  styling, timestamps, individual mark-read actions and mark-all-read action.
- Added an authenticated bell link to the marketplace header. Notification
  content is loaded from the authenticated, owner-scoped API; client scripts
  escape notification text before rendering it.
- Added a page-render regression test. The current notification suite had 146
  tests passing before this UI page/test addition; rerun CI to verify the latest
  UI and all notification changes together.


- Notification center CI run `51813108429` passed Django checks and migration
  consistency and ran 147 tests, but one newly added page-render test failed
  because it referenced the API test fixture name instead of the service test's
  own user fixture. Corrected the fixture reference; rerun CI before marking
  the notification center page verified.


### Notification center CI verification — 2026-12-25

- The first notification-center test run `51813108429` identified a fixture
  reference error in the new page-render test; the application page and all
  other 146 tests passed. Corrected the test to authenticate its own service
  test user.
- Follow-up GitHub Actions run `51813240745` passed Django system checks,
  migration consistency and all 147 automated tests.
- The notification center is available at `/notifications/`, linked by the
  authenticated header bell. It supports individual and bulk read-state updates.
- No production database migration, main merge or Render deployment occurred.


### Staff fulfilment control centre — implementation awaiting CI — 2026-12-25

- Added a staff-only operations page at `/business-os/fulfilment/`, linked
  from ETG Business OS. Non-staff users are redirected by Django's staff
  access guard.
- The workspace reads staff-authorised shipment records and all seller item
  handover records, groups them by order, shows seller names and task states,
  and offers the next legal shipment transition only.
- Carrier pickup is still enforced server-side: if any seller item is not
  handed over, the API rejects pickup. The page displays the API error rather
  than bypassing this gate.
- Added a staff-only route test and non-staff access test. CI is pending; the
  staff control centre is not yet considered verified until all checks pass.


- Staff fulfilment CI run `51813507864` passed Django system checks and
  migration consistency, then found both new access tests referenced an
  undefined module-level `User` symbol. Updated the tests to use the existing
  `get_user_model()` helper. Rerun CI before marking the staff interface
  verified.


### Staff fulfilment control centre CI verification — 2026-12-25

- The first staff-workspace CI run `51813507864` passed Django checks and
  migration consistency but exposed an undefined `User` symbol in two new
  page-access tests. The tests now use `get_user_model()`.
- Follow-up GitHub Actions run `51813651106` passed Django system checks,
  migration consistency and all 149 automated tests.
- The staff-only fulfilment control centre is available at
  `/business-os/fulfilment/`, linked from ETG Business OS. It displays
  shipments and seller handovers and advances only the next allowed shipment
  state. Server-side pickup gates remain authoritative.
- This verifies application checks and automated tests, not production
  migration or live delivery-provider integration. No main merge, production
  migration or Render deployment has occurred.


### Staff-attested proof of delivery — implementation awaiting CI — 2026-12-25

- Added a one-to-one immutable `DeliveryProof` record for each shipment, recording
  the recipient name, delivery method (customer, authorised person, or agreed
  safe place), optional handover note, staff actor and timestamp.
- The staff shipment transition API now requires delivery details before it
  accepts the `delivered` state. Invalid or missing details leave the shipment
  and order unchanged. A second proof cannot be recorded for the same shipment.
- Successful delivery sends an in-app customer notification. Customer shipment
  detail responses include the proof summary; public tracking remains coarse
  and does not expose recipient details.
- Delivery proof is read-only in Django admin and protected from normal model
  edits/deletion. This is a staff attestation, not cryptographic or
  photographically verified proof: controlled photo upload, recipient OTP or
  signature capture, courier integration and tamper-evident external storage
  remain future work.
- Added migration `shipping.0007_deliveryproof` and API/service tests. CI is
  pending; no production migration, main merge or Render deployment has run.


### Staff-attested proof of delivery — CI verified — 2026-12-25

- The first test run exposed two integration issues: the existing Django admin
  COD-delivery action did not yet submit proof details, and the new test users
  used duplicate blank email values. Both were corrected.
- Follow-up GitHub Actions run `51814759887` passed Django system checks,
  migration consistency and all 152 automated tests.
- The COD admin action now records the staff-attested recipient details as part
  of the same delivery transition. This remains an operational attestation,
  not an independent customer signature or photo verification.
- Migration `shipping.0007_deliveryproof` was applied successfully to the
  isolated CI test database only. No production database migration, main merge
  or Render deployment occurred.


### Customer returns — collection and inspection workflow CI verified — 2026-12-25

- Secured `/api/shipping/returns/`: customers can create and view only their
  own requests; staff can view all. Customers cannot edit or delete submitted
  requests, change status, or request a return against another customer's
  order.
- A request is accepted only for an order already marked delivered. Duplicate
  active requests are blocked, including after physical inspection. A
  configurable return-window policy is not yet implemented because no
  approved business/legal policy has been supplied.
- Staff-only review supports approve/reject, followed by separate collection
  and receipt/inspection actions. Each step records the responsible staff
  account, timestamp and required operational note; customers receive in-app
  status notifications.
- Django admin is read-only for return requests so staff cannot bypass the
  API workflow. Customer return logistics do not automatically initiate or
  confirm a refund. Financial refunds continue through the separate
  order-item refund request and provider-confirmed commission reconciliation
  process. No refund provider is called by this workflow.
- Migration `shipping.0008_return_collection_inspection` passed on the
  isolated CI test database. GitHub Actions run `51815173285` passed Django
  system checks, migration consistency and all 157 automated tests.
- Return status history is represented by current status plus staff actors,
  timestamps and notes; a separate append-only return-event ledger, controlled
  collection evidence/photo uploads and configurable jurisdiction-specific
  return windows remain future work. No production migration, main merge or
  Render deployment occurred.


### Append-only return audit history — CI verified — 2026-12-25

- Added `ReturnRequestEvent` with previous/new status, action, actor, note and
  timestamp. Customer submission, staff review, collection and inspection each
  create a separate event in the same database transaction as the status update.
- Return actions now acquire a row lock before transition, preventing concurrent
  staff actions from silently overwriting each other.
- The customer/staff return API includes the read-only event history. Admin
  access is read-only; model-level save/delete guards prevent ordinary edits
  and deletion. This is application-level immutability, not protection against
  privileged direct database manipulation.
- Migration `shipping.0009_returnrequestevent` passed in CI. GitHub Actions
  run `51816147850` passed Django system checks, migration consistency and
  all 157 automated tests.
- No production migration, main merge or Render deployment occurred.


### Shipment event immutability — CI verified — 2026-12-25

- Shipment lifecycle events now reject ordinary model updates and deletion,
  complementing their read-only Django admin and API representations.
- Added an automated test proving that generated shipment transition events
  cannot be edited or deleted through normal model operations.
- The first test attempt exposed a test-method placement error (not an
  application defect); the test was moved into the shipment workflow test
  class. Corrected GitHub Actions run `51816351478` passed all 158 tests,
  Django system checks and migration consistency.
- Delivery evidence remains staff-attested only. No durable object storage,
  customer OTP/signature capture or verified carrier evidence integration is
  configured, so photo/file uploads are intentionally not enabled on the
  current ephemeral media storage configuration.
- These protections are application-level; database administrators with
  direct SQL access can still alter records. No production migration, main
  merge or Render deployment occurred.


### Refund request audit and provider-confirmed settlement history — CI verified — 2026-12-25

- Added append-only `RefundRequestEvent` records for customer submission,
  staff approval/rejection and finance-confirmed provider settlement. Each
  event records the prior/new status, action, actor, note and timestamp.
- Refund API responses include read-only event history. Refund requests and
  audit events are read-only in Django admin; normal model updates/deletes of
  events are rejected.
- Provider-confirmed refund reconciliation now creates the refund event and
  customer in-app notification in the same transaction as the commission
  reversal and refund-request status update. The service still records an
  externally confirmed refund; it does not call a payment provider.
- Corrected idempotency ordering so a retry using the same key and identical
  confirmed provider evidence returns the original adjustment even though the
  refund request is already marked refunded. It does not create duplicate
  ledger adjustments, audit events or notifications.
- Added migration `orders.0006_refundrequestevent` and coverage for customer
  submission, staff review, finance settlement, immutability and idempotent
  retry. GitHub Actions run `51816766016` passed Django system checks,
  migration consistency and all 160 automated tests.
- No production migration, main merge or Render deployment occurred.


### Item-scoped customer returns — CI verified — 2026-12-25

- Added an optional order-item reference to each return request. Existing
  order-level requests remain valid for backward compatibility.
- Customers may submit separate active return requests for different items in
  the same delivered order. Duplicate active requests for the same item are
  blocked; an existing whole-order request also blocks item-level duplicates.
- The API validates that the selected item belongs to the selected order.
  Return status, collection/inspection audit events and finance refund
  reconciliation remain separate; this change does not initiate any refund.
- No return deadline was invented: an approved jurisdiction/business return
  policy is still required before enforcing a time window.
- GitHub Actions run `51818051485` passed Django system checks, migration
  consistency and the full automated test suite. No production migration,
  main merge or Render deployment occurred.


### Return-to-refund linkage — implementation awaiting CI — 2026-12-25

- Refund requests can optionally link to one specific customer return request.
  The link is one-to-one, so a single return cannot be used to create multiple
  refund requests.
- A linked return must belong to the same customer, order and exact order item,
  and must have reached the received-and-inspected state before the refund
  request is accepted.
- Existing refund requests without a return link remain supported. The finance
  workflow still records externally confirmed provider refunds only; it does
  not initiate payment-provider refunds.
- Migration and regression tests added; CI pending. No production migration,
  main merge or Render deployment occurred.


### Return-to-refund linkage — implementation awaiting CI — 2026-12-25

- Refund requests now accept an optional one-to-one link to a customer return.
  A return can therefore be used by no more than one refund request.
- When supplied, the return must belong to the same customer, order and exact
  order item, and must have reached the received-and-inspected state.
- Refund requests without a return link remain supported for the existing
  refund workflow. The finance service continues to record only provider-
  confirmed refunds and does not initiate a provider payment.
- Added migration `orders.0007_refundrequest_return_request` and regression
  coverage for valid links, pre-inspection rejection, mismatched items,
  duplicate links and backward compatibility.
- CI is pending. No production migration, main merge or Render deployment
  occurred.


### Refund settlement inspection gate — implementation awaiting CI — 2026-12-25

- Finance settlement now re-locks and rechecks any linked return request. A linked
  return must still be in the received-and-inspected state at settlement time;
  otherwise the commission reversal and refund status update are rejected.
- Existing idempotent retries still return the original adjustment before this
  new-state check, so a completed settlement is not duplicated or undone by a
  later operational status change.
- Added a regression test for a linked return whose status changes before
  settlement. CI has not yet reported a run for these latest commits. No
  production migration, main merge or Render deployment occurred.


### Staff Returns and Refunds Control Centre — implementation awaiting CI — 2026-12-25

- Added a staff-only Business OS route and interface for return review,
  collection, inspection, refund review, event history and status filtering.
- The interface uses existing authenticated APIs. It does not bypass the
  server-side staff permissions or return/refund state machines.
- Finance provider settlement remains an evidence-recording API workflow and
  is not presented as an automatic payment action in this interface.
- The console loads all API pages, shows customer usernames and audit events,
  and supports status/search filtering. Staff-only page access is covered by
  regression tests for staff and non-staff users.
- No new database migration. CI status for this latest UI work is not yet
  available. No production deployment or main branch merge.


### Finance Refund Reconciliation Centre — implementation awaiting CI — 2026-12-25

- Added staff-only Business OS route `/business-os/finance-reconciliation/`.
- Added staff-only read API `/api/commissions/refund-reconciliation/` for
  approved and provider-confirmed refund requests, commission snapshots and
  existing immutable refund adjustments.
- Added a staff workspace to record externally completed refunds using the
  existing finance-only adjustment endpoint, with required provider and
  evidence references and an idempotency key. The service remains evidence
  recording only; it does not call a payment provider.
- The UI flags approved refunds with no commission snapshot rather than
  fabricating a ledger entry. Amount must match the approved refund request.
- Added tests for staff-only page/API access and reconciliation queue data.
- No database migration. CI pending; no main-branch merge or production deploy.


## ETG Financial Control Centre — 2026-12-25

- Added staff-only Business OS page at `/business-os/financial-control/`.
- The workspace consumes existing group-finance APIs for division reporting,
  budgets, income verification, expense review and external-payment evidence.
- Staff can record income, submit expenses, create draft budgets, independently
  verify/reject income, review expenses, approve budgets and record evidence
  for expenses already paid outside ETG.
- Extended the group finance dashboard with currency-separated marketplace
  commission snapshots and refund reversals. Seller net after refund reversals
  is shown as an operational liability estimate, not as cash paid or a payout
  instruction.
- UGX, USD and other currencies remain separate; no fabricated consolidated
  total or FX conversion is displayed.
- Added staff-only page and dashboard response tests. CI is pending for the
  latest commits. No schema migration, production deployment or main merge.
- Limitations remain: no double-entry general ledger, bank-feed reconciliation,
  tax computation, payroll, depreciation, inventory valuation or audited
  financial statements.

### Financial Control Centre CI correction — 2026-12-25

- CI run `51819928140` passed Django system checks and migration consistency,
  then exposed a test-fixture placement error: the commission-balance
  dashboard test was in the asset-lifecycle test class but referenced a
  `staff` fixture that class does not define.
- Corrected the test to create and authenticate its own isolated staff user.
  This changes test setup only; the dashboard implementation is unchanged.
- Follow-up CI for commit `11ab09d2ba3dffe9157b412398ec4205072e513a`
  must pass before the financial control centre is marked fully verified.

## General ledger foundation — 2026-12-25

Implemented on `solid-invention` as a new, separate accounting layer:

- Added a chart-of-accounts model with asset, liability, equity, income and
  expense account types, and enforced debit/credit normal-balance rules.
- Added draft journal entries and journal lines with positive one-sided debit
  or credit amounts, a single currency per journal, and database constraints.
- Added a transactional posting service. It rejects journals with fewer than
  two lines, zero totals, or unequal debit and credit totals.
- Posted journals and their lines cannot be edited or deleted through model
  operations; posting writes an append-only finance audit event.
- Added staff-only API routes:
  - `GET/POST /api/admin/group-finance/ledger/accounts/`
  - `GET/POST /api/admin/group-finance/ledger/journals/`
  - `POST /api/admin/group-finance/ledger/journals/<id>/post/`
  - `GET /api/admin/group-finance/ledger/trial-balance/`
- Trial balance includes posted journals only and reports totals separately
  by currency; it does not combine UGX, USD or other currencies.
- Added read-only Django admin views and API tests for staff access, account
  normal balances, one-sided lines, balanced posting, rejected unbalanced
  posting, audit events, trial-balance totals and posted-entry immutability.
- Migration `group_finance.0005_general_ledger` creates the new tables. It
  does not rewrite or automatically post legacy income, expense, commission,
  refund, payment or payout records.

### Current boundaries / next work

- The new ledger is not yet the source of truth for existing operational
  finance workflows. No automatic journal posting from income, expenses,
  commissions, refunds, marketplace orders or payouts has been enabled.
- No opening balances have been imported. The chart of accounts is not yet
  populated with a reviewed ETG account mapping.
- No foreign-exchange translation, bank/mobile-money statement import,
  reconciliation, tax, payroll, depreciation or statutory reporting is claimed.
- Run CI against the latest commit before marking this milestone verified.
  Do not apply the migration to production or merge to `main` without explicit
  approval and a verified database backup/migration plan.


## Automatic income and expense ledger posting — 2026-12-25

- Added configurable ledger posting maps for verified income and paid expenses. The maps explicitly select the debit and credit accounts; ETG does not guess a bank, wallet or cash account.
- Income verification now creates a balanced journal (debit mapped asset / credit mapped income). Recording a paid expense creates a balanced journal (debit mapped expense / credit mapped asset).
- Both flows are transactional: if the mapping is missing, inactive, invalid, or journal posting fails, the source status change rolls back rather than reporting a completed finance action without its ledger entry.
- Automatic journal references are deterministic per source record and posting type. A repeated service call returns the existing posted journal; it cannot create a duplicate.
- Added regression coverage for automatic income posting, balanced entries, duplicate prevention and unverified-income rejection. Expense settlement uses the configured paid-expense map.
- Configure the two mappings in Django admin only after reviewing the correct ETG chart of accounts and actual settlement accounts. No default chart, opening balance or historical backfill is fabricated.
- This is an initial source integration only. Commission, seller liability, refund and payout posting remain separate follow-up work. No production migration, deployment or main-branch merge was performed.


## Marketplace commission and seller-liability ledger — 2026-12-25

- Added a configurable marketplace posting map requiring three distinct active accounts: a clearing asset, platform commission income, and seller payable liability.
- Verified online payments and delivered COD orders now create immutable balanced journal entries for each eligible seller order item, within the same transaction as commission snapshot creation.
- Accounting treatment: debit gross proceeds to the configured clearing asset; credit seller net earnings to seller payable; credit platform commission to commission income. Zero-commission agreements omit the zero-value income line while preserving balance.
- Journal references are deterministic per commission snapshot. Existing posted journals are reused; a draft collision fails closed for staff review.
- Payment confirmation attributes the automated posting to the authenticated request actor; COD delivery uses the authorised fulfilment actor.
- Tests verify gross/debit equality, seller liability, commission revenue, journal posting and duplicate prevention. Existing commission snapshots remain immutable.
- The clearing account represents proceeds/settlement clearing, not proof that a provider has paid ETG's bank account. No provider transfer or seller payout is initiated.
- No historical commission snapshots were backfilled. Refund reversal and seller payout journals remain the next accounting stages. No production migration, main merge or deployment was performed.


## Provider-confirmed marketplace refund journal reversals — 2026-12-25

- Confirmed refund adjustments now create a balanced reversing journal in the same database transaction as the refund evidence record and refund-request status update.
- The reversal credits the exact clearing asset account used by the original commission journal, debits seller payable for the seller-net reversal, and debits commission income for the commission reversal.
- Reversal uses the original journal's account identities, not the currently configured map, so later account-map changes cannot redirect historical reversals.
- Refund posting is idempotent by refund-adjustment ID. A missing or unposted original commission journal blocks refund completion for finance review; legacy snapshots are not silently reversed without a corresponding original journal.
- Tests cover partial refund allocation (UGX 40.00 gross = UGX 38.00 seller liability + UGX 2.00 commission), balanced journal totals, and duplicate retry prevention.
- No customer refund is initiated by this accounting entry. External provider confirmation and evidence remain mandatory. Seller payout accounting is the next stage.


## Evidence-backed seller payout ledger — 2026-12-25

- Staff completion of a payout as PAID now triggers a balanced journal in the same admin transaction: debit seller payable and credit marketplace clearing for the evidenced payout amount.
- Posting requires provider reference, settlement evidence, refund-reconciliation reference, settlement actor and timestamp.
- The service verifies every approved seller earning has its original posted commission journal, every refund adjustment has its posted reversal journal, and prior paid payouts have posted settlement journals.
- It verifies the current seller-payable and clearing accounts match the accounts used by the original commission journals, and prevents payouts exceeding the remaining posted seller liability after refunds and previous payouts.
- Journal reference is deterministic per payout; retries reuse the existing posted journal. No provider transfer is initiated by this ledger entry.
- Added tests for balanced payout journals, liability reduction and idempotent retries. No historical payout or commission records were backfilled.


## Finance reconciliation and audit centre — 2026-12-25

- Added the staff-only read-only API endpoint
  `/api/admin/group-finance/ledger/reconciliation/` and staff workspace
  `/business-os/ledger-reconciliation/`.
- The report checks deterministic posted journals for marketplace commission
  snapshots, provider-confirmed refund adjustments, and paid seller payouts.
  It flags missing or unposted journals, currency/amount mismatches,
  unbalanced journals, and posted automatic journals without a matching source
  record.
- Source totals are grouped by currency and source type; unlike currencies are
  never combined. The report does not write or repair accounting records.
- Seller-level wallet-to-ledger reconciliation is explicitly not claimed:
  current journal lines do not yet carry a validated seller allocation key.
  Bank/mobile-money statement reconciliation is also not implemented.
- Added staff-access and read-only empty-state API tests.
- No historical journal backfill, automatic correction, production migration,
  main-branch merge, or deployment was performed.


## ETG dashboard notification feed — 2026-12-25

- Connected the global dashboard notification card to the existing notification
  records for the currently authenticated user only.
- The dashboard displays the unread count and up to five recent notifications.
  Anonymous visitors see a sign-in prompt and never receive notification data.
- The header notification icon links to the notification centre and indicates
  unread activity. Existing notification APIs remain responsible for read-state
  changes; the dashboard preview is read-only.
- Added regression tests for account isolation, unread count and anonymous
  privacy.
- Messaging remains unlinked pending a review of buyer/seller conversation
  permissions so the dashboard does not expose incomplete or mis-scoped data.
- No database migration, production deployment or main-branch merge.



## Dashboard test correction and messaging API security — 2026-12-25

- Corrected the dashboard unread-count regression assertion to account for the
  HTML markup around the numeric count. The dashboard template was already
  rendering the count dynamically; the previous assertion incorrectly expected
  the number and label to be one uninterrupted text node.
- Hardened messaging access so both the buyer and the owner of the conversation's
  seller profile can list and retrieve only their own conversations/messages.
- Conversation creation assigns the authenticated user as buyer. Message
  creation assigns the authenticated sender and validates that the requester is
  a participant in the selected conversation.
- Sender, read timestamp, buyer and creation timestamp are server-controlled.
  Message/conversation APIs are now list/retrieve/create only; API users cannot
  edit or delete conversation history through these viewsets.
- Product references on a conversation are validated against the selected
  seller. Added API tests for buyer/seller visibility, outsider denial, and
  server-controlled message sender/read state.
- The dashboard messaging card remains informational until a proper user-facing
  conversation interface and read-state workflow are implemented; the API is
  not presented as a finished messaging application.
- No database migration, production deployment, main-branch merge or provider
  integration was performed.


## ETG secure messaging workspace — 2026-12-25

- Added the authenticated inbox page at `/messages/`; anonymous visitors are
  redirected to sign-in. The global dashboard's message icon, navigation and
  Messages card now lead to this workspace for signed-in users.
- The workspace loads only conversations visible to the authenticated buyer or
  seller participant, supports conversation search, message history and replies,
  and uses text-only DOM rendering for message content to avoid HTML injection.
- Conversation summaries expose seller/product display names and an unread
  count without embedding the full message history in every conversation row.
  Message history is loaded separately and can be filtered by conversation ID.
- Added a participant-only `mark-read` action. It marks only unread messages
  sent by the other participant; it cannot mark another user's conversation,
  and the sender/read timestamp remain server-controlled.
- Added page access tests and API tests for participant visibility, outsider
  denial, sender/read-state protection, and participant-only read receipts.
- Messaging is an initial text inbox, not a full enterprise communications
  suite. Conversation creation from product pages, attachments, typing status,
  realtime delivery, notifications and moderation workflows remain outstanding.
- No new database migration, production deployment, main-branch merge or
  external messaging provider was used.


## Buyer-initiated seller conversations — implementation awaiting CI — 2026-12-25

- Added authenticated `POST /api/messages/conversations/start/`. Buyers provide
  an active seller-owned product ID; the seller profile is derived from that
  product on the server, never trusted from client input.
- The action rejects inactive listings, platform-owned products without an
  external seller inbox, and attempts by a seller to contact their own store.
- Repeated starts for the same buyer/product reuse the existing conversation.
  A database row lock on the product serializes concurrent starts for that
  listing, avoiding duplicate conversations without a schema migration.
- Existing participant-only conversation visibility and message permissions
  remain in force. The inbox is the destination for the returned conversation.
- Added API tests for creation, reuse, inactive listings and seller self-contact.
- Product-page button wiring remains the next UI step; this API is the secure
  creation foundation. CI is pending. No production deployment or main merge.


## Product detail and buyer-to-seller contact — implementation awaiting CI — 2026-12-25

- Added public product detail route `/marketplace/product/<slug>/` for active
  listings only. Inactive/draft listings return 404.
- Seller-owned product pages show a buyer-facing Message seller action. Signed-in
  buyers call the authenticated conversation-start API; the seller identity is
  derived from the listing on the server. The buyer is redirected to their
  private inbox with the newly created/reused thread selected.
- Anonymous visitors receive a sign-in link. Sellers see a manage-listing link
  for their own products, and platform-owned listings do not expose a seller
  inbox action.
- The inbox now opens a conversation when a valid participant-scoped
  `?conversation=<id>` query is supplied; unknown or inaccessible IDs are
  ignored by the client and never bypass API permissions.
- Added product detail visibility tests. CI is pending; no production deployment
  or main-branch merge occurred.


## Marketplace product discovery — implementation awaiting CI — 2026-12-25

- Marketplace landing page now loads real active catalog products from the
  database, prioritising featured listings and then recent listings.
- Added server-side search across product name, description, category and
  seller store name, plus category filtering. Only active products are exposed.
- Product cards link to their individual detail pages rather than returning
  visitors to the marketplace root. Cards identify seller-owned versus
  platform-owned inventory.
- Added tests for active-only product visibility, detail links, text search and
  category filtering. No new migration or external service dependency.
- CI is pending. No production deployment or main-branch merge.


## Verified public seller storefronts — 2026-12-25

- Replaced the placeholder seller directory with a public directory of verified
  seller profiles, including server-side search by store name and description.
- Added public seller storefront pages at `/sellers/<store-slug>/`. Only
  verified seller profiles can be opened publicly; pending and suspended
  profiles return 404.
- Storefronts show seller description, country and default currency, and only
  active products. Draft listings and products belonging to other sellers are
  excluded.
- Product cards link to their existing public product detail pages.
- Added regression tests for verified-only directory visibility, active-only
  seller inventory and rejection of unverified storefronts.
- No schema migration or external provider dependency. CI must complete
  successfully before this milestone is marked verified. No production
  deployment or main-branch merge.


## Seller-owned product management — 2026-12-25

- Added a restricted seller inventory page and create/edit routes under
  `/seller-center/products/`.
- Added a ModelForm that exposes only name, description, active category,
  price and stock quantity. Seller identity, SKU, slug, currency, commission
  and publication status are controlled by the server.
- Product creation assigns the authenticated verified seller, generates a
  unique SKU and slug, applies the seller's default currency and commission,
  and submits the listing as pending staff review.
- Editing is scoped to the current seller's product. Every edit moves the
  listing to pending review, so changed details are not silently republished.
- Added tests for create/edit, ownership isolation, non-seller access,
  unverified sellers and anonymous access.
- Product images, deletion, bulk inventory updates and staff moderation UI
  remain future work. No schema migration or production deployment was made.


## Staff product moderation — 2026-12-25

- Added staff-only moderation workspace at `/business-os/product-moderation/`.
- The queue contains pending listings only, with seller, category, price and submission details.
- Staff can approve a pending listing (publishing it) or reject it. Decisions are POST-only, CSRF-protected and performed under a database row lock.
- Moderation requests cannot change listings that are no longer pending; seller users cannot access the staff workspace.
- Added regression tests for queue visibility, approval, rejection, staff access and stale/non-pending decisions.
- Uses existing product status fields; no schema migration or external provider is required. CI pending. No production deployment or main-branch merge.


## Seller moderation notifications and audit trail — 2026-12-25

- Product approval/rejection now creates an in-app notification for the owning seller, linked to the product record and visible through the existing notification API and notification centre.
- Platform-owned listings without a seller do not generate seller notifications.
- Every moderation decision records a Django admin LogEntry with the acting staff account, product reference and decision.
- Product status change, audit entry and seller notification are written inside the same database transaction to avoid partial moderation outcomes.
- Expanded workflow tests to verify notification recipient/content and staff audit entries for approvals and rejections.
- No new database model or migration required. CI pending; no production deployment or main-branch merge.


## Seller listing status and action guidance — 2026-12-25

- Seller inventory now reports live, pending-review and rejected listing counts,
  calculated from the signed-in verified seller's own products.
- Each listing explains its current visibility and next step: live products are
  public, pending products await staff review, and rejected products can be
  corrected and resubmitted through the existing edit workflow.
- Added a direct link from seller inventory to the authenticated notification
  centre so sellers can read moderation decisions and other account updates.
- Added regression coverage for status counts, per-status guidance and the
  notification-centre link. No schema migration or provider integration.
- CI must pass before this milestone is marked verified. No production
  deployment, main-branch merge or production database change.


## Seller-owned order overview — 2026-12-25

- Connected `/seller-center/orders/` to a verified-seller-only server view.
- Orders are discovered through the seller's own product lines; each order card
  includes only that seller's item names, quantities, line subtotal and
  fulfilment status. Mixed-seller orders never expose another seller's items.
- The page does not expose buyer names, contact details, shipping addresses,
  delivery coordinates or the full order total. Seller subtotal is calculated
  only from that seller's own order lines.
- Added real order counts for pending, processing and delivered orders, plus
  client-side search, status filtering and date/order sorting.
- Existing seller item preparation and handover controls remain in the
  dedicated fulfilment workspace; sellers cannot change the whole order or
  shipment status from this overview.
- Added tests for seller ownership, mixed-seller isolation, private address
  protection, seller-only subtotals, empty states and unverified/non-seller access.
- No schema migration or payment/shipping provider integration. CI pending;
  no production deployment, main-branch merge or production database change.


## Seller performance and settlement overview — 2026-12-25

- Replaced the seller-centre placeholder route with a verified-seller-only dashboard at /seller-center/.
- Product and order counts are calculated from the authenticated seller's own inventory and order lines.
- Sales reporting reads immutable CommissionEntry snapshots, groups totals by currency, and subtracts only provider-confirmed RefundAdjustment seller-net reversals. Commission snapshots are not presented as cash settlement.
- Payout status and totals are read only from the current seller's SellerPayout records; other sellers' ledgers and payouts are excluded.
- Added tests for login and verification requirements, seller-owned metrics and ledger visibility. No schema migration or payment-provider action was introduced.
- CI is pending. No production deployment, main-branch merge or production database change.


## Verified-payment seller notifications — 2026-12-25

- Seller notifications are now sent only after the MTN MoMo status response matches the expected external reference, amount and currency and the payment is marked succeeded.
- Each seller on a multi-seller order receives one notification listing up to five of their own distinct products and the order reference; buyer address and phone details are excluded.
- Cash-on-delivery order assignment remains a separate checkout notification and is not described as paid.
- Added a payment workflow assertion for the seller notification. Fixed unique test email addresses in the seller dashboard tests after CI exposed collisions.
- CI re-run pending. Provider webhooks remain fail-closed until provider-specific signature verification is implemented. No production deployment or main-branch merge.

## Shipment location audit attribution — 2026-12-25

- Staff-authenticated shipment location updates now attach the acting staff
  account to the immutable ShipmentEvent record, closing an audit gap where
  status-transition events had actors but location-update events did not.
- Added regression coverage for the recorded actor, location and operational
  note. The existing customer-facing tracking privacy boundary is unchanged.
- Reuses the existing ShipmentEvent schema; no migration required.
- CI must pass before this milestone is marked verified. No production
  deployment, main-branch merge or production database change.

## Staff logistics operations summary — implementation awaiting CI — 2026-12-25

- Added staff-only read-only API report at
  `/api/shipping/shipments/operations-summary/`.
- Reports shipment totals by lifecycle status, active overdue deliveries,
  deliveries completed today and this month, and shipments with delivery
  exception/attempted-delivery/lost events.
- Reports seller item handover totals by preparation status and the count still
  awaiting handover to the fulfilment team.
- All values are aggregates. The endpoint does not return buyer identities,
  order addresses, delivery coordinates, courier notes or individual records.
- Added regression coverage for staff-only access, status and date metrics,
  exception counts, and privacy boundaries. No schema migration is required.
- CI is pending. No production deployment, main-branch merge or production
  database change.


## ETG staff logistics dashboard — implementation awaiting CI — 2026-12-25

- Connected the staff fulfilment workspace to the staff-only aggregate operations
  summary API. The dashboard now displays active shipments, seller handovers,
  carrier-ready items, overdue deliveries, delivery exceptions, deliveries
  completed today and this month, and a shipment lifecycle breakdown.
- Existing shipment and seller-item lists remain available for authorised
  fulfilment work. Summary figures come from the aggregate endpoint rather than
  being inferred from the currently paginated shipment list.
- The dashboard keeps the existing staff-only page protection. Summary API
  access is independently staff-checked; customers cannot obtain the aggregate
  report through the page or API.
- Added page regression tests for the summary integration and staff access.
  No database migration, production deployment, main-branch merge or provider
  integration was performed.
- CI pending.


## ETG global dashboard — dedicated Logistics & Transport entry — 2026-12-25

- Promoted Logistics & Transport from a planned, non-navigable tile to a
  first-class dashboard destination, with a dedicated item in desktop and
  mobile navigation.
- Staff are directed to the protected fulfilment operations centre, which
  includes shipment lifecycle and exception reporting. Non-staff customers are
  directed to the existing delivery-tracking page and do not receive staff
  operations access.
- Updated dashboard regression tests for both navigation paths.
- No new shipment provider, live fleet/GPS service, database migration,
  production deployment or main-branch merge was introduced. Existing
  logistics features are accurately represented as application capabilities,
  not external integrations.
- CI pending.


## Master ETG dashboard image-parity specification — 2026-12-25

- Added `docs/ETG_IMAGE_DASHBOARD_PARITY_CHECKLIST.md` as the complete
  feature-by-feature acceptance checklist for the user's ETG dashboard
  reference image.
- It inventories the global shell, all sidebar entries, KPI cards, hero,
  every division tile, right-side TV and commission panels, every named
  Global Connect provider, quick actions, AI assistant controls, news,
  worldwide vision, footer trust strip and cross-cutting security/localisation
  requirements.
- Every row has an honest implementation state: implemented, partial,
  planned or external dependency. The checklist explicitly prohibits fake
  balances, sales, customer/partner totals, growth rates, live indicators,
  connected-provider badges and unsupported service claims.
- Future ETG development must update this checklist as features are delivered.
  Dashboard parity is not complete until every item is implemented or has an
  explicitly approved product decision, all actions work, and tests pass.


## Dashboard image-parity and navigation CI verification — 2026-12-25

- Verified GitHub Actions run #667 for the ETG dashboard Logistics & Transport navigation change: all job steps passed, including dependency installation, Django system check, migration check and automated tests.
- Verified GitHub Actions run #670 for the master image-to-product dashboard checklist: all job steps passed.
- The Logistics & Transport destination is available in desktop and mobile navigation. Staff are routed to the staff-protected fulfilment workspace; customers are routed to shipment tracking.
- The image-parity checklist remains the release acceptance source. Logistics is still partial overall: fleet management, live GPS, carrier integrations and full international supply-chain workflows are not implemented or verified.
- No production deployment, production database migration or merge to `main` was performed.

## User-confirmed exact ETG reference image inventory — 2026-12-25

- The user explicitly confirmed that the uploaded ETG dashboard image is the
  complete design/feature reference and instructed that everything visible in
  it must be used.
- Added `docs/ETG_REFERENCE_IMAGE_EXACT_INVENTORY.md` as a detailed companion
  inventory covering the complete header, ordered sidebar, all five top summary
  cards, hero banner, ten pictured division tiles, TV/Radio and commission
  right-rail panels, every named Global Connect provider, all six quick actions,
  AI Assistant, news cards, worldwide vision panel and footer commitments.
- The inventory distinguishes the ten cards pictured in the screenshot from
  ETG's wider 14-division strategy. It also records the exact labels and sample
  status claims so they are not silently lost or falsely presented as live.
- The reference's displayed amounts, growth rates, unread counts, date, live
  labels, connection status, commission agreement/rate, news and user identity
  are design examples, not verified production data. Implementation must use
  authoritative data or honest empty/unavailable states.
- The companion `docs/ETG_IMAGE_DASHBOARD_PARITY_CHECKLIST.md` remains the
  feature status/release checklist. Every visible element must be implemented,
  explicitly deferred by product decision, or accurately labelled as an
  external dependency. No production deployment, production database change or
  merge to `main` was performed.

## Staff delivery exception review — implementation awaiting CI — 2026-12-25

- Added staff-only `GET /api/shipping/shipments/exceptions/` to list delivery
  exception, attempted-delivery and lost events with their latest review state.
  The response omits customer names, destination addresses, courier notes and
  coordinates.
- Added staff-only `POST /api/shipping/shipments/{id}/resolve-exception/`.
  Staff must submit a valid event belonging to that shipment, choose
  `resolved` or `escalated`, and provide a review note of 5–2000 characters.
- The original ShipmentEvent is not edited or deleted. Each review is appended
  as a separate Django admin audit-log entry attributed to the acting staff
  account. Resolved exceptions leave the open queue; escalated exceptions stay
  visible with their latest review note. Duplicate resolution is rejected.
- Added tests for staff-only access, customer-data privacy, note validation,
  audit attribution, immutable source event, queue closure, duplicate
  resolution and shipment/event ownership.
- CI for the API commit is queued; the test commit is now the branch head and
  its workflow result must be checked before this milestone is marked verified.
  No database migration, production deployment, main-branch merge or external
  carrier integration was performed.

## ETG dashboard commission overview — implementation awaiting CI — 2026-12-25

- Connected the dashboard Finance & Commission Overview to the immutable
  CommissionEntry ledger for the signed-in user's own verified seller profile.
- Entries are grouped by currency and status and show eligible item count,
  recorded commission and seller net before payout. Provider-confirmed refund
  reversals are displayed separately and grouped by currency.
- Unverified sellers and anonymous visitors receive explanatory/sign-in states;
  they cannot see another seller's financial records.
- The dashboard explicitly states that ledger eligibility is not proof of cash
  settlement. Payout status remains in the seller centre and no withdrawal
  action is enabled from this overview.
- Added regression tests for owner-only access, currency isolation, unverified
  seller handling and anonymous visitors. Updated the image-parity checklist.
- CI must pass before this feature is marked verified. No schema migration,
  provider payout action, production deployment or merge to `main`.

## Customer QR and OTP verification foundation — implementation awaiting CI — 2026-12-25

- Added customer contact verification flags (`email_verified`, `phone_verified`)
  and database records for hashed, expiring, revocable QR credentials and
  hashed one-time codes.
- Added QR credential generation as a PNG data URI after successful contact
  OTP verification. QR tokens are random, stored only as keyed hashes, expire
  after one year and can be revoked/rotated. No customer PII or OTP is encoded
  in the QR.
- Added authenticated OTP request/confirmation, QR refresh, QR revocation and
  staff/seller QR verification endpoints under `/api/users/verification/`.
- OTPs expire after five minutes, are single-use, allow at most five attempts
  per code and are capped at five requests per user per hour. OTP confirmation
  is bound to the current account email/phone value.
- Added email delivery configuration via environment variables. SMS delivery
  is intentionally fail-closed until an ETG SMS backend/provider is configured;
  do not claim SMS is live yet.
- QR scan verifies only that an active ETG account credential is valid. It is
  not by itself proof of government identity and does not authorise payment,
  order collection or delivery. Those workflows need separate transaction-
  bound, one-time challenges and staff/customer confirmation.
- Added tests for email OTP, QR issuance, invalid codes, SMS-unconfigured
  behaviour, scanner permissions and revocation. Updated dashboard parity
  checklist. CI initially caught escaped newline syntax in the route file; the
  route file has been corrected and the newest workflow must be checked.
- No production migration, deployment, SMS-provider connection or merge to
  `main` was performed. Production DB remains untouched.

- Follow-up hardening: profile email/phone changes now reset the corresponding
  verification flag and revoke existing active QR credentials. Added a
  regression test for this behaviour and documented API payloads, delivery
  configuration and next-stage controls in `docs/ETG_CUSTOMER_VERIFICATION.md`.
- The corrected route commit passed Django system checks and migration-file
  checks in CI; its automated test job was still running at the last poll.

## ETG Customer Security Centre UI — implementation awaiting CI — 2026-12-25

- Added authenticated `/account/security/` page using the storefront base layout.
- Customers can see email/phone verification status, request OTP by email or
  SMS, confirm a six-digit code, display the newly issued QR, refresh/rotate it,
  and revoke active QR credentials.
- Added links from the ETG dashboard sidebar and Quick Actions.
- Added page tests for login protection and authenticated rendering.
- SMS remains unavailable until a real provider backend is configured. QR is a
  private account credential only; transaction-specific collection/delivery
  confirmation and camera scanning are separate future milestones.
- CI system check, migration check and full tests for the newest commit are
  pending. No production deployment or production database migration.


## Customer QR download and CI regression correction — 2026-12-25

- Added a direct download/save action for the private QR PNG in the authenticated Customer Security Centre. The download link appears only after QR issuance/refresh and is hidden when the credential is revoked.
- Investigated GitHub Actions run #718. Django system checks and migration checks passed; 252 of 253 tests passed. The sole failure was an outdated dashboard test expecting a comma-grouped commission value although the template renders the exact Decimal value without grouping. Corrected the assertion to match the rendered value and added a seller-net assertion.
- New CI runs #719 (test correction) and #720 (QR download UI) were queued when this note was written. They must complete successfully before this feature is marked verified.
- Updated the customer verification documentation and dashboard parity checklist. Transaction-bound order pickup/delivery challenges, camera scanner UI, verified-seller scanner restrictions and live SMS remain future work.
- No production deployment, production database migration, external provider activation or merge to main.


## Shipment-bound QR + OTP verification — 2026-12-25

- Added shipment-scoped challenge and immutable verification-event models with migration `shipping.0011_shipment_verification`.
- Added staff-only endpoints to issue a five-minute email OTP for customer collection or delivery and to confirm the OTP together with the customer's active QR token.
- Challenges are tied to one shipment, order customer and purpose; they expire, have a five-attempt limit, and are rate-limited per shipment/purpose. Issuing a new challenge invalidates prior unconsumed challenges for that shipment/purpose.
- Verification events retain the staff actor and result without storing OTPs or raw QR tokens. Invalid QR attempts are audited. Cross-shipment replay and non-staff access are rejected.
- Customer email must already be verified. Email delivery uses the existing configured email service; no SMS provider is claimed.
- Verification is an identity checkpoint only. It does not change shipment/order status or create delivery proof; existing authorised transition and delivery-proof controls remain mandatory.
- Added API tests for successful verification, replay rejection, cross-shipment challenge rejection, unverified customer email and non-staff denial. GitHub Actions runs #724–#729 were queued/in progress when the code was committed; wait for the newest run to finish before calling it verified.
- No production deploy, production database migration, provider activation or merge to main.


## Staff shipment QR scanner console — 2026-12-25

- Added staff-only page at `/business-os/shipment-verification/`.
- Added mobile-friendly camera QR scan using browser BarcodeDetector where supported, with manual QR payload fallback.
- Added shipment ID and collection/delivery purpose selection, OTP request, challenge ID display, and combined QR + OTP confirmation against the shipment API.
- Added staff-only navigation links in the ETG dashboard and access tests for staff/customer users.
- The UI does not store QR credentials, and a successful check does not itself change shipment status or record delivery proof.
- Browser camera support depends on device/browser support and secure-context permissions. Manual fallback remains available.
- CI must complete before this feature is considered verified.


## Shipment verification audit history — 2026-12-25

- Added staff-only `GET /api/shipping/shipments/{id}/verification/history/`, returning at most 20 recent events for that shipment.
- Response includes purpose, result, audit detail, staff username and timestamp; no customer contact information, OTP or QR token.
- Added audit-history panel to staff scanner console with manual refresh and refresh after challenge issue / successful verification.
- Added an API test asserting staff can read the recorded verification event and actor.
- CI must pass on the latest commit before this milestone is marked verified. No production deployment or database changes.


## Enock Shopping Center ↔ ETG shared identity connection — 2026-12-25

- Enock Shopping Center and ETG use the same Django project, authentication user model and database. The existing customer QR credential is therefore the shared ETG customer identity credential, not a second marketplace-specific QR.
- Added a customer-facing Security & QR entry to the authenticated marketplace navigation and My Account page. Customers can reach the existing Security Centre from the shopping app to verify contact details, issue/download/refresh/revoke their shared QR.
- Shipment verification continues to bind the same customer credential and email OTP to the exact Enock Shopping order's shipment via the Shipment → Order → User relationship.
- Staff-only scanner and audit history remain inside ETG Business OS. The marketplace customer can manage identity and track orders, but cannot use staff verification actions.
- This is an in-project integration, not a separate mobile APK or an external app-to-app API. SMS and production email delivery still require provider configuration.


## Enock Shopping order detail ↔ ETG Logistics integration — 2026-12-25

- Connected the existing customer order-detail loader to the authenticated owner-scoped order API.
- Added a customer-safe shipment_summary to order API responses: tracking number, shipment status, estimated/actual delivery dates, latest event title/time and delivery-proof confirmation indicator.
- Order detail page now displays shipment tracking and latest logistics progress within the Enock Shopping customer journey.
- API response excludes courier GPS, destination coordinates, internal event descriptions and private location notes.
- Tests cover shipment summary fields, privacy boundaries and cross-customer order access denial.
- This is a same-backend web integration; it does not claim external carrier live tracking or a standalone mobile APK.


## Enock Shopping customer orders page connection — 2026-12-25

- Replaced the placeholder-only My Orders page behaviour with an authenticated fetch from the owner-scoped orders API.
- Customer order cards now show order number, date, total/currency, order status and available shipment tracking/status, with a direct order-detail link.
- Empty and API-error states provide clear next steps; no cross-customer data is requested or exposed.

## Shipment QR + OTP enforced at delivery completion — 2026-12-25

- Closed the gap between identity verification and fulfilment: the shipment service now requires a successful, consumed, delivery-purpose QR + OTP checkpoint before the Delivered transition.
- The checkpoint must belong to the exact shipment. Collection-purpose challenges cannot satisfy the delivery gate.
- Existing recipient/method delivery proof remains separately required; the verified checkpoint does not itself change shipment or order status.
- Added a state-machine regression test proving that delivery proof alone is rejected, and that delivery succeeds only after a verified shipment checkpoint exists.
- Fixed the customer My Orders page script block to use the base template's actual `extra_js` block; this addressed the latest CI failure where `initPage('orders')` was absent from rendered HTML.
- GitHub Actions run #797 passed on commit `11ab1c4d9dea56d9ed9d955fe30b8ecc5f30e746`; no production deployment, production migration, main merge or provider activation.

## Staff scanner → delivery completion workflow — 2026-12-25

- Extended the staff QR scanner console with a delivery-proof form for recipient name, receipt method and optional handover note.
- The completion control unlocks only after a successful delivery-purpose QR + OTP check for the current shipment; changing shipment or purpose clears the unlock.
- The console submits the existing staff-only shipment transition endpoint. The backend independently enforces the consumed verified checkpoint and separate delivery proof.
- Successful completion updates shipment and order through the existing state machine, creates immutable delivery proof/event records, consumes order reservations and triggers the existing customer delivery notification/COD commission workflow.
- Added staff console rendering assertions. CI is pending on the latest commits.

- Added a 15-minute freshness window to the delivery checkpoint; old verification cannot be reused to complete a later handover. A regression test covers stale-check rejection.
- Latest branch validation: GitHub Actions run #797 passed (265 tests); the run SHA matches the branch head.

## Seller preparation payment-integrity gate — 2026-12-25

- Strengthened seller item fulfilment: non-COD seller preparation now requires the order to be marked paid AND a matching succeeded Payment record for the same order/customer/provider, exact total and currency.
- A manually changed PAID order status alone cannot unlock seller preparation. A succeeded record with a mismatched amount or provider/currency also cannot unlock it.
- COD preparation remains available under the existing COD workflow; seller handover still cannot advance the shipment itself.
- Added regression coverage for a paid-status-only order, a mismatched succeeded payment, and a fully matching verified payment.
- CI validation is running on the latest branch commits; no production deployment, production migration or merge to main.

## Logistics operational readiness metrics — 2026-12-25

- Extended the staff-only shipment operations summary with separate counts for shipments waiting on seller-owned items to be handed over, shipments ready for carrier pickup, and out-for-delivery shipments awaiting a fresh customer delivery QR + OTP checkpoint.
- Added a daily aggregate of rejected shipment QR/OTP verification attempts. No customer identifiers, addresses, raw QR tokens, OTPs or private courier notes are included.
- Extended the staff fulfilment control centre with four corresponding live metric cards.
- Added regression coverage with separate seller-handover, carrier-ready and delivery-verification fixtures, including a rejected verification audit event.
- CI validation pending on the latest source commit. No production deployment, production migration or merge to main.


## Logistics delivery-exception review queue — 2026-12-25

- Connected the staff-only exception list and staff resolution endpoint to the fulfilment control centre.
- Staff can see open and escalated exception items, record a review note, and escalate or resolve the event from the queue; resolving removes it from the active queue.
- The original ShipmentEvent remains immutable. Review decisions are separately recorded in the Django admin audit log with staff identity and timestamp.
- The queue shows tracking reference, shipment state, exception type/title and review metadata only; it does not display customer addresses, private courier descriptions, GPS coordinates, QR tokens or OTPs.
- Added a staff-page rendering regression test. Existing API tests cover staff-only access, privacy, note validation, resolution and immutable source events.
- CI validation pending. No production deployment, production migration or merge to main.


## Logistics exception ownership and review SLA — 2026-12-25

- Escalating an exception now assigns the current authorised staff reviewer as accountable owner and starts a four-hour review SLA.
- Open exceptions receive a due time four hours after the original exception event; escalated cases receive a fresh four-hour deadline when escalated.
- Staff-only queue API reports owner, due time, overdue flag and aggregate overdue count. The fulfilment centre displays owner, due time and a prominent overdue status.
- Added regression coverage for overdue detection, escalation ownership and the refreshed SLA deadline.
- Assignment and SLA metadata are retained in the Django admin audit log; no shipment event mutation or schema migration is required.
- CI validation pending. No production deployment, production migration or merge to main.


## Logistics exception performance reporting — 2026-12-25

- Extended the staff-only logistics operations summary with aggregate exception-review workload metrics: open, escalated, overdue, resolved today and resolved this month.
- The four-hour review SLA is reported as a named metric so the dashboard can communicate the actual threshold.
- Added four control-centre cards for open, escalated, overdue and resolved-today cases.
- Summary calculation reads staff review audit entries while keeping customer identifiers, addresses and private shipment descriptions out of the report.
- Removed a duplicate exception-review panel from the fulfilment template.
- Regression assertions added for the aggregate report. CI validation pending; no production deployment, production migration or merge to main.


## Logistics delivery-performance analytics — 2026-12-25

- Staff-only operations summary now scores on-time vs late deliveries using the persisted estimated and actual delivery dates.
- Shipments missing an estimate are shown separately and excluded from the on-time percentage, avoiding misleading denominator assumptions.
- Added a seven-day delivered-volume trend and regression coverage for on-time, late, unscored and daily counts.
- Staff fulfilment control centre now displays delivery score coverage, on-time percentage, on-time and late totals, missing estimates, and seven-day daily totals.
- No customer-level data is exposed. CI validation pending; no production deployment, production migration or merge to main.


## Seller handover performance analytics — 2026-12-25

- Added staff-only aggregate handover analytics using immutable seller fulfilment status-event timestamps.
- Measures elapsed hours from the first seller-accepted event to the first handed-over event; missing or invalid event pairs are excluded and reported separately.
- Reports average and median elapsed time, handovers completed within 24 hours and the corresponding rate, plus a seven-day handover-volume trend.
- Added staff fulfilment dashboard cards and regression coverage for the event-based calculation and aggregate-only privacy boundary.
- Metrics do not infer historical timing from mutable `updated_at` values. CI validation pending; no production deployment, production migration or merge to main.

## Staff carrier performance reporting — 2026-12-25

- Added a staff-only aggregate carrier report to the logistics operations summary.
- Groups shipments by the recorded carrier label (blank labels appear as
  "Unassigned") and reports total, active, delivered, scored, on-time, late,
  missing-estimate and exception counts, plus on-time rate where measurable.
- Uses distinct shipment counts so multiple exception events do not inflate
  shipment totals.
- Added a carrier performance table to the staff fulfilment workspace and
  regression coverage for multiple carriers, missing carrier labels, delivery
  estimates, exceptions and private-data exclusion.
- This is internal reporting over recorded shipment data only. No external
  carrier API, live tracking feed, fleet telematics or carrier account
  connection is claimed. CI validation is pending on the latest commit.
- No production deployment, production database migration or merge to main.

## ETG fleet and dispatch foundation — 2026-12-25

- Added managed delivery-partner records with unique codes and contact/activation fields.
- Added partner-linked driver records (unique licence number) and vehicle records (unique registration number, vehicle type and optional carrying capacity).
- Added shipment assignment history with one-active-assignment constraints for each shipment, driver and vehicle.
- Added immutable assignment audit events for initial allocation and reassignment.
- Added staff-only `GET /api/shipping/shipments/dispatch-board/` and `POST /api/shipping/shipments/{id}/assign/`.
- Assignment validates shipment stage, active partner/driver/vehicle, common partner ownership, and driver/vehicle availability. Reassignment releases the prior allocation while preserving history.
- Fleet resources are currently managed through Django admin; no external carrier API, GPS telematics, driver mobile app or automated dispatch optimiser is connected.
- Added API tests for assignment, resource double-booking, reassignment, partner mismatch, role permissions, and shipment-stage restrictions.
- Migration `shipping.0012_etg_fleet_dispatch` added. CI verification pending.
- No production deployment, production migration, or merge to `main`.

## ETG driver operations portal — 2026-12-25

- Linked a fleet driver profile to one optional authenticated user account; existing driver records remain unlinked until staff explicitly assign an account in Django admin.
- Added authenticated GET /api/shipping/shipments/driver/assignments/, which returns only the signed-in driver's active assignments and safe shipment/vehicle details.
- Added authenticated POST /api/shipping/shipments/{id}/driver/location/. A location ping is accepted only for an active assignment owned by that driver, with geographic-range and accuracy validation.
- Added a mobile-friendly /driver/operations/ workspace with refreshable assignments and a tap-to-share browser geolocation action. No background tracking is performed.
- Driver location sharing does not expose destination addresses, customer identity or other drivers' assignments. Location permission is voluntary and browser-controlled.
- Driver portal cannot mark a shipment delivered or bypass customer QR + shipment OTP, staff proof and fulfilment state-machine controls.
- Added tests for driver assignment scoping, unlinked-account denial, location ownership, coordinate validation and portal access.
- Fleet dispatch baseline CI run #854 passed after correcting unique test email fixtures. Driver portal changes are committed; full CI validation pending.
- Migration shipping.0013_fleetdriver_user is committed but not applied to production. No production deployment or merge to main.


## ETG driver shipment progress controls — 2026-12-25

- Added driver-scoped POST /api/shipping/shipments/{id}/driver/progress/ to confirm only the next legal stage: processing → picked up → in transit → out for delivery.
- The API verifies the signed-in user is the active driver on the active assignment and locks the assignment while checking the shipment.
- Status changes reuse the existing transition_shipment state machine, preserving order synchronization, immutable shipment events, notifications, seller handover gate and existing controls.
- Drivers cannot skip stages, change another driver's shipment, or mark a shipment delivered. Delivery still requires shipment-bound customer QR + OTP and staff-recorded delivery proof.
- Added driver portal buttons for pickup, departure and out-for-delivery confirmation, with refresh after successful progress.
- Added regression tests for legal progress, stage skipping and unassigned driver access.
- Driver portal baseline system and migration checks passed in CI run #863; its full tests were running when this milestone was added. Progress API/UI test validation pending.
- No production deployment, production migration or merge to main.


## Automatic fleet release after verified delivery — 2026-12-25

- Successful DELIVERED transitions now release every active ShipmentAssignment for that shipment inside the same database transaction.
- Driver and vehicle availability is restored by marking the historical assignment inactive and recording released_at; the assignment record itself is retained.
- An immutable ShipmentAssignmentEvent with action released records the staff actor and reason.
- The release code runs only after the existing customer QR + shipment OTP, delivery-proof validation and order-state checks have succeeded; failed or rejected delivery attempts do not free fleet resources.
- Regression coverage verifies assignment release, timestamp and append-only audit event as part of the verified delivery workflow.
- CI validation pending. No production deployment, production migration or merge to main.


## ETG driver performance reporting — 2026-12-25

- Extended staff-only logistics operations summary with driver-level assignment totals, active assignments, completed deliveries, completion rate, scored on-time and late deliveries, delivery exceptions, seven-day completions and average assignment-to-release hours.
- Metrics use retained ShipmentAssignment history, verified delivered shipment states and stored delivery dates; no customer names, phone numbers, addresses, coordinates or private event descriptions are returned.
- Added a Driver performance table to the staff fulfilment control centre.
- Added regression coverage for assignment counts, on-time/late outcomes, exceptions, seven-day completion, average assignment duration and privacy.
- CI validation pending. No production deployment, production migration or merge to main.


## ETG driver completed-delivery history — 2026-12-25

- Added authenticated driver-only GET /api/shipping/shipments/driver/history/ for the logged-in active driver profile.
- Returns up to 50 of that driver's own completed deliveries with tracking reference, assignment/release timestamps, delivery date, assigned partner/vehicle and elapsed assignment hours.
- The endpoint does not expose customer identity, phone, destination, GPS coordinates or private delivery notes; another driver cannot view the history.
- Added completed-delivery history panel and refresh action to the mobile driver portal, plus permission/privacy regression coverage.
- CI validation pending. No production deployment, production migration or merge to main.


## ETG dispatch prioritisation and live resource workload — 2026-12-25

- Dispatch board now orders eligible processing/picked-up shipments by overdue estimate, due today, missing estimate, then future scheduled date; longest-waiting shipments are prioritised within each group.
- Each queue row reports estimated delivery and waiting hours without exposing destination address or GPS.
- Driver and vehicle resource lists now expose active assignment state and the associated shipment ID to staff; driver list also includes completed deliveries over the last seven days.
- Staff UI filters out busy drivers and vehicles from other shipments while allowing the current shipment's existing resources to remain selectable for reassignment. Backend double-booking checks remain authoritative.
- Route optimisation, route geometry, traffic-aware ETAs and external carrier feeds remain future integrations; current prioritisation is dispatch queue planning, not an automated route solver.
- Regression coverage extended for live resource workload and dispatch queue metadata. CI pending. No production deployment, production migration or merge to main.


## Driver analytics and dispatch planning validation — 2026-12-25

- Corrected driver completion attribution to require the immutable `ShipmentAssignmentEvent(action="released")` audit event, preventing a reassigned historical job from being counted as a completed delivery for its former driver.
- Driver completed-delivery history also requires the explicit release audit event; test fixtures use the linked driver account as the event actor.
- Dispatch workload query aggregates the active shipment identifier without splitting a driver's workload into multiple grouped rows.
- CI run #896 (commit `32223594`) completed successfully, including the full automated test suite. Earlier intermediate runs on incomplete commits failed; #896 is the verified corrected baseline.
- No production deployment, production DB migration or merge to `main`.


## ETG dashboard inbox indicators — 2026-12-25

- Added a privacy-scoped unread message count to the global dashboard for the authenticated user only. It counts incoming messages in buyer/seller conversations where read_at is still empty, excluding messages sent by the current user.
- Dashboard notification and message icons now display accessible numeric unread badges and include unread counts in their accessible labels; anonymous visitors see no private counts.
- Added regression coverage for incoming, sent and already-read messages plus the user's unread notification count.
- CI validation pending. No production deployment, production database migration or merge to main.


## ETG cross-division global search foundation — 2026-12-25

- Added a public `/search/` experience linked from the ETG dashboard global search bar.
- Search currently covers active marketplace products, verified seller storefronts and active ETG BusinessDivision directory entries, with bounded result counts and a 100-character query limit.
- Products/sellers/divisions are filtered to public/active records; pending or suspended seller profiles and inactive divisions are excluded. Search starts at two characters and has a clear empty state.
- Added tests for product, seller and division matches, inactive division exclusion and short-query behaviour.
- This is the first cross-division directory/search layer, not yet full-text search across private finance, orders, messages or every ETG service. CI pending. No production deployment, production DB migration or merge to main.


## ETG dashboard KPI and financial summary — 2026-12-25

- Replaced the first four global dashboard indicators with database-backed total paid sales (currency-separated), distinct customers with paid orders, active registered delivery organisations, and the signed-in verified seller's available wallet balance.
- Sales and customer growth indicators compare the current calendar month with the previous calendar month. Percentages are omitted when no previous-month baseline exists; no invented growth values are shown.
- Seller available balance reuses the canonical seller wallet ledger calculation: approved seller net less confirmed refund reversals, pending/processing payout reservations and settled payouts. It is visible only to the owning verified seller and is never aggregated across currencies or exposed to anonymous/other users.
- Dashboard date chip now displays the application timezone's live local date/time. The withdrawal request flow remains in the existing seller payout API; dashboard card links to Seller Centre. A direct payout-request form on the seller UI remains a separate follow-up.
- Regression tests added for active delivery-partner filtering and a verified seller balance including refund and payout reservations. CI pending. No production deployment, production database migration or merge to main.


## Seller Centre payout request interface — 2026-12-25

- Added a verified-seller-only payout request form to Seller Centre, backed by the existing authenticated seller payout endpoint.
- Shows currency-separated canonical wallet balances, including approved earnings, provider-confirmed refund reversals, pending/processing reservations and available balance.
- Request form collects amount, currency, payout method and masked destination reference only; sends CSRF and a fresh Idempotency-Key; backend continues to enforce seller ownership, available balance, concurrency locking and idempotent retries.
- Clear disclosure: request creates a pending finance review and reserves funds; it does not initiate an automatic bank/mobile-money transfer. Finance settlement still requires authorised review, refund reconciliation and settlement evidence.
- Added Seller Centre page regression test for verified seller wallet and request form. CI pending. No production deployment, production database migration or merge to main.


## ETG Education & Digital Learning foundation
- Added a dedicated `education` Django app with published course catalogue, course details, instructor/course administration, ordered lessons, learner enrolments and per-lesson completion tracking.
- Added student-only My Learning dashboard with progress percentages and course completion timestamp. Enrolment and lesson completion require authenticated POST requests; unique database constraints make enrolment/progress idempotent.
- Unpublished courses and lessons are excluded from public discovery and completion endpoints. Lesson content is hidden until a learner enrols; learner progress is scoped to the signed-in account.
- Connected the ETG dashboard Education division to `/learn/`. Course publishing is currently staff-managed through Django Admin; no payment, certificate issuance, live classes, external LMS or content-hosting integration is claimed.
- Added initial migration and regression tests for publication visibility, enrolment, access control and progress. CI pending. No production deployment, production database migration or merge to main.


## ETG Digital Services portal foundation
- Added the `digital_services` Django app with staff-managed service offerings and active/inactive publication control.
- Public visitors can browse active services and view service descriptions and indicative starting prices (or quote-on-request when no price is configured). Inactive offerings and detail pages are not publicly exposed.
- Authenticated customers can submit a project enquiry using a CSRF-protected POST form and view their own request history. Request ownership is enforced in the query; contact email is validated and each account is limited to five new enquiries per hour. Staff manage review status and internal notes through Django Admin.
- Added database indexes, initial migration and regression tests for publication visibility, authenticated submission, POST-only behaviour and customer request privacy.
- Connected the ETG Services division card and dashboard panel to `/digital-services/`.
- This is an enquiry/workflow foundation only: no service fulfilment SLA, online service payment, contract, quotation acceptance, project workspace, or automatic customer support integration is claimed. CI pending. No production deployment, production database migration or merge to main.


## ETG Advertising & Marketing readiness review — 2026-12-26
- Audited the dormant advertising code before enabling it. It is not installed or routed and is missing serializers, URL configuration and migrations; legacy `shop.User` / `shop.Product` model references need reconciliation.
- Identified an estimated ROI calculation based on a fixed UGX 50,000 per conversion. It must not be exposed as actual return; verified order attribution is required or ROI should be omitted.
- Recorded a safe rebuild sequence and release boundary in `docs/ETG_ADVERTISING_READINESS.md` and updated the image parity checklist. No paid campaign, ad placement, provider billing or production integration is enabled.


## Advertising model relationship cleanup — 2026-12-26
- Corrected dormant advertising model foreign-key labels to the active `users.User` setting and `catalog.Product` model, removing legacy `shop.User` / `shop.Product` references.
- Removed the fabricated fixed-order-value ROI calculation. Campaign ROI now returns unavailable (`None`) until verified order attribution and finance reconciliation are implemented.
- This is a model-source correction only. The advertising app remains intentionally uninstalled and unrouted because serializers, migrations, campaign permissions, billing safeguards and tests are not yet complete. Do not run migrations or enable paid ads based on this cleanup alone.


## Advertising catalogue relation verification correction — 2026-12-26
- A direct fetch of the actual `advertising/models.py` revealed that the earlier catalogue relation correction had not persisted in the source: `ProductPromotion.product` still referenced `shop.Product`. Corrected the real model to `catalog.Product` in commit `04f802ef`.
- Made `AdCampaign.roi` consistently return `None`, including zero-spend campaigns, because no verified revenue attribution exists. A zero value could be misread as a measured return.
- Rechecked the active `catalog.Product` model and confirmed the correct app/model label. Advertising remains dormant and unrouted; migrations, serializers, role controls, event safeguards and automated tests remain outstanding.


## Advertising advertiser-serializer safety foundation — 2026-12-26
- Added serializer definitions for campaigns, video ads, banners, product promotions, metrics, sponsorships and ad requests. Campaign budgets must be positive; campaign dates are ordered; only draft campaigns are editable; creative serializers accept only the advertiser's own draft campaigns; product promotions are limited to the advertiser's own verified seller catalogue.
- Campaign owner, lifecycle status, spend, counters and timestamps are read-only in the relevant API serializers. Ad metrics are entirely read-only through the API.
- Blocked advertiser self-service campaign activation with HTTP 403 pending staff moderation and verified billing. Public creative queries now also require the parent campaign to be active and within its date window.
- These are dormant code foundations only: advertising is still not in `INSTALLED_APPS` or URL routing. Migrations, integrated endpoints, staff approval/billing gates, consent-aware event collection, rate limits, idempotency and automated tests remain outstanding. No paid ad delivery or production changes.

## Advertising default-off safety hardening — 2026-12-26
- Changed VideoAd, Banner, ProductPromotion and Sponsorship model defaults from active to inactive. Advertiser serializers keep active flags read-only, preventing API submissions from self-publishing creative or sponsorship content.
- Hardened ProductPromotionSerializer so a missing/anonymous request context is rejected safely.
- Migration generation and integrated app tests remain pending because advertising is intentionally not registered in INSTALLED_APPS or URL routing. No production migration, deployment, paid ad delivery or billing activation.

## Advertising campaign moderation — 2026-12-26
- Implemented draft/rejected -> pending_review submission and staff-only approval/rejection workflow, using transactional row locking and Django admin audit log records. Rejection requires a reason; approved campaigns remain non-active pending billing verification.
- Added moderation service tests for ownership, staff permissions, audit history, repeated review prevention, and expired campaign rejection.
- API actions are authored but not yet exposed: advertising still needs an initial migration, app registration, URL routing, integrated tests and a moderation interface. Production remains unchanged.

## Advertising moderation guardrails — 2026-12-26
- Locked campaign status and ad/sponsorship active flags against direct Django admin edits, preventing moderation and billing gates from being bypassed through admin forms.
- Campaign pause is now an audited transactional operation limited to active campaigns and the owner/staff. Regression tests cover pre-activation pause, ownership and audit log.
- App remains intentionally dormant pending initial migration and integrated CI. Staff review UI and billing verification/activation remain next.

## Advertising isolated CI tests — 2026-12-26
- Added isolated test settings and a dedicated CI command for advertising moderation services. Advertising is loaded only for that test invocation; production INSTALLED_APPS and routes are untouched.
- This closes the immediate gap where dormant app tests were not executed by the normal suite. CI result for the new dedicated step is pending.

## Advertising API moderation test coverage — 2026-12-26
- Prepared API router registrations and test-only URL inclusion, without exposing advertising endpoints in production.
- Added API tests for campaign submission, advertiser isolation, staff-only review and the guarantee that approval does not activate delivery.
- Dedicated CI execution is pending; initial migration and production app/route registration remain deliberately separate.

## Advertising app integration milestone — 2026-12-26
- Added the initial advertising schema migration covering campaigns, requests, banners, video ads, product promotions, sponsorships and metrics.
- Registered the app and authenticated API routes in the main Django settings and URL configuration. Its tests are now part of the standard CI test suite and its migration is included in the standard migration consistency check.
- Production database migration and deployment have not been run. Campaign activation and paid placement remain disabled pending billing controls and staff activation UI.

## Advertising staff review UI — 2026-12-26
- Implemented staff-only moderation queue page and dashboard link. It displays submitted campaign details and supports approve/reject with the same audited review service used by the API.
- Added access and approval tests. Approval stays in approved-awaiting-billing status and never activates delivery.
- Locked all campaign fields in Django admin after submission/review; only draft/rejected campaigns remain editable there.
- Corrected initial migration index names to Django's generated state; integrated CI for the latest migration and UI commits is pending.

## Advertising integration cleanup — 2026-12-26
- Staff moderation UI now lives at /business-os/advertising/moderation/ rather than under the API prefix; API router remains API-only and dashboard staff links use the Business OS route.
- Django migration consistency check confirmed "No changes detected" on the corrected initial migration. Fixed duplicate blank email test fixtures for the custom user model and removed obsolete temporary test settings.
- Awaiting a fresh complete CI run after these corrections.

## ETG Advertising billing milestone — 2026-12-26
- Implemented single-invoice-per-approved-campaign billing with UGX amount, pending/paid status and immutable audit events.
- Advertisers can request their invoice; only staff can record verified receipts. Payment method and reference are captured, duplicate references rejected, and invoice/admin audit records are immutable.
- Separate staff activation requires approved status, verified paid invoice, valid current schedule and at least one campaign creative. Activation then enables the campaign's creatives and records audit history.
- Added staff finance queue at /business-os/advertising/billing/ and dashboard link. Added API/service/page tests.
- Payment verification is a manual staff workflow, not a connected mobile-money/card/bank gateway. No payment is automatically collected or confirmed by this code. Integrated CI pending.

- Additional hardening: verified payment references are protected by a conditional database uniqueness constraint and concurrent duplicate receipt verification is converted to a validation error. Added an end-to-end staff API test that verifies payment then activates the campaign and creative.

## Advertising advertiser experience milestone — 2026-12-26
- Added /advertising/campaigns/ advertiser centre with authenticated draft campaign creation, campaign status/invoice visibility, submit-for-review, invoice request and pause actions.
- Added banner creative upload with ownership and campaign-state restrictions. Banner creative remains inactive until the campaign is reviewed, payment verified and activation completed by staff.
- Submission now requires at least one creative, preventing approved/paid campaigns from becoming impossible to activate due to missing creative material.
- Dashboard Advertise with ETG link and tests for access, ownership, budget validation and banner campaign choices added. Video creative upload, product promotion authoring, campaign editing and real payment gateway integrations are still pending.
- Campaign Centre now supports editing owned draft/rejected campaigns; approved or submitted campaigns cannot be edited by advertisers. Tests cover edit permission and status restrictions.
- Advertiser Centre includes owner-scoped campaign performance cards (campaign counts, planned budget, recorded impressions, clicks and CTR). Metrics are not represented as verified revenue or ROI.
- Added advertiser product-promotion authoring for active products in the advertiser’s own verified store. Campaigns must be draft/rejected and promotions remain inactive until staff activates the campaign after billing. Tests cover product ownership/status filtering and promotion creation.
- Product-promotion API now independently enforces that the product is active and belongs to the authenticated advertiser’s verified store, matching the web form restrictions. API regression tests added.
- Added advertiser video creative upload (MP4/WebM, max 100 MB; thumbnail max 5 MB; duration 1–600 seconds), scoped to owned draft/rejected campaigns. Video ads remain inactive until approved billing and staff activation. No transcoding, malware scanning or CDN pipeline yet.


## Advertising advertiser workspace follow-up — 2026-12-26
- Advertiser Campaign Centre now provides campaign draft creation/editing, owner-scoped banner and product-promotion creatives, MP4/WebM video upload, campaign submission, invoice request, invoice status and active-campaign pause controls.
- Campaign cards display banner, video and product-promotion creative counts. Summary totals are advertiser-scoped; planned budget is explicitly not represented as paid spend.
- Video creative upload interface and its preceding tests passed CI runs #1122 and #1123; creative summary changes passed #1127 and #1128.
- Added server-side image extension allowlists and 5 MB size limits for banner images and video thumbnails, with regression tests. CI run #1129 is queued at this update; do not report this latest change as passed until it completes.
- Upload checks are extension/size validation only. They do not provide malware scanning or deep file-signature verification. Production media scanning and storage policy remain outstanding.
- Billing remains manual staff verification. No payment gateway or automated paid-ad serving is live. No production deployment or production database migration was performed.


## Advertiser invoice detail — 2026-12-26
- Added an owner-scoped invoice detail page with print / browser Save as PDF, campaign and advertiser details, total, status, verification reference and billing history.
- Campaign Centre now links each invoice to its printable detail page.
- Added tests for authenticated owner access, cross-advertiser denial and anonymous redirection.
- Payment instructions are intentionally not fabricated; advertisers must wait for official ETG finance instructions. Payment gateway connection remains outstanding.


## Advertiser payment-reference workflow — 2026-12-26
- Added owner-scoped payment reference submission from Campaign Centre and API. Supported declared methods: mobile money, bank transfer, card and cash.
- Submission is an immutable audit event, not a payment. Invoice remains pending; duplicate reference submissions are blocked case-insensitively.
- Staff finance queue displays submitted reference and actor/time; staff independently verifies actual receipt before paid status or campaign activation.
- Regression tests cover successful submission and duplicate prevention. Latest CI for this change is pending; do not treat as passed until confirmed.
- Real payment providers and webhooks remain pending; no fabricated payment instructions and no production rollout.


## Advertising finance reconciliation dashboard — 2026-12-26
- Staff billing page extended with currency-separated verified collections and pending invoice totals, invoice counts, submitted-reference count, search and status filtering.
- Invoice audit history displayed to staff. Verified collections are derived only from paid invoices; pending customer claims remain separate.
- Automated tests added for totals, search and status filtering. CI is still pending for the latest dashboard commits.
- Scope is advertising invoice reconciliation only; ETG-wide general ledger, refunds, provider feeds, bank reconciliation and payment gateway integration remain planned.


## Advertising finance CSV export — 2026-12-26
- Added staff-only UTF-8 CSV export from the finance dashboard; export follows current search and status filters.
- Export includes invoice, campaign, advertiser, amount/currency, payment reference and verification audit fields.
- Regression test covers staff export response and content. CI pending for latest commits.


## ETG group finance workspace navigation — 2026-12-26
- Connected the existing group financial control centre, ledger reconciliation/audit centre, refund reconciliation centre and advertising billing centre from the staff-only ETG dashboard navigation and quick actions.
- Added staff-only links in desktop and mobile navigation plus the dashboard finance panel. Customer dashboards do not expose staff finance links.
- Added regression tests for staff link visibility and customer link privacy.
- The underlying group finance services already provide income capture and independent verification, budgets and separate approval, expense submission/review/settlement, currency-separated division reporting, marketplace commission snapshots and a double-entry journal workflow.
- The group finance UI and API are operational software foundations, not evidence of real-world bank integrations or audited financial statements.


## ETG asset register and lifecycle workspace — 2026-12-26
- Extended the staff Financial Control Centre with an asset register form and listing, capturing unique asset tag, division, type, description, manufacturer/model/serial, acquisition date/cost/currency, condition, location, custodian, source and evidence references.
- Added proposed asset lifecycle events for custody transfers, maintenance, condition reviews and disposal requests. Each event is submitted pending review and requires a different staff member to approve or reject it; rejection requires a reason.
- Asset acquisition records and lifecycle events remain immutable append-only source records. Reviews are separate workflow state changes with audit events.
- Added asset counts and pending lifecycle review metrics. No asset disposal, depreciation or accounting valuation is automated by this UI.


## ETG ledger financial statements — 2026-12-26
- Added staff-only Profit & Loss and Balance Sheet API reports derived only from posted double-entry journals.
- Profit & Loss supports a date range and reports revenue, expenses and net profit/loss by currency and account.
- Balance Sheet supports an as-at date and reports assets, liabilities, recorded equity and unclosed accumulated earnings by currency, with an accounting equation balance indicator.
- Added statement controls and report tables to the staff ETG Financial Control Centre.
- Draft journals are excluded; amounts are never converted or combined across currencies. No missing opening balances or transactions are fabricated.
- Reports explicitly disclose that formal period close, tax, depreciation, retained-earnings transfer and audited statutory statements remain future work.


## ETG accounting periods and controlled close — 2026-12-26
- Added staff-only accounting period creation and listing with unique codes, date validation and non-overlapping date ranges.
- Added a transactional close workflow. It blocks closure while draft journals remain in the period and requires an active equity account selected for retained earnings.
- Closing journals reverse income and expense balances and transfer the net result into retained earnings, separately for each currency. The close action records the actor, timestamp, selected account and closing journal references in the append-only finance audit log.
- Journal posting now checks the matching accounting period and rejects postings into a closed period. Legacy dates without a configured period retain the existing posting behavior.
- Posted closing journals remain immutable. Corrections require a separately prepared reversal journal; period reopening is not exposed.
- Added regression tests for profit transfer, balance, audit record, closed-period posting rejection, draft-journal close blocking, staff-only access and overlapping period rejection.
- Profit & Loss excludes flagged closing journals so historical period performance remains visible; the Balance Sheet includes closing journals so the retained-earnings transfer is reflected.
- Added tests for zero-net periods, multi-currency closing, net-loss transfer and financial statements after close. CI is pending for the latest commits. These are operational development controls only; production migration, independent finance approval and statutory audit controls have not been performed.


## ETG Help & Support milestone — 2026-12-26
- Added a dedicated support ticket workflow at /support/ for authenticated customers and staff.
- Customers can create tickets, see only their own requests, follow replies and respond while a ticket is open. Staff can review the global queue, reply, assign themselves on first response and move tickets through open, in-progress, waiting-customer, resolved and closed states.
- Ticket status changes are recorded in Django's admin LogEntry audit trail. Ticket replies retain author and timestamp; tickets are protected from cross-customer access.
- Added staff/customer access tests and integrated the support app into Django settings and URL routing. Added Help & Support links to ETG sidebar and Quick Actions.
- No external helpdesk, email notification or live-chat provider is connected. Support availability is not represented as 24/7.


## ETG Global Connect — 2026-12-26
- Added a provider directory and workspace-level integration connection registry, with categories for social, messaging, productivity/cloud, developer tools, commerce, meetings, payments and logistics. Seed catalogue covers Google Workspace, Microsoft 365, WhatsApp Business, Telegram, Meta, Instagram, X, GitHub, Zoom, Shopify, WooCommerce, Salesforce, Stripe, PayPal, MTN MoMo, Airtel Money, AWS, Render, SendGrid, Twilio and DHL Express.
- Added a staff-only management workspace for status, configuration reference and operational notes. Configuration references are names of environment variables/secrets-manager keys only; secret values must never be entered or stored in these records.
- Connected status is protected: staff cannot manually select it. A provider adapter must report a successful verification through the connection service before the record can become connected.
- Added customer/staff directory and staff management routes, dashboard links, migration seed catalogue and access/security tests.
- No external provider OAuth/API credentials or provider adapters are configured by this milestone. Seeded providers remain planned/available until configured and successfully verified.


## ETG AI Assistant — 2026-12-26
- Added the `ai_assistant` Django app and a mobile-friendly ETG AI workspace at `/ai/`, with 14 division scopes, private conversation lists, message history, conversation creation and archiving.
- Conversations and messages are owner-scoped at every page/API lookup. User messages are length-limited and the initial workspace enforces a per-user hourly message cap.
- Added staff-only provider metadata settings at `/ai/business-os/provider/`. Only provider/model/HTTPS endpoint and an environment-variable or secrets-manager key reference can be recorded; secret values are not accepted or stored.
- Added a provider status endpoint and clear unavailable-state messaging. No AI-generated responses, tool actions, or external provider calls are enabled until a real adapter, secret configuration, and verification workflow are implemented.
- Added migration, admin read-only oversight, access/privacy/rate-limit tests and dashboard navigation.


### ETG AI provider adapter — 2026-12-26
- Added an OpenAI-compatible chat-completions adapter with bounded request history, a 20-second timeout, response-size limit, output validation and a strict division-aware system instruction.
- Outbound calls are disabled unless the provider endpoint uses HTTPS on port 443, its exact hostname appears in `ETG_AI_ALLOWED_HOSTS`, the credential reference is a valid environment-variable name, and that environment variable contains a secret.
- Provider secrets are read from process environment at runtime only; no secret values are stored in the database or written to logs. Provider errors are reduced to safe user-facing messages.
- The conversation UI now saves the user's message and stores an assistant response only after a valid provider response. If readiness checks fail or the provider is unavailable, the user message remains saved and no fabricated answer is inserted.
- Added tests for allowlist enforcement, environment-secret readiness, invalid endpoints/references, blocked unallowlisted calls and mocked successful provider responses.
- No provider host has been allowlisted and no live API credential has been configured by this change. Therefore live AI replies remain disabled in the current deployment.


## ETG AI — public marketplace knowledge retrieval (2026-12-26)
- [x] Added bounded public catalogue retrieval for ETG AI general and marketplace conversations only (maximum five matches).
- [x] Retrieval includes only active products in active categories, owned by Enock Shopping Center or a verified seller; pending/unverified sellers and draft/inactive listings are excluded.
- [x] Context contains only public product name, category, displayed price/currency, public store name, coarse in-stock status and a short public description. SKU, exact stock quantity, seller accounts, customer orders, balances, staff data, payment records and delivery/GPS data are excluded.
- [x] Catalogue text is explicitly treated as untrusted reference data; the assistant is instructed not to infer delivery, warranties, discounts or seller contact details.
- [x] Added regression coverage for verified-seller/platform listings, draft and pending-seller exclusion, inactive categories, unmatched queries and division scoping.
- [ ] Run integrated AI assistant tests and CI; review query relevance and provider-side privacy notice before enabling a live external provider. No provider credentials or production configuration were changed.


## ETG AI — explicit external-provider consent (2026-12-26)
- [x] Added a versioned per-user consent record with grant and revocation timestamps.
- [x] Provider requests are blocked in the service layer unless the conversation owner has current, unrevoked consent; UI state alone cannot bypass this guard.
- [x] Added a clear workspace notice describing conversation messages, division context and limited public catalogue context sent to the configured provider, plus the provider's own processing terms.
- [x] Added active grant and revoke controls; revocation blocks subsequent provider requests. Previously transmitted data cannot be recalled.
- [x] Exposed the current consent state in the owner-scoped conversation API.
- [x] Added tests for missing consent, grant confirmation, revocation and successful provider response with consent.
- [ ] Re-run the full test suite and verify the new consent migration in CI. A previous run failed on a malformed test import introduced during the catalogue-test edit; the import was corrected in a subsequent commit.
- [ ] Complete provider-specific legal/privacy review before enabling a production provider. No provider credentials or production data were changed.


## ETG News & Updates — editorial publishing foundation (2026-12-26)
- Added staff-managed NewsAnnouncement records in the notifications app with company/product/education/community categories, summary and full body, publication state, publication timestamp and author attribution.
- Staff manage announcements through Django Admin; new records are automatically attributed to the creating staff account. Drafts and future-dated items remain hidden.
- The ETG dashboard now displays up to three published announcements and links to /news/; the public news feed lists only explicitly published items whose publication timestamp has arrived.
- Regression tests cover dashboard/feed visibility, draft exclusion, future-dated exclusion and the empty state.
- This is an editorial publishing foundation, not an automated news feed or proof of external company partnerships. Staff must verify facts and approve publication. CI validation is pending; no production migration or deployment has been performed.


## ETG dashboard — vision, conversion and trust panels (2026-12-26)
- Added the ETG Worldwide Vision panel with the stated ambition: “A smarter, connected and prosperous world,” and a Uganda-to-global technology mission.
- Added Grow Your Business panel linked to Seller Centre and Join ETG Today panel linked to the existing registration route. These are navigation/conversion panels; full guided partner and customer onboarding remains future work.
- Added a trust-information strip covering account controls/privacy, Uganda-first global reach, support ticket access and verified-provider status.
- Copy deliberately avoids unsupported claims: no absolute security guarantee, no 24/7 staffed support promise and no claim that unverified providers are connected.
- Added dashboard regression assertions and updated the image-to-repository parity checklist. CI for these latest changes is pending; no production deployment or database migration was performed.


## ETG AI dashboard status transparency (2026-12-26)
- Connected the ETG global dashboard to the AI assistant's actual provider-readiness check and the signed-in user's current, versioned external-AI consent state.
- Dashboard now distinguishes an unavailable/unconfigured provider from a ready provider, and does not imply that provider readiness alone authorises sending conversation data. Users are directed to the AI workspace to review the notice and grant or revoke permission.
- Added regression tests for unconfigured provider state and user consent display. No provider secrets, private business data or live provider requests are exposed by the dashboard.
- Corrected a stray literal newline escape in the Quick Actions markup while updating the template.
- Dashboard image-parity checklist updated. Latest CI for this batch is pending; no production deployment or database migration performed.


## ETG Global Connect — dashboard connection-state summaries (2026-12-26)
- Replaced the dashboard's static, generic “Not connected” integration cards with category summaries derived from the Global Connect provider and connection records.
- Categories show listed-provider totals, only service-verified connected counts, pending/setup or disconnected counts, and providers needing attention. A category with no listed providers is explicitly labelled as such.
- Added a regression test that creates an available integration and marks another connected only through `record_successful_connection_check`; dashboard totals are checked against the seeded provider catalogue.
- This is status reporting, not a claim that OAuth, provider APIs, secret vaults, webhooks or scheduled health checks are implemented. The dashboard links to the integration directory for details.
- AI dashboard readiness/consent work is also committed; CI is still running for the latest combined branch changes. No production deployment or database migration performed.


## ETG Partner Network — organisation directory and partnership intake
- [x] Partner organisation records with prospect, under-review, verified and suspended states.
- [x] Public directory displays only organisations explicitly marked both verified and public; non-verified records cannot remain public when saved.
- [x] Public partnership proposal form with server-side required-field, email and category validation plus a basic honeypot.
- [x] Enquiries remain unapproved by default and are separate from partner records or signed agreements.
- [x] Staff-only enquiry review screen, status updates and Django admin records.
- [x] Dashboard Partner Network card links to the public directory and staff review workspace.
- [ ] Email acknowledgement/notifications, document due diligence, signed agreement/e-signature, partner portal, risk scoring and country-specific legal checks.
- [x] GitHub CI run 51904051430 passed Django system checks, migration consistency and automated tests on branch solid-invention. Production deployment/migration remains unapproved and was not performed.


## ETG International Trade & Opportunities — foundation
- [x] Trade opportunity records for import, export, distribution and investment categories, with origin/destination, product/sector, public summary, description, indicative commercial fields, expiry and publication controls.
- [x] Public trade directory displays only explicitly public, published opportunities within their publication window; draft, private, closed and expired records are excluded.
- [x] Private opportunity contact email is not rendered on the public page.
- [x] Public trade enquiry form validates required fields, email, enquiry type and message length; includes a basic honeypot and stores enquiries as NEW.
- [x] Opportunity enquiries are linked only to a currently published public opportunity; general trade enquiries are also accepted.
- [x] Staff-only trade enquiry review page, status workflow and Django admin records.
- [x] Dashboard Global Trade tile and panel now link to the public workspace; staff receive a review link.
- [ ] Supplier/buyer verification, document and compliance checks, customs/tariff data, shipping quotations, trade finance, contract/e-signature, escrow, dispute resolution, external trade data and payment/settlement integrations.
- [ ] Run migration and automated tests in CI before treating this module as validated. No live trade listings are seeded; no real suppliers, buyers, deals or transactions are represented.


## ETG Global Trade — supplier/buyer applications and internal compliance register
- [x] Added supplier, buyer and combined business-profile applications with contact, country, sector, website and short public description.
- [x] New profiles default to pending and private. Only profiles explicitly reviewed as verified and marked public appear in the directory.
- [x] Staff-only review queue captures reviewer, timestamp and private internal notes; status changes are recorded in the admin audit log.
- [x] Added public supplier/buyer directory and application form; public pages do not expose contact email or private review notes.
- [x] Added an internal compliance-review register linked to trade opportunities, with origin/destination checks, document-reference checklist, private notes, reviewer and timestamp.
- [x] Dashboard Global Trade panel now links to the directory, application form and staff review workspaces.
- [ ] This is an internal business-review workflow only. No identity/business-document upload, external company registry validation, sanctions screening, legal advice, customs clearance, government approval, certification or secure evidence vault is implemented.
- [ ] Run Django checks, migration consistency and automated tests in CI before treating this addition as validated. No production migration or deployment has been performed.


## ETG Trade Evidence Register — metadata and review foundation
- [x] Added a staff-only evidence register linked to each internal trade compliance review.
- [x] Staff can record document type/title, issuing country, reference number, private storage alias/object key, SHA-256 checksum, MIME type and file size.
- [x] Validates SHA-256 format and rejects public URLs, absolute paths and path-traversal object keys.
- [x] Staff can mark evidence pending, accepted for internal file, rejected/unreadable or replacement requested; reviewer and timestamp are recorded.
- [x] Evidence metadata is available in Django Admin and the ETG dashboard links to the restricted register.
- [ ] This is metadata-only. No document bytes are uploaded, downloaded, served, scanned or stored by this feature. A durable private object-storage provider, encryption/key management, malware scanning, signed short-lived retrieval, access audit and retention/deletion policy must be implemented before real documents are handled.
- [ ] CI validation for the evidence-register addition is pending. Do not deploy or run production migrations without approval.


### Private trade-storage security verification foundation
- [x] Added an S3-compatible verification adapter using the AWS SDK (boto3); no provider secrets are stored in source control.
- [x] Storage is disabled by default and requires explicit environment configuration.
- [x] Staff can manually trigger a bucket security check from the restricted evidence register.
- [x] Verification requires bucket reachability, all four S3 Block Public Access controls, BucketOwnerEnforced object ownership, and server-side encryption (SSE-S3 or SSE-KMS).
- [x] If a KMS key ID is configured, the bucket's default encryption must use that exact key.
- [x] Custom storage endpoints must use HTTPS; provider errors are not exposed to staff.
- [x] Added `docs/ETG_PRIVATE_STORAGE_SETUP.md` with bucket controls, environment variables, least-privilege verification permissions and go-live prerequisites.
- [ ] This is verification only: no test object, evidence upload, download, public URL or presigned URL is created.
- [ ] Actual document handling remains disabled pending a provisioned provider, least-privilege IAM policy, encryption/key ownership review, malware scanning/quarantine, short-lived controlled retrieval, access audit and retention/deletion process.
- [ ] CI for this storage verification milestone is pending. Do not enable storage or deploy until configuration and CI are independently verified.


### Trade evidence malware-scan gate — state machine foundation
- [x] Added scan states: not scanned, queued, clean, infected and error.
- [x] Added scanner identity, scan reference and scan timestamp fields.
- [x] Added an internal trusted-result service with transaction locking and validation; there is no public endpoint for submitting scan results.
- [x] Evidence cannot be marked accepted until a trusted scanner result is clean.
- [x] Infected/error results return the evidence record to pending review and clear prior staff acceptance.
- [x] Scanner fields are read-only in Django Admin; the staff evidence register displays scan state.
- [ ] No scanner engine, upload stream, quarantine object storage or background worker is connected yet. No file is scanned by this state machine alone.
- [ ] CI for the scan-state migration and gate tests is pending. Actual file handling remains disabled.


### Append-only malware scan audit history
- [x] Added a separate scan-event record for each trusted scanner result.
- [x] Stores scanner identity, scan reference, outcome and completion timestamp.
- [x] Scan events are immutable through model save/delete guards and read-only Django Admin.
- [x] Evidence register displays scan history for staff review.
- [ ] CI validation for scan state, event migration and audit tests is pending.
- [ ] Scanner engine, queue worker, quarantine bucket and actual file scanning are not connected; no file is uploaded or scanned yet.


### Private ClamAV scanner worker foundation
- [x] Added a bounded ClamAV INSTREAM client with host/port/timeout validation, maximum byte limit and SHA-256 calculation.
- [x] Added a private Django management-command worker; no public HTTP scanner endpoint.
- [x] Worker requires both scanning and private storage feature switches and a successful private-bucket control verification before starting.
- [x] Worker claims queued evidence under a database row lock and reads only the dedicated quarantine backend/prefix.
- [x] Worker compares object length, scanned byte count and SHA-256 with recorded metadata; all failures become ERROR, never CLEAN.
- [x] Added scan-in-progress state, lease timestamps, ten-minute stale-lease recovery and graceful SIGTERM handling.
- [x] Re-scans clear earlier staff acceptance while the scan is pending.
- [x] Added tests for ClamAV protocol outcomes, invalid hosts, size limits, disabled worker and quarantine-only object access.
- [x] Added operational guide at docs/ETG_MALWARE_SCAN_WORKER.md.
- [ ] CI for worker, protocol tests and migrations is pending.
- [ ] No ClamAV daemon or private bucket has been provisioned; worker is not deployed and both feature switches remain false.
- [ ] No upload, quarantine writer, clean-object promotion or retrieval path exists yet.


### Quarantine upload service foundation
- [x] Added a server-side quarantine writer with upload and malware-scan feature switches disabled by default.
- [x] Requires verified private bucket controls and an enabled malware-scan pipeline before accepting bytes.
- [x] Uses a generated UUID object key under the quarantine/ prefix; caller-supplied paths and filenames are never used as storage keys.
- [x] Enforces a hard byte limit while streaming and validates PDF, JPEG, PNG or WebP file signatures rather than trusting browser MIME or filename extensions.
- [x] Calculates SHA-256 and size while streaming; stores as application/octet-stream with attachment disposition and a server-side detected-type metadata value.
- [x] Provider failures are sanitised; the helper exposes no public URL, presigned URL, download or clean-object promotion.
- [ ] The upload helper is not yet exposed by a web form or route; no documents can be uploaded through ETG's UI.
- [ ] Add database record/queue orchestration, cleanup recovery, authenticated staff upload UI, private retrieval, access auditing and retention before production use.
- [ ] No storage bucket or ClamAV daemon is provisioned; feature switches remain false.


### Staff trade-evidence quarantine upload workflow
- [x] Added a staff-only POST upload route and multipart form, hidden while the upload feature switch is off.
- [x] Validates evidence type, title and uploaded file; uses server-detected content type, generated quarantine key, checksum and actual byte count.
- [x] Creates the evidence record as QUEUED/PENDING only after the private quarantine write succeeds.
- [x] Records staff audit history without storing or exposing the original filename or file contents in the audit message.
- [x] Attempts to remove the quarantine object if database validation or record creation fails.
- [x] Customer accounts cannot use the staff-only upload route; uploads are never accepted as clean or approved.
- [ ] Add robust orphan-object reconciliation, restricted staff retrieval after clean scan and approval, and retention/deletion policy.
- [ ] Upload remains disabled by default; no bucket, scanner daemon or worker service is provisioned.


## ETG trade evidence quarantine recovery — 2026-12-26
- [x] Added `reconcile_trade_quarantine` management command to enumerate objects under the private `quarantine/` prefix using paginated S3 listing.
- [x] Default execution is report-only; deletion requires explicit `--delete`.
- [x] Only objects older than the configured age threshold (default 24 hours) are eligible; threshold is bounded to 1–8760 hours.
- [x] Any object key referenced by any ETG trade evidence record is retained, regardless of scan/review state; newer objects are retained.
- [x] Added regression tests for dry-run, age filtering, linked-object retention, explicit deletion and fail-closed storage readiness.
- [x] Confirmed `requirements.txt` includes `boto3`, required for S3-compatible private object storage on hosting.
- [ ] Private bucket and hosting environment variables remain unconfigured; do not run deletion or enable uploads in production until storage permissions, backups and retention policy are approved.


## ETG trade evidence approved-storage promotion — 2026-12-26
- [x] Added a controlled promotion service and management command for evidence that is both scanner-CLEAN and explicitly staff-ACCEPTED.
- [x] Promotion copies only from `quarantine/` to a separate `approved/` prefix in the same private bucket; it verifies source and destination size and SHA-256 metadata.
- [x] Database storage pointer changes only after the approved copy passes integrity checks; source quarantine cleanup runs after transaction commit.
- [x] Failed copy/integrity/database operations retain the original quarantine pointer and attempt to remove the incomplete destination copy.
- [x] Added regression tests for eligible promotion, pending review, non-clean scan and failed destination integrity.
- [ ] Authenticated staff retrieval, access audit, retention policy and secure deletion remain future work. No public/presigned links are created.
- [ ] Promotion is not enabled in hosting: private bucket and worker configuration remain unprovisioned.


## ETG secure trade-document retrieval — 2026-12-26
- [x] Added staff-only authenticated retrieval for evidence in the approved private storage prefix.
- [x] Retrieval requires CLEAN malware scan, ACCEPTED staff review, approved storage alias/prefix, verified private bucket controls and matching object size/SHA-256 metadata.
- [x] Files stream through the authenticated Django response as attachment with private no-store cache headers and MIME sniffing disabled; no public or presigned URL is generated.
- [x] Added immutable access events retaining the staff account, evidence record, approved object key, delivery method and timestamp; read-only Django Admin audit view.
- [x] Added staff register action only for eligible evidence and migration/tests.
- [ ] Retention policy, secure deletion, backup policy and operational hosting configuration remain future work.


## ETG trade evidence retention and secure deletion — 2026-12-26
- [x] New evidence receives a configurable retention date; default policy is 3650 days and is documented as an internal setting, not a legal conclusion.
- [x] Added legal-hold fields with required reason, responsible staff identity and timestamp; evidence under hold is excluded from deletion.
- [x] Added report-only-by-default `delete_expired_trade_evidence` management command; actual deletion requires explicit `--delete` and a single-use approval record created by a superuser in Django Admin. The CLI cannot impersonate a superuser by supplying a username.
- [x] Deletion eligibility is conservative: only expired, clean-scanned, staff-accepted evidence in the private approved prefix qualifies; unresolved and held records remain.
- [x] Every deletion request/outcome is stored in append-only audit events; successful object deletion retains database metadata and all historical audit records.
- [x] Staff retrieval is blocked after storage deletion; deletion failures remain visible for investigation/retry.
- [x] Added tests for retention defaults, legal holds, dry-run, superuser authorisation, deletion audit and unresolved evidence protection.
- [ ] Production retention schedule, legal review, storage versioning/backups/lifecycle, private bucket and scanner/worker provisioning remain pending. No production deletion or scheduled task has run.
- Reference: `docs/ETG_TRADE_EVIDENCE_RETENTION.md`.


## ETG customer privacy centre and data-rights requests — 2026-12-26
- [x] Added authenticated customer privacy centre for access, portability, correction, deletion, restriction/objection and privacy-concern requests.
- [x] Requests are account-bound, reference-numbered and customer-visible only to their owner; customers can withdraw only before staff review.
- [x] Added staff review/assignment/status workflow in Django Admin with internal notes and append-only actor/status/timestamp history.
- [x] Added tests for authentication, ownership isolation, request submission, invalid types, withdrawal boundaries, immutable audit and no automatic account deletion.
- [x] Added customer navigation link and operational documentation at `docs/ETG_CUSTOMER_PRIVACY_CENTRE.md`.
- [ ] Actual export, correction, restriction and deletion fulfilment, identity re-verification for sensitive requests, customer notifications, statutory response-time policy and legal review remain future work. Requests do not automatically change or erase customer records.
- [ ] Migration and full CI validation pending; no production migration or account deletion has been performed.


## ETG customer privacy notifications and staff tracking — 2026-12-26
- [x] Customer submissions create an account-scoped in-app notification using the existing ETG Notifications model.
- [x] Authorised staff status changes notify only the requester; notification copy excludes request descriptions and internal staff notes.
- [x] Existing authenticated notification API continues to enforce per-user notification ownership.
- [x] Added staff-only /business-os/privacy-requests/ queue with open, unassigned, over-seven-day and completed metrics, plus status/assignment filters and Admin review links.
- [x] Added regression tests for notification creation, privacy-safe message content, staff-only queue access and queue rendering.
- [ ] Email/SMS delivery, escalation scheduling, legally approved response targets and controlled request fulfilment remain pending. Seven-day ageing is an operational indicator, not a statutory deadline.
- [ ] Full CI validation is running; no production deployment or migration has been performed.


## ETG Customer Communication Centre — 2026-12-26
- [x] Reused the existing Support Desk and privacy-rights workflow; no duplicate customer-service application was created.
- [x] Added an authenticated customer communication hub combining the customer's own support-ticket count/recent tickets, privacy-request count/recent requests and unread in-app notification count.
- [x] Added account navigation to the Communication Centre.
- [x] Support ticket creation sends a receipt notification to the ticket owner.
- [x] Staff replies and ticket status changes send safe notifications to the requester; customer replies notify the assigned support agent where assigned.
- [x] Notification messages contain reference/status only and never copy ticket conversation text.
- [x] Added tests for customer data isolation, ticket receipt notifications and safe staff-reply notification content.
- [ ] Email/SMS delivery, real-time chat, file attachments, service-level targets, escalation automation and integrated staff assignment dashboard remain pending.
- [ ] CI validation for the latest combined privacy notification and communication-centre changes is pending. No production deployment or migration performed.


## ETG Staff Customer Care Dashboard — 2026-12-26
- [x] Added a staff-only unified queue reusing existing SupportTicket and CustomerDataRightsRequest records; no duplicate customer-care data models.
- [x] Dashboard metrics cover open, unassigned and seven-day-ageing support tickets plus active, unassigned and seven-day-ageing privacy requests.
- [x] Added work-type, status, assignment and age filters; oldest items appear first with a bounded queue.
- [x] Added staff self-assignment for support tickets with Django admin audit logging; privacy assignment and detailed review remain in the protected privacy review/admin workflow.
- [x] Queue overview intentionally excludes privacy descriptions, affected-data details, ticket reply bodies and internal privacy notes.
- [x] Links open the protected support conversation, staff privacy queue and Django Admin privacy review.
- [x] Added tests for staff-only access, customer isolation, queue filters, metric counts, private-description exclusion and assignment audit.
- [ ] Confirm integrated CI after this dashboard change. Seven-day ageing is an operational indicator only, not a statutory deadline or legal conclusion.
- [ ] Privacy assignment is managed in the existing admin review screen; unified inline assignment, response analytics, email/SMS and automated escalation remain future work.
- [ ] No production deployment or production database migration has been performed.


## ETG Customer Care assignment and workload — 2026-12-26
- [x] Added staff self-assignment for privacy-rights requests from the unified queue; assignment is protected by staff-only POST access and a database row lock.
- [x] Assignment changes append an immutable CustomerDataRightsEvent entry and create a Django Admin audit entry without copying customer descriptions or staff notes.
- [x] Added per-staff active support-ticket and active privacy-request workload counts.
- [x] Added tests for privacy assignment, customer denial, append-only event history and admin audit.
- [ ] Staff capacity balancing, reassignment approval rules, response-time analytics and escalation automation remain future work.
- [ ] CI for the latest dashboard and assignment changes is pending; no production deployment or migration has been performed.


## Customer Care response history and performance reporting (2026-12-26)
- [x] Staff-only 7/30/90-day reporting window for support and privacy operations.
- [x] First-response timing uses the first staff-authored ticket reply; customer replies do not count as staff responses.
- [x] Resolution timing uses recorded ticket `resolved_at`; unresolved tickets are excluded from averages.
- [x] Privacy completion timing uses recorded `closed_at` for completed requests; open requests are excluded.
- [x] Team activity aggregates assigned tickets, staff reply counts and privacy audit-event counts.
- [x] Regression tests cover calculations, reporting-window validation, staff-only access and exclusion of message bodies, privacy descriptions and internal notes.
- [ ] Historical trend charts, response SLA configuration, escalation automation and exportable management reports remain planned. Metrics are operational indicators, not legal deadlines or individual performance ratings.
- [ ] CI execution and integrated regression verification pending; no production migration or deployment performed.


## Customer Care response targets and escalation — 2026-12-26

- Staff Customer Care queue evaluates active support tickets against configurable internal response targets: urgent 4h, high 12h, normal 48h and low 72h by default. Deployments may override these through the `ETG_SUPPORT_SLA_HOURS` Django setting; invalid/non-positive values fall back to safe defaults.
- Dashboard adds an overdue-target metric, per-ticket target state and a staff-only POST escalation action. Escalation raises ticket priority to urgent and appends a Django Admin audit entry for supervisor review.
- Resolved/closed and not-yet-overdue tickets cannot be escalated. Customer access is denied. Targets are operational service goals, not legal deadlines or promises of staffed coverage.
- Regression coverage added for overdue calculations, staff escalation/audit, customer denial and non-overdue protection. CI validation pending.
- No database model/migration, new package, production deployment or production data change was introduced.



## Customer Care privacy-request escalation — 2026-12-26

- Active privacy requests receive a configurable operational review-age indicator (default 7 days; override with `ETG_PRIVACY_REVIEW_TARGET_DAYS`). This is not a statutory deadline or legal determination.
- Staff can escalate an overdue privacy request to a selected active staff supervisor. The assignment is protected by a row lock, and an append-only CustomerDataRightsEvent plus Django Admin audit entry records the action.
- The selected supervisor receives an in-app notification containing only the request reference and dashboard instruction; no customer description or staff note is included.
- Customer access is denied; non-overdue and inactive requests cannot be escalated. Regression tests added. CI verification pending.
- No schema migration, new dependency, production deployment or production data change.


## ETG Supervisor Control Centre — Customer Care workload governance (2026-12-26)

- [x] Staff-only supervisor control-centre route and mobile-responsive workspace.
- [x] Aggregate active ticket/privacy workload, unassigned backlog and overdue operational targets.
- [x] Staff workload table counts active assigned tickets and privacy requests; explicitly not presented as a staff quality score.
- [x] Staff can reassign active unassigned support tickets to an active staff member; admin audit and content-minimised in-app notification are recorded.
- [x] Staff can reassign active privacy requests to an active staff member; append-only privacy event, admin audit and content-minimised notification are recorded.
- [x] Recent escalation history shows audit metadata only, not customer descriptions or conversation content.
- [x] Reassignment endpoints require authenticated staff, POST, an active staff assignee and an active case; database row locks protect concurrent changes.
- [ ] Division-level workload attribution is not available because current support and privacy request models do not include a division field. This milestone is therefore shared Customer Care only, not a full all-division supervisor console.
- [ ] Workload capacity limits, configurable staffing targets, trend charts, division routing and on-call schedules remain future work.
- [ ] CI validation pending. No new model, migration, package or production deployment was introduced.


## ETG division access governance foundation (2026-12-26)

- [x] Central division access policy defines all 14 ETG divisions and four ordered division roles: viewer, staff, supervisor and division owner.
- [x] Access is backed by Django Groups, avoiding new role tables and database migrations.
- [x] Superuser accounts retain immutable group-owner authority; a separate ETG:GROUP:ADMIN group grants staff-wide application scope without superuser privileges.
- [x] Non-staff accounts cannot obtain division access merely by membership in a group.
- [x] Owner-only Division Access Control Centre grants/revokes scoped roles for active staff, validates division/role choices and writes Django admin audit entries.
- [x] Business OS exposes the access-control shortcut only to superusers.
- [x] Reusable division_access_required() decorator and has_division_access() policy are available for explicit enforcement on division endpoints.
- [ ] Existing application endpoints are not automatically restricted by the new division policy yet; each operational module must be connected to the policy and tested before division-level access can be claimed.
- [ ] Staff role onboarding/offboarding automation, dual approval for sensitive grants, access expiry, periodic recertification and access reports remain planned.
- [ ] No new dependency, model or migration. CI validation pending; no production deployment or live permission assignment performed.


## Division governance integration — Finance module

- Added a DRF permission policy for the ETG Finance division. Staff status alone no longer grants access to Group Finance APIs.
- Finance viewers may read; Finance staff may submit routine records; Finance supervisors may perform approvals, settlements, journal posting, reconciliation and accounting-period closure.
- Superusers retain global owner access through the central access-control policy.
- Added regression coverage for unscoped staff denial, viewer read-only access, finance staff submission and supervisor-only approvals.
- This is module-level Finance access. It does **not** yet implement record-by-record access partitions for each operating division; financial records still need a reviewed ownership/visibility model before that can be claimed.
- No new dependency, model, migration, production data change or deployment was introduced. CI validation is pending.


## Division governance integration — Logistics dispatch

- Added a Logistics-specific DRF permission policy to the shipment dispatch board and dispatch assignment endpoint.
- The dispatch board requires an explicit Logistics viewer (or higher) role. Assigning/reassigning a delivery partner, driver and vehicle requires Logistics supervisor (or higher).
- Ordinary staff without Logistics scope are denied. Customers and seller-facing shipment/fulfilment flows retain their existing authentication and ownership rules.
- Added regression coverage for unscoped staff denial, viewer board access and viewer assignment denial.
- This is a targeted dispatch integration only. Shipment status transitions, QR/OTP scanner, exception review, location updates, and staff web console remain on their previous staff checks pending a separate review; do not claim all Logistics endpoints are division-isolated.
- No new dependency, model, migration, production data change or deployment was introduced. CI validation is pending.


## CI regression repair — 2026-12-26

The first full CI run after Finance/Logistics governance changes exposed existing Customer Care regressions. The repair on `solid-invention`:

- Keeps related foreign-key IDs selected when Customer Care metrics use `only()` with `select_related()`, preventing Django deferred-field errors.
- Corrects the privacy escalation guard to check the returned `overdue` boolean rather than treating the result dictionary as a boolean. Non-overdue privacy requests must remain unchanged.
- Makes the supervisor control centre's support queue show all active tickets, including already assigned work, with assignment state visible. This makes the displayed queue consistent with its reassignment purpose; the separate unassigned metric remains accurate.
- Preserves privacy-description minimisation and existing staff-only checks.

Validation: the preceding run completed 540 tests with 2 failures and 9 errors. This repair has been committed to the feature branch and requires a fresh CI run; do not treat it as passed until Actions confirms it. No production database, deployment, or migration was touched.


## Enock Shopping Center division access — 2026-12-26

Implemented Shopping division gates for catalogue administration, seller profile administration, and product moderation:

- Public catalogue GET requests remain available. Staff can see inactive/pending listings only when they have at least Shopping viewer scope.
- Product creation/updates by ETG staff require Shopping staff scope. Ordinary sellers retain their existing product ownership workflow; seller object checks continue to restrict edits to their own listings.
- Category writes require Shopping supervisor scope.
- Seller profile reads remain public as before. Sellers can still edit their own profiles; ETG staff changing another seller profile require Shopping supervisor scope.
- Product moderation queue requires Shopping viewer scope; approve/reject POST actions require Shopping supervisor scope.
- Added regression coverage for unscoped staff, viewer read-only access, staff operational access, supervisor category/moderation access, and seller-owned profile behavior.

Boundaries deliberately preserved: public browsing, cart, checkout, customer-owned orders/refunds, seller product workflows and seller order visibility have not been placed behind Shopping division gates. Logistics fulfilment and Finance refund review remain in their respective governance workstreams. This is module-level access; it does not create per-region or per-seller ETG staff partitions.

Validation: changes committed to the feature branch; fresh GitHub Actions verification required. No schema migrations, production data changes, or deployment.


## Customer Care reporting test expectation — 2026-12-26

The CI rerun exposed one remaining assertion mismatch: the performance test fixture creates one baseline privacy request in setUp and then creates a second completed request in the measurement test. The 30-day received total correctly includes both, so the expected value is 2 (not 1). The production aggregation is unchanged; only the test expectation is corrected to match the metric definition.


## Shopping governance CI repair — 2026-12-26

- CI found that the seller-governance test fixture created users without unique email values; the custom user model requires unique email addresses. Fixtures now use distinct test addresses.
- Existing product-moderation workflow tests predated division-scoped permissions and used an unscoped staff account. Their moderator fixture now receives the Shopping supervisor role, while dedicated governance tests continue to verify unscoped denial and viewer read-only behaviour.
- The non-pending moderation test therefore reaches the intended pending-only object lookup and continues to expect 404 after authorisation.
- These are test-fixture corrections; production access rules are unchanged. **Correction committed; fresh CI verification pending.**


## Finance governance integration — marketplace refund review (2026-12-26)

- Refund request submission and customer request tracking remain available to authenticated customers under existing order ownership checks.
- ETG Finance viewers (and higher roles) can inspect the refund review queue; ordinary staff without Finance scope no longer receive global refund visibility.
- Refund approval/rejection is a Finance supervisor action. The shared Finance permission policy retains superuser owner override.
- Added regression tests for unscoped staff denial, Finance viewer read-only access, and supervisor review access through the existing superuser owner test.
- Approval still does not mark a refund as paid or trigger a payment-provider transfer; actual settlement remains a separately controlled Finance workflow.
- No schema migration, new dependency, production data change or deployment. CI verification pending.


## Finance governance integration — seller payout administration (2026-12-26)

- Seller payout records remain created through the seller-owned, idempotent payout-request API; staff cannot create or delete payout records through Django Admin.
- Finance viewers can inspect payout records and immutable payout event history.
- Finance supervisors can manage payout status transitions and settlement evidence through the existing controlled admin workflow.
- Unscoped staff cannot access payout administration. Superuser owner override follows the central division policy.
- Added admin permission regression tests for unscoped staff, Finance viewers and Finance supervisors.
- Existing settlement evidence requirements and settlement service remain in place. Provider execution is not represented as automated/live.
- No model/migration, dependency, production data change or deployment. CI verification pending.


## Refund access test pagination correction (2026-12-26)

- Latest full CI run completed with 556 tests and two failures confined to refund-access test assertions: the DRF list endpoint returns a paginated response object.
- Updated the two assertions to inspect `results` rather than counting pagination metadata keys.
- Production refund filtering and permission behaviour were not changed by this correction.
- Correction committed as `6681af7f9e9cc5cd134c63032d4d81020cb9fe95`; fresh CI verification pending.



## Finance operational control centre — unified queues (2026-12-26)

- Added the read-only Finance endpoint `/api/admin/group-finance/operations/queues/` to present customer refund requests and seller payout records in one staff workspace.
- Queue rows include their existing approval/settlement history and operational evidence references; payout destination references are intentionally excluded.
- Added currency-and-status totals independently for refunds and payouts. Different currencies are never combined.
- Finance division Viewer+ access is inherited from the existing Finance API permission; the endpoint has no write methods. Review and settlement remain separate, controlled workflows.
- Automated tests cover unscoped-staff denial, viewer read access, read-only behaviour, amount grouping and destination-reference exclusion.
- No new dependency or database migration. Provider transfers and bank/mobile-money statement reconciliation remain external integrations; this queue does not initiate payments.
- Latest baseline CI for the preceding refund pagination correction passed. CI for this new queue change is pending; no production deployment or live financial-record changes.


## Finance operations workspace — dashboard integration (2026-12-26)

- Added staff-only browser workspace at `/business-os/finance-operations/` for the Finance-scoped combined refund and seller-payout queues.
- Workspace calls the read-only Finance API; Finance Viewer+ access is enforced by the API, while unscoped staff receive an access error rather than broad financial data.
- Added mobile and desktop navigation from the ETG global dashboard and a shortcut in Business OS.
- Workspace supports search, independent status filters, currency/status totals, review/settlement metadata and expandable event history.
- No approval, settlement, transfer or mutation controls are exposed. No new dependency or migration.
- Added staff-route access tests. CI verification pending; no production deployment.


## Finance operations queue CI assertion correction (2026-12-26)

- The full CI run on the Finance workspace commit reached 561 tests; 560 passed and one assertion expected HTTP 405 for a Finance Viewer POST.
- The endpoint's Finance permission class correctly denies viewer write access with HTTP 403 before method dispatch. The test now asserts 403 and documents why; no endpoint permission was weakened.
- Django system check, dependency installation and migration-file check passed in the failed run. The corrected test still requires a fresh CI run on the new branch head.
- No schema migration, new dependency, production deployment or production data change.


## Seller payout approval and evidence settlement — API and workspace integration (2026-12-26)

- Added Finance Supervisor-only API actions to approve a pending seller payout for processing or cancel it with a reason.
- Added a separate settlement action requiring a different authorised supervisor, a provider reference, settlement evidence reference and refund-reconciliation reference.
- Settlement reuses the existing seller-liability ledger posting service inside the same database transaction. A failed ledger posting rolls back the payout status and evidence fields.
- Each review/settlement transition writes a payout event and Finance audit event. The external bank/mobile-money transfer is not initiated by ETG.
- Finance Operations workspace now renders review controls only for Finance Supervisors; viewers retain read-only queue access. Processing payouts show an evidence form. CSRF protection and server-side role checks remain enforced.
- UI explicitly warns that approval is not payment and settlement recording must follow provider confirmation. Payout destination details remain hidden.
- Added tests for role-gated UI controls; API tests cover viewer denial, supervisor approval, separation of duties, mandatory evidence and ledger rollback.
- New code is committed to `solid-invention`; automated CI is still running. Do not mark this workflow verified until the latest branch-head run passes.
- No new dependency, `requirements.txt` change, migration, production data change or deployment.


## ETG Cloud Media Storage foundation — 2026-12-26

- Added a configurable S3-compatible default media storage backend using django-storages.
- General media storage remains disabled by default; local FileSystemStorage remains the default until the owner provisions and tests a bucket.
- When explicitly enabled, configuration requires a bucket and region, rejects non-HTTPS custom endpoints, and requires credentials as a pair or a host workload role.
- Object ACLs remain disabled, signed media URLs expire after five minutes, and file overwrite is disabled.
- Static assets remain on the existing WhiteNoise storage backend. General media and private trade evidence use separate buckets/configuration.
- Added `django-storages[s3]` to `requirements.txt` and documented the new environment variables in `.env.example`.
- Added `docs/ETG_CLOUD_MEDIA_STORAGE.md` with bucket security, migration, rollback and activation safeguards.
- Repository audit found GitHub reports 232,388 KB repository size (about 227 MiB). Read-only inspection found duplicate media image blobs and an MP3 in tracked media; no files were deleted.
- No cloud bucket was provisioned, no credentials were added, no existing media was migrated, and no production setting was enabled.
- Fresh CI verification is required for the code changes. No database migration or production deployment was performed.


## ETG Storage Management Centre — first read-only release (2026-12-26)

- Added a bounded, database-backed inventory of configured Django FileField/ImageField references across installed apps.
- The inventory reports file-reference counts by app/model/field and measures sizes only for local filesystem objects; it never exposes stored filenames, paths, signed URLs or file contents.
- Local size measurement is capped at 5,000 file references per request. Missing local files are counted; a bounded sample is labelled as such.
- Remote object sizes are not fetched object-by-object. Provider-level capacity, cost and usage metrics remain explicitly unavailable until a provider metrics integration is configured.
- Added `/business-os/storage/`, gated by Infrastructure division Viewer+ access (or the existing superuser/global-admin access policy), plus a shortcut in Business OS for authorised staff.
- The first release is read-only: no upload, delete, migration, bucket provisioning, or storage-setting changes are exposed.
- Automated tests cover Infrastructure Viewer access, unscoped staff denial and customer denial. GitHub Actions completed successfully for commit `41e72cd`.
- No database migration, new dependency, production deployment, bucket activation or production file change.


## Advertising upload security — first validation layer (2026-12-26)

- Added content-based JPEG/PNG/WebP validation using Pillow; rejects empty, oversized, malformed, extension-mismatched and excessively large-dimension images.
- Added MP4/WebM container-signature checks and a 100 MB video limit; browser-provided MIME types and filenames are not treated as proof of content.
- Applied validators to advertiser-facing Django forms, advertising REST serializers and Django admin creative forms (banner images, video files, thumbnails and sponsorship logos).
- Added configurable Django request-body and in-memory upload thresholds so large multipart videos spool to temporary files rather than staying in memory.
- Added tests for valid images/videos, disguised invalid files, size limits, REST serializer validation and admin form validation.
- This is file-type/content validation, not malware scanning or full video decoding. Advertising uploads are not automatically quarantined or scanned yet. Reverse-proxy/platform request limits must also be configured consistently.
- No model schema changes or migrations; `requirements.txt` remains unchanged (Pillow was already installed).
- CI for these new changes is pending; no production deployment or storage activation.


## General media quarantine architecture — 2026-12-26

- Inspected the existing trade-evidence security pipeline: private quarantine writer, ClamAV INSTREAM scanner, database queue consumer, stale-scan recovery, SHA-256/size verification and append-only scan events.
- Confirmed this is a trade-evidence-specific workflow. It is not yet a general advertising or marketplace media scanner, and its storage/scanner feature switches remain disabled.
- Added `docs/ETG_GENERAL_MEDIA_QUARANTINE_DESIGN.md` to define a separate general-media quarantine domain while reusing only domain-neutral scanner/storage primitives where safe.
- The design prioritises advertising uploads, then catalog and profile media; it requires private quarantine, fail-closed scanning, checksum verification, separate moderation approval, controlled release, authorised retrieval and append-only audit.
- Defined implementation sequence and acceptance tests for infected files, scanner outages, checksum mismatch, stale/duplicate jobs, access control and safe release.
- No scanner feature switch, production service, bucket, credential, migration or deployment was changed.
- Advertising upload CI remains in progress as of this progress update; do not claim the full test suite passed until the latest branch-head workflow completes.


## General media quarantine — phase 1 data foundation (2026-12-26)

- Added GeneralMediaAsset and GeneralMediaScanEvent models in the existing integrations app, separate from trade-evidence records.
- Added migration integrations/migrations/0013_general_media_quarantine.py; it is committed but has not been run against any database.
- Asset records track media type, private quarantine object key, storage alias, SHA-256, content type, size, owner/creator, optional parent reference, scan status, moderation status and timestamps.
- New assets default to quarantined and pending. Model validation rejects malformed checksums, empty files, object keys outside the generated media-quarantine/ prefix, approval before a clean scan, and release without a clean scan timestamp, separate moderation approval and release timestamp.
- Added append-only scan event records with outcome, opaque scan reference, checksum, size and timestamps. Events cannot be updated or deleted through model methods.
- Added regression tests for safe defaults, private object-key validation, approval/release gates and append-only scan events.
- No upload path, storage adapter, scanner worker, release endpoint or UI has been connected yet. Existing advertising uploads remain on the earlier validation-only path; do not claim they are malware-scanned.
- The migration has not been applied locally or in production; no database, bucket, scanner service, secret, feature switch or deployment was changed.
- CI must verify the latest branch head before this phase is marked complete.


### General media quarantine — phase 2 scan-result service (2026-12-26)
- Added integrations/general_media_scanning.py, a transaction-protected internal service that accepts only trusted clean/infected/error outcomes for assets currently in scanning state.
- Validates scanner identity, opaque scan reference, SHA-256 and positive scanned byte count; compares scanned digest/size with the uploaded asset metadata.
- Any checksum or size mismatch is recorded as an error, never as clean. Duplicate/replayed results cannot overwrite a completed scan.
- Clean results leave moderation pending; this service cannot approve or release content.
- Added tests for matching clean scans, infected files, checksum/size mismatch, moderation remaining pending and duplicate-result rejection.
- No storage writer, worker, upload integration, public delivery, or production switch is enabled. CI for the current branch head remains pending.


### General media quarantine — phase 3 private storage adapter (2026-12-26)
- Added integrations/general_media_storage.py as a dedicated S3-compatible quarantine adapter, isolated from trade-evidence storage configuration.
- Fails closed unless general media storage is explicitly enabled and its bucket configuration is valid; verifies bucket reachability, four public-access-block settings, BucketOwnerEnforced ownership and encryption at rest before uploading.
- Streams bounded image/video uploads, computes SHA-256, detects content from signatures, and writes generated media-quarantine/ keys with application/octet-stream and attachment disposition. No public or signed URL is generated.
- Creates a queued/pending GeneralMediaAsset record only after object upload; attempts cleanup if the database record cannot be saved.
- Added tests for disabled default, verified private upload, failed verification and signature-based content detection. Latest CI is pending; no claim of test success yet.
- Not connected to advertising or marketplace upload forms/API/admin; no worker, moderation/release or public delivery path exists. General-media storage remains disabled by default; no bucket was provisioned or activated.


### General media quarantine — phase 4 ClamAV queue worker (2026-12-26)
- Added a dedicated management command `process_general_media_scans`; it reuses the existing ClamAV INSTREAM client but has its own queue, settings and private media storage. Trade-evidence records and settings remain separate.
- Added independent ETG_MEDIA_SCAN_* settings, disabled by default, including scanner host/port, timeout, maximum bytes, poll interval and maximum attempts.
- Worker requires explicit scan and storage enablement, a successful ClamAV health check and verified private bucket security controls before starting.
- Uses row locks to claim queued assets, streams private objects to ClamAV, checks object length and scanner SHA-256/size, closes streams and records clean/infected/error outcomes via the trusted result service.
- Scanner/storage failures fail closed as ERROR. Clean assets remain pending moderation. Stale scans are retried within the configured attempt limit; exhausted items become ERROR with an append-only event.
- Added tests for disabled startup, queue claiming, clean result moderation gate, scanner outage and stale retry exhaustion.
- The worker is code only: it has not been deployed or run. No scanner service, bucket, credentials or production feature switches have been configured. Latest branch-head CI is pending.


### General media quarantine — phase 5 moderation and release gate (2026-12-26)
- Added reviewer identity, review timestamp and moderation note to GeneralMediaAsset, plus append-only moderation audit events for approve/reject/release.
- Added internal moderation services requiring authenticated ETG staff. Approval requires CLEAN scan; rejection requires a reason; release requires completed clean scan and prior moderation approval.
- Rejected assets become terminal. Release only changes internal workflow state: it does not create public or signed URLs, expose download routes or publish objects.
- Added migration 0014 and tests for staff-only decisions, approval-before-scan denial, rejection reasons, release gates and immutable audit events.
- No staff API/UI, authorised retrieval endpoint or advertising linkage is implemented yet. Keep media delivery disconnected until those controls are completed. CI for the newest commits is pending.


### General media moderation centre — staff screen and API (2026-12-26)
- Added a staff-only Business OS moderation screen at `/business-os/media-moderation/`, linked from Business OS.
- Screen supports status filtering, approve/reject/release actions, review notes and moderation audit history. It shows bounded safe metadata only; private object keys, storage paths, filenames, URLs, previews and customer contact details are not rendered.
- Added staff queue API at `/api/admin/general-media/` with validated status filters and a hard maximum of 100 records.
- Added staff action API at `/api/admin/general-media/<id>/action/` for approve, reject and release. Both APIs return minimised fields and enforce staff access; the action API uses normal Django CSRF protection.
- Added view and API tests for staff/customer separation, clean-scan approval, release gating, rejection audit, bounded limits and private-key non-disclosure.
- The moderation screen/API do not create download links or public media delivery. General media remains disconnected from advertising and marketplace publication.
- Verification status: Django system/migration checks passed on the moderation foundation; the earlier test run failed because new test users lacked unique email addresses. Distinct test emails were added. A fresh CI run for that correction is in progress; UI/API changes were committed after that run started and require their own current-head CI verification.


### General media retrieval — authenticated owner/staff stream (2026-12-26)
- Added a fail-closed retrieval service. It permits only RELEASED assets with approved moderation, completed scan/review timestamps and the expected private S3 quarantine backend/prefix.
- Access is restricted to the asset owner or ETG staff. It re-verifies private bucket controls, checks object length and stored SHA-256 metadata before opening the object stream, and never creates a signed/public URL.
- Added append-only GeneralMediaAccessEvent records. Retrieval streams as a generic attachment with private/no-store caching, nosniff, no-referrer and sandbox response headers.
- Added route `/integrations/media/<id>/retrieve/`. It does not make content public and does not yet support public advertising/marketplace embedding or HTTP range playback.
- Added tests for owner access, other-customer denial, unreleased denial, checksum mismatch, append-only audit and safe streaming headers.
- The new access-event migration is `0015_general_media_access_audit`. Current-head CI must pass before this phase is marked verified. No storage bucket or feature switch has been enabled.


### General media → advertising association foundation (2026-12-26)
- Added optional protected one-to-one GeneralMediaAsset relations to Banner, VideoAd video, VideoAd thumbnail and Sponsorship logo.
- Existing legacy image/video fields and existing records are preserved. No historical files were copied, deleted, reclassified or treated as scanned.
- Database PROTECT prevents deletion of linked assets; one-to-one constraints prevent attaching the same asset to multiple records in the same slot.
- Advertiser REST serializers expose the association fields as read-only. Advertisers cannot supply arbitrary quarantine asset IDs.
- Added migration `advertising.0004_general_media_asset_links`, depending on `integrations.0015_general_media_access_audit`.
- Added regression tests for legacy creative compatibility, protected deletion, unique links and serializer restrictions.
- Fixed the moderation centre's missing Django messages display so staff see release-gate and validation feedback after a POST/redirect.
- This is schema groundwork only. Uploads are not yet routed into quarantine, links are not yet automatically assigned, public delivery is not enabled, and no existing adverts were migrated. Keep storage/scanning feature switches disabled until provider infrastructure is configured and separately approved.
- CI on the newest branch head must pass before this work is considered verified.


### Trusted advertising media attachment service (2026-12-26)
- Added `advertising/general_media.py` as an internal transaction-protected service for Banner image, VideoAd video, VideoAd thumbnail and Sponsorship logo.
- Fixed slot allow-list prevents arbitrary model/field selection.
- Verifies authenticated actor, creative owner, asset owner, exact asset category, image/video content type, private quarantine backend/key prefix and allowed scan state.
- Staff can assist an advertiser but cannot attach a different user's media.
- Banner/video assets can only be attached while campaign is draft/rejected and creative inactive; sponsorship logo can only be attached while sponsorship is inactive.
- Blocks reassigning assets already associated with another parent and blocks replacing an existing creative slot outside a dedicated replacement workflow.
- Asset association and parent metadata are committed atomically. No scan approval, release, publication or public delivery is performed by this service.
- Added tests for authorisation, ownership, type/category, infected assets, campaign state, active creatives, parent reassignment and replacement protection.
- This is not yet connected to advertiser-facing uploads/API/admin. The latest CI must pass before verification.


### Owner-scoped advertising media attachment API (2026-12-26)
- Added authenticated `attach-media` API actions for banners, video ads and sponsorships.
- The API scopes creative records to the logged-in owner and delegates all asset/type/status checks to the trusted attachment service.
- Video ad endpoint allows only `video_file` or `thumbnail`; banner and sponsor-logo slots are fixed.
- Responses expose safe asset status only, never storage keys or URLs. Attached assets remain private and cannot be displayed from this action.
- Added API tests for successful attachment, cross-owner denial, safe response and banner/video/thumbnail/logo associations.
- This endpoint links existing quarantined asset IDs only. It does not accept file uploads or change scanning/moderation/release/publication state.
- Latest-head CI verification is pending.


### Advertising uploads routed to private quarantine (2026-12-26)
- Added authenticated multipart `upload-media` API actions for banner, video-ad and sponsorship media.
- Video upload action supports only `video_file` and `thumbnail`; image/banner and sponsor-logo slots are fixed by their endpoints.
- Requires both general-media storage and scan feature switches. Disabled switches return HTTP 503 without accepting the file.
- Uses the existing bounded streaming/private storage adapter: signature-derived MIME type, SHA-256, byte limits, generated private keys and bucket security verification.
- Uploaded asset is owned by the authenticated advertiser and linked through the trusted attachment service. No advertiser-provided asset ID is trusted by the upload endpoint.
- API returns HTTP 202 with safe queue/moderation states and no storage URL/key/filename. Media remains private until scan, moderation and publication checks pass.
- Added tests for disabled feature switches and successful mocked upload-to-quarantine/attachment.
- Storage and scanning remain disabled by default; no production bucket, scanner, worker or hosting configuration was changed.


### Advertising publication safety gate for quarantined media (2026-12-26)
- This temporary gate was superseded by the controlled public delivery stage below. Campaign activation now requires complete RELEASED + APPROVED evidence for linked media; active sponsorship listings can include linked media because their logo URL is routed through the public delivery gate.
- Legacy-only adverts retain their current activation and listing behaviour.


### Controlled public advertising-media delivery (2026-12-26)
- Added a dedicated public delivery service using a fixed creative and media-slot allow-list. Public URLs identify Banner, VideoAd or Sponsorship records; arbitrary media asset IDs are never accepted.
- Banner/video access requires the creative and campaign to be active, the campaign to be within its date window, and a paid invoice with verified timestamp. Sponsorship logo access requires active status and its date window.
- Every request rechecks RELEASED + APPROVED state, scanner name/reference, scan timestamp, moderator identity/review timestamp, release timestamp, exact media type, allowed MIME, private backend and quarantine key prefix.
- Private bucket security is reverified. S3 object size, SHA-256 and signature-derived content-type metadata must match the database; ETag is mandatory and passed through IfMatch. Any provider error or mismatch returns a generic 404.
- Added anonymous public streaming route /advertising/media/<creative_type>/<creative_id>/<slot>/ with inline disposition, nosniff, sandbox CSP, no-referrer and no-store caching. No signed or public bucket URL is produced. Controlled video delivery supports single HTTP byte ranges; application-level 206/416 response tests are now included.
- Added append-only GeneralMediaPublicAccessEvent records for anonymous deliveries and migration integrations.0016_general_media_public_access_audit.
- Advertising serializers substitute the controlled route for linked Banner image, VideoAd file/thumbnail and Sponsorship logo values, preserving legacy FileField input handling and legacy output for records without quarantine links.
- Activation now requires every linked Banner/VideoAd asset to be fully scanned, approved and released; active sponsorship listings now include linked logos whose delivery remains gated per request.
- Tests cover successful anonymous stream/audit, unreleased denial, missing ETag, checksum mismatch, paused campaign, wrong slot and unknown creative.
- Code is committed to solid-invention; full CI is pending. Feature switches remain disabled and no production storage, scanner, worker, migration or deployment was activated.

### Advertising video byte-range delivery (2026-12-26)
- Added bounded single-range support for controlled advertising video streams: closed, open-ended and suffix byte ranges.
- S3 reads use the verified object's ETag with an explicit Range request; the application streams the returned body and responds with HTTP 206, Content-Range and the selected Content-Length.
- Range requests are accepted only for the video_file slot. Multiple ranges, malformed ranges, unsatisfiable ranges and image ranges fail closed.
- Added parser tests for supported and rejected range forms.
- Added view-level regression tests for HTTP 206 Content-Range/Content-Length and stream cleanup, plus HTTP 416 Content-Range and security headers. CI for the new tests is pending.
- This is an initial playback foundation, not a full browser/device playback certification; real object-store integration and playback testing remain follow-up work.
- No storage/scanning switches, production resources, migrations or deployments were activated.

### Advertising media access audit centre (2026-12-26)
- Added staff-only page at /business-os/advertising/media-audit/ and a Business OS shortcut.
- Shows total and filtered public delivery counts plus the latest 100 events, with bounded creative-type and slot filters.
- Displays delivery timestamp, creative type/ID, slot, asset ID and scan/moderation state only.
- Does not display customer identities, IP addresses, user agents, private object keys, checksums, file contents or URLs.
- Access requires authenticated staff; customers and anonymous users are redirected/denied by the staff gate.
- Added tests for staff access, customer/anonymous denial, filters and metadata minimisation.
- Audit is read-only; no exports, deletions, retention changes or operational controls are exposed.



### Media operations health summary (2026-12-26)
- Extended the staff-only general media moderation centre with aggregate counts for total assets, queued scans, active scans, scan errors, malware detections, clean assets awaiting moderation, released assets and successful public advertising deliveries in the previous 24 hours.
- Added explicit configuration-switch indicators for private media storage and malware scanning. The labels clarify that enabled switches are not proof of bucket reachability, security posture, scanner availability or worker health.
- The dashboard does not run external provider probes on page load, expose bucket names/regions/endpoints/credentials, enumerate private objects, or record failed public delivery attempts. Delivery metric counts successful delivery audit events only.
- Added regression assertions for aggregate metrics, safe configuration messaging and private-location non-disclosure.
- CI for the current feature set must pass on the latest branch head before treating it as verified. No feature switches were enabled and no production infrastructure, migration or deployment was changed.


### ETG Infrastructure Operations Centre (2026-12-26)
- Added a read-only staff workspace at /business-os/infrastructure/ for authenticated staff with Infrastructure Viewer access.
- Executes a minimal SELECT 1 against the configured application database and reports only Connected/Unavailable/Check failed; database hostnames, credentials, connection strings and raw provider errors are never exposed.
- Shows the configured database engine category, private-media storage switch, malware-scanning switch and Django DEBUG state.
- Explicitly distinguishes a configuration switch from verified provider/worker health. No external storage/scanner probes, restarts, configuration writes, alert delivery or destructive actions are performed.
- Added a Business OS shortcut visible in the existing Infrastructure access section and regression tests for viewer access, unscoped staff denial and customer redirection.
- Provider-level health, worker heartbeats, alert delivery and uptime history remain future work. No production deployment, migration or infrastructure activation was performed.


### ETG background-worker heartbeat monitoring (2026-12-26)
- Added the ETGWorkerHeartbeat registry and migration 0017. Each process instance is identified by a random opaque ID; the dashboard never displays that ID, hostnames, process arguments or secrets.
- Added a reusable heartbeat service with constrained statuses and unique worker-instance identity.
- The general-media scan worker now reports running heartbeats while polling and a stopped heartbeat during graceful shutdown.
- Infrastructure Operations Centre displays the latest heartbeat per worker and marks a running instance Stale after the configured freshness window (default 180 seconds). No heartbeat is shown as Not reporting, not as Stopped.
- Added service and dashboard tests for heartbeat upsert, invalid status, private instance-ID redaction and stale detection.
- Heartbeats are operational evidence only; they do not prove successful job processing. Other workers are not monitored until they integrate the heartbeat service. Abrupt process death appears as stale after the freshness window.
- Migration 0016 must be applied through the normal reviewed deployment process. No production migration or worker activation was performed.


### Trade-evidence worker heartbeat integration (2026-12-26)
- Integrated the existing private trade-evidence ClamAV queue consumer with the same ETG worker heartbeat registry.
- The trade-evidence scanner reports running activity while polling/processing and stopped on graceful shutdown. The worker retains its existing fail-closed storage verification, queue recovery and scan-result checks.
- The heartbeat registry is shared by general-media and trade-evidence scanning workers. This reports process activity only; it does not expose scan payloads, private object keys or provider credentials.
- Abrupt process termination is detected as stale after the configured freshness window. A worker heartbeat is not a job-success metric.
- No worker process was started, no scan feature switches were enabled, and no production migration was applied.


### Worker failure reporting and operational alerts (2026-12-26)
- Both the general-media scanner and trade-evidence scanner now record an explicit ERROR heartbeat when an unexpected exception escapes their worker loop, then re-raise the exception so the process still fails visibly to its supervisor.
- Graceful shutdown continues to record STOPPED; normal polling/processing refreshes RUNNING. Abrupt termination remains detectable as a stale RUNNING heartbeat.
- Infrastructure Operations Centre now derives a small operational alert list from latest worker heartbeats with ERROR or stale status. The view does not infer alerts from missing worker records or claim that unmonitored services are healthy.
- Added a staff-scope test verifying error alerts are visible without exposing worker instance identifiers.
- These alerts are derived from current heartbeat records, not a durable incident register; there is no acknowledgement/resolution history or external notification delivery yet.
- CI is required to validate the latest worker-loop changes. No worker process was started, no scanner/storage switches were enabled, and no production migration was applied.


### ETG operational incident register — first implementation (2026-12-26)
- Added ETGOperationalIncident current-state records and append-only ETGOperationalIncidentEvent audit history.
- Added migration integrations.0018_etg_operational_incidents after worker-heartbeat migration 0017.
- Added controlled lifecycle services: create, acknowledge, assign, resolve and reopen. Infrastructure staff can record and acknowledge incidents; Infrastructure supervisors can assign, resolve and reopen. Assignees must themselves have Infrastructure staff access.
- Resolution and reopening require an explanatory note. State changes are atomic and row-locked; event records cannot be edited or deleted through model methods.
- Added the Infrastructure-scoped Operational Incident Centre at /integrations/business-os/operational-incidents/ (route name integrations:operational_incident_center) and a Business OS shortcut. It displays the latest 100 incidents and their audit events.
- This is a manual register: worker alerts are not automatically converted to incidents; no external notifications, SLA timers, escalation policy or incident metrics are connected yet.
- Migration and automated tests must pass before this milestone is marked verified. No production migration was applied.

- The incident centre now includes supervisor-only assignment to an active Infrastructure staff member; invalid or missing assignee IDs are handled without exposing an application error.

- Added incident queue filters for status and severity, plus unfiltered open/acknowledged/resolved counts. The list remains capped at the latest 100 matching incidents; filters do not change role permissions.
- Added automated coverage for status/severity filtering and queue counts. CI verification for the latest branch head remains pending.

### Incident notification integration (2026-12-26)
- Reused the existing notifications app and `create_notification` service; no second notification subsystem or email provider was introduced.
- New incidents notify active Infrastructure supervisors, Infrastructure owners and the ETG admin group. Assignment notifies the assignee. Acknowledgement and resolution notify the incident creator and assignee. Reopening notifies those owners and Infrastructure supervisors.
- Notifications are in-app system notifications linked to the incident ID/type. They contain only the incident title/severity and action summary, not private object keys, credentials, customer records or scanner payloads.
- Notification delivery is scheduled after the incident transaction commits. Delivery failures are logged and do not undo the incident lifecycle change.
- Automated tests cover supervisor-only creation notification and assignee notification. No email/SMS/push delivery or external alert channel is configured.

### Worker alert → incident automation foundation (2026-12-26)
- Added a nullable unique source_key to operational incidents and migration integrations.0019_incident_source_key.
- Added management command `python manage.py sync_worker_alert_incidents`. It converts ERROR worker heartbeats and RUNNING heartbeats older than the configured freshness window into incidents.
- Each worker process instance receives a deterministic SHA-256 fingerprint as its source key. The database unique constraint and atomic incident creation prevent repeat runs or concurrent command runners from creating duplicate incidents for the same process instance.
- ERROR incidents are High severity; stale heartbeat incidents are Medium severity. The command requires an active Infrastructure supervisor/owner or ETG administrator to act as the accountable creator. If none exists, it safely skips creation.
- Repeated syncs do not create duplicate incidents or repeat notifications. Recovery does not automatically resolve an incident; a supervisor must verify the worker and resolve it through the audited lifecycle.
- This is a command foundation only. It is not scheduled, no worker process was started, no production migration was applied and no external notification channel was enabled. Scheduling, recovery monitoring and alert escalation remain follow-up work.

### Render cron readiness for worker alert sync (2026-12-26)
- The worker-alert command now supports a non-mutating `--dry-run` mode. It reports eligible candidates without creating incidents.
- If no active Infrastructure supervisor/owner or ETG administrator can be found, the command exits non-zero with a safe error. This lets a scheduled service report the run as failed rather than silently succeeding.
- Added a fully commented optional Cron service example to `render.yaml`: `etg-worker-alert-sync`, every five minutes in UTC, sharing the existing PostgreSQL database. It remains commented out and cannot create a Render service during Blueprint sync.
- Suggested initial operating procedure: run `python manage.py sync_worker_alert_incidents --dry-run` manually, inspect output, then enable a separately approved Cron service only after confirming current Render pricing, environment variables, and failure notifications.
- Render Cron uses UTC; Kampala local time is UTC+3. The five-minute schedule is an initial conservative polling interval, not an active schedule.
- Render Cron does not automatically retry failed invocations. Configure failure notifications in the Render Dashboard. No service was created, no schedule activated, no production migration applied, and no deployment performed.

### ETG operational incident reporting dashboard (2026-12-26)
- Expanded the Infrastructure-scoped Operational Incident Centre with a reporting snapshot: open/acknowledged/resolved totals, incidents created in the last 24 hours and 30 days, open incidents older than 24 hours, and unresolved high/critical incidents.
- Added average acknowledgement and resolution durations from timestamped incidents created in the last 30 days. Each calculation is bounded to the latest 5,000 timestamp samples; empty samples display as unavailable rather than zero.
- Added a worker heartbeat snapshot using only the latest heartbeat per worker name: running, stale, error, stopped and other/stopping states. Instance IDs and host/process details are not rendered.
- The 24-hour age threshold and 30-day reporting window are operational indicators, not contractual SLAs. Heartbeats indicate process activity only and do not prove successful job processing.
- Existing Infrastructure Viewer access remains required; the report introduces no new permissions, write actions, migrations, external probes or background jobs.
- Added regression coverage for incident age, severity, acknowledgement/resolution duration, worker status and instance-ID privacy. CI must pass on the latest branch head before this milestone is considered verified.

- Follow-up efficiency hardening: latest-worker status aggregation now uses correlated database subqueries rather than one query per worker; acknowledgement/resolution averages ignore invalid negative-duration records and remain bounded to 5,000 samples.

### Protected operational incident CSV export (2026-12-26)
- Added an Infrastructure Viewer-protected CSV export from the Operational Incident Centre, preserving the current status/severity filters.
- Export includes only incident title, source, severity, status and lifecycle timestamps. It deliberately excludes incident summaries, user identities, worker instance IDs and audit-event notes.
- Export is bounded to the latest 5,000 matching incidents, marked private/no-store, and applies spreadsheet-formula neutralisation to untrusted text cells.
- Added regression coverage for role denial, formula injection handling, filter selection, row cap metadata and omission of internal summary details.
- No new dependency, migration, external service, or production change.

### ETG integration and application quality direction (2026-12-26)
- Confirmed the intended architecture: Enock Shopping Center is ETG's first commerce product and an integrated division, not a disconnected standalone system. ETG supplies shared identity/access, navigation, audit, finance/commissions, notifications, media safety, monitoring, support, analytics and administration capabilities.
- Updated the master architecture and repository README to make the product/group relationship explicit.
- Defined the application quality workflow: detect via GitHub Actions and safe runtime checks; explain and prioritise issues; propose minimal fixes with regression tests; verify on the exact commit; release only through authorised review and controlled deployment.
- Safety boundary: the running website must not execute arbitrary shell commands, modify source or production data, expose secrets, or deploy automatic fixes. Code repairs remain reviewable Git changes verified by CI.
- Next implementation milestone: central ETG Application Health and Quality Centre, aggregating CI outcomes and safe runtime diagnostics. This is not yet implemented by the documentation change.


## ETG dashboard image implementation — 2026-12-26

- Resumed the visual-interface work from the master reference image rather than starting the Application Health & Quality Centre.
- Updated the existing ETG dashboard template with the six pictured Quick Actions: Create Store, Post Content, Start Live, Join Meeting, Check Orders and View Reports.
- Existing actions link to their current workspace destinations. Creator publishing, live streaming and meeting actions are visibly marked as unavailable until their services are built/connected; no fake active controls were added.
- Fixed malformed escaped-newline markup and a duplicate logistics anchor ID.
- Added dashboard regression assertions and updated the image-parity checklist.
- Changes are on `solid-invention`; wait for CI before calling them verified. The ETG dashboard remains the group home, and Enock Shopping Center remains its Marketplace division.
- No merge to `main`, production migration or deployment was performed.


## Separate group and marketplace account profiles — 2026-12-26

- Added `users.ETGAccountProfile` and migration `0005_etg_account_profile` for group-level display identity, job title, division, bio, language and time-zone preferences.
- Added a sign-in-protected ETG profile page at `/etg/account/`.
- Updated ETG dashboard profile navigation to use the new ETG page; the existing `/account/` marketplace profile route remains separate.
- Added regression tests confirming login protection and that editing ETG profile fields does not alter the marketplace user's role or email.
- ETG profile editing does not grant group staff or administrator permissions. Those remain governed by ETG access control.
- CI verification is pending. No production migration or deployment was run.


### Corporate brand standardisation (2026-12-26)
- Approved corporate name: ELEVATE TECHNOLOGIES GROUP (ETG).
- Founder identity: Enock; founder attribution is retained without using the founder's name as the corporate brand.
- Brand promise: “Elevating the World Through Technology.”
- Enock Shopping remains the separate marketplace product/division with its own customer-facing identity and account profile.
- The ETG global dashboard and project documentation are being aligned to the approved brand. Legacy Django app names, database identifiers, migration history, marketplace URLs and repository slug are preserved for compatibility until a separately reviewed migration plan exists.


## Enock Shopping brand integration — 2026-12-26
- Kept Enock Shopping as the customer-facing marketplace product.
- Updated the shared marketplace shell to identify Enock Shopping as part of
  Elevate Technologies Group (ETG), without replacing its marketplace logo/name.
- Updated announcement and footer affiliation text and publisher metadata.
- Added a regression test for the product-to-parent-company relationship.
- Customer/seller accounts, ETG group profile, routes and data domains remain
  distinct. This update is a presentation/brand integration, not an account merge.


## Follow-up — 2026-12-26 — ETG brand consistency

- Confirmed the latest `solid-invention` branch tip is
  `6ad1d0ba81656790207146f4cf003a19f394b2ab`.
- Verified GitHub Actions Django CI for that exact commit completed
  successfully (push run `51959724907` and pull-request run
  `51959739881`).
- Updated the ETG dashboard page title metadata, sidebar identity statement,
  hero copy and footer to use the approved group slogan:
  “Elevating the World Through Technology.” The dashboard feature layout and
  Enock Shopping marketplace identity are unchanged.
- Updated the dashboard image-parity checklist to use the same official
  slogan. This is a presentation/brand consistency change only; it does not
  change account roles, marketplace permissions, payment flows or production
  data.
- CI for this follow-up change must complete before it is marked verified.


## Official ETG logo rollout (2026-12-27)

- Approved corporate name: **ELEVATE TECHNOLOGIES GROUP (ETG)**.
- Official slogan: **“Building Technology. Connecting Africa. Empowering the World.”**
- Added the scalable corporate logo asset at `storefront/static/storefront/pwa/etg-logo.svg` with the corrected company name, globe/orbit/ETG mark and slogan.
- Applied the logo to the ETG group dashboard header and dedicated ETG staff sign-in page.
- Updated the ETG PWA install icon and manifest description to match the corporate mark and slogan.
- Updated the dashboard footer slogan and dashboard image-parity checklist.
- Enock Shopping remains a distinct marketplace product with its own product branding.
- Latest logo-rollout CI run for the then-current commit passed Django system check and migration consistency check; automated tests were still running at the time of this note. Final CI and responsive browser verification remain pending.
- No production deployment, production migration or live service activation was performed.

## Gate 0 database safety — current blocker review (2026-12-27)

- Re-read `docs/ETG_MIGRATION_RECOVERY_REPORT.md` and `docs/ETG_IMPLEMENTATION_ROADMAP.md` before continuing the full-system completion work.
- The local legacy `shop_*` database is not compatible with an in-place migration to the current `users.User` auth model: the restored-copy rehearsal previously failed with `InconsistentMigrationHistory` because `admin.0001_initial` is recorded before its dependency `users.0001_initial`.
- The safe path remains a separately provisioned target database, a checksummed and restorable source backup, explicit identity conflict resolution, and a dry-run/idempotent data-transfer rehearsal.
- Production PostgreSQL state and backup ownership remain unverified. No production database credentials or connection were available in this read-only repository review.
- Do not run production migrations, transfer legacy records, change Render migration settings, or perform cutover without separate explicit approval.


## Application Health & Quality Centre — initial slice

Implemented a staff-only read-only overview at `/business-os/health/`. It checks database connectivity with a read-only query, inspects unapplied migration state without running migrations, and reports email, media-storage and cache configuration without exposing secrets. Worker and external-provider health remain explicitly unverified until heartbeat/probe mechanisms exist. The public `/health/` route remains a minimal liveness endpoint. Access, cache-control and disclosure boundaries are covered in `config/test_health.py`; scope and remaining work are documented in `docs/ETG_HEALTH_QUALITY_CENTRE.md`. This is an initial operational visibility slice, not a complete monitoring platform.


## Health Centre access hardening and ETG naming correction

Restricted `/business-os/health/` to ETG superusers, infrastructure supervisors/owners, and Business OS owners using the central division access policy. Ordinary staff and customers are denied; the dashboard link is hidden unless the signed-in account has the same scope. Added regression coverage for ordinary staff denial and superuser access. Also corrected the ETG dashboard's server-provided site name to `ELEVATE TECHNOLOGIES GROUP` and extended the dashboard branding regression test. CI verification for these latest commits is pending.


## ETG staff operations — directory foundation

Added a read-only ETG staff directory to the owner-only Division Access Control Centre. It lists active staff accounts, optional ETG profile position/division, assigned ETG division groups, account creation date and last sign-in. Account suspension, employment-status changes, profile editing and offboarding remain separate audited workflows. Added a rendering regression assertion and documented the directory data boundary. CI validation is pending.

## CI repair and ETG staff directory verification — 2026-12-27

- Latest CI run on `03bf2dba` completed with 756 of 757 tests passing. The sole failure showed that a signed-in staff user without Health Centre scope was redirected to the ETG login route (302) instead of receiving the expected forbidden response (403).
- Updated `config/health.py` to keep unauthenticated users redirected to `/etg/login/`, while explicitly raising `PermissionDenied` for authenticated users without the required infrastructure-supervisor, Business OS owner, or superuser access. Health checks remain read-only.
- Added a regression test for the ETG staff directory: only active staff accounts are listed, and safe ETG job-title/division fields render; inactive staff and ordinary marketplace customers are excluded.
- These changes are committed on `solid-invention`. CI must complete successfully on the new branch HEAD before this repair is considered verified. No production database, migration, deployment, or payment setting was changed.



## ETG staff profile management — first implementation (2026-12-27)

- Added an owner-only staff profile update endpoint at `/business-os/staff/<user_id>/profile/`, linked from the Division Access Control Centre.
- The editor changes only ETG profile display name, job title, division (validated against the central ETG division registry), and short biography.
- Updates are POST-only, CSRF-protected by Django middleware, restricted to the Django superuser/group owner, performed atomically, and recorded in Django's administrative LogEntry audit history when values change.
- The workflow does not edit username, email, password, marketplace role, `is_staff`, `is_active`, `is_superuser`, or ETG access groups. It does not delete or suspend accounts or modify marketplace records.
- Added regression tests for successful audited updates, non-owner denial, and invalid division rejection. CI must pass on the latest commit before this milestone is considered verified.
- No model or migration changes, production database changes, deployment, or payment activation.

### Follow-up boundary

Staff suspension/offboarding remains a separate workflow. It must preserve the shared marketplace account and related records, revoke ETG group access with an audit event, prevent self-lockout and last-superuser removal, and require explicit owner confirmation. Do not implement account deletion as offboarding.

## Codespaces local auto-start and browser access — 2026-12-27

- Updated `.devcontainer/devcontainer.json` to automatically open forwarded private port 8000 in the browser and run a startup script after the Codespace starts.
- Added `.devcontainer/start-dev-server.sh`: runs Django checks, migrates only an isolated local `.local-dev.sqlite3`, and starts `runserver 0.0.0.0:8000` in the background. Logs: `/tmp/etg-django.log`.
- Added `.local-dev.sqlite3` to `.gitignore`; it is not a production database and is not committed.
- Updated README Codespaces instructions. Browser users must open the forwarded port URL; `0.0.0.0:8000` is only the server bind address.
- Codespaces must pull the branch and rebuild the devcontainer once to apply configuration changes.
- CI for the new Codespaces commits is running; do not claim it passed until the workflow for the latest branch SHA completes.
- No Render settings, production database, production migrations, payments or deployment were changed.

## Reversible ETG staff offboarding — 2026-12-27

- Added an owner-only, POST/CSRF-protected offboarding endpoint and an explicit typed confirmation phrase (`OFFBOARD`) in the staff directory.
- Offboarding sets only `User.is_staff=False` and removes groups whose names begin `ETG:`. It preserves `is_active`, marketplace role, password, user identity, unrelated Django groups and all marketplace records.
- Self-offboarding and all superuser targets are blocked. Non-owners cannot invoke the endpoint. Each successful action records a Django admin audit entry identifying the target and the ETG groups removed.
- Added regression tests for customer-role preservation, unrelated group retention, audit logging, non-owner denial, self/superuser protection and required confirmation.
- Verification is pending on GitHub Actions for the latest commit. No production database, migrations, payment activation or deployment was performed.

## Codespaces marketplace missing-table repair — 2026-12-27

- Investigated user screenshot: `OperationalError: no such table: catalog_category` on the marketplace.
- Catalog schema migrations exist (`catalog.0001_initial`, `0002_initial`, `0003_productimage`). The likely cause is a stale Django server process started before the Codespaces `DATABASE_URL` override: the startup script could migrate `.local-dev.sqlite3` and then leave that older process serving requests against the default `db.sqlite3`.
- Updated `.devcontainer/start-dev-server.sh` to report the selected local database, display the migration plan, apply migrations to the isolated local SQLite DB, stop the stale Codespaces Django server on port 8000, and restart it with the same environment.
- The script does not target Render/PostgreSQL or run production migrations. It only uses `.local-dev.sqlite3`.
- Await GitHub Actions verification for the latest commit. User must pull the change and run the startup script or rebuild Codespace to apply it.

## ETG staff task management — first implementation slice (2026-12-27)

- Added `ETGStaffTask` and `ETGStaffTaskEvent` models with division, assignment, priority, optional due date, status, timestamps and append-only event history.
- Added migration `users.0008_etg_staff_tasks`; it creates only ETG task tables and does not modify marketplace order, seller or customer tables.
- Added `/business-os/tasks/`: group owner can create and assign tasks; selected assignees must be active ETG staff with staff-level access to the chosen division. Staff can view only tasks assigned to themselves and update only their own task status with an optional progress note.
- Task status changes are transactionally locked and recorded as append-only events. Marketplace order records and customer/seller accounts are outside this workflow.
- Added responsive mobile-first task centre UI and links from desktop/mobile ETG dashboard navigation.
- Registered ETG tasks in Django admin and made task-event records read-only there; the application-level event model also blocks edits and deletion.
- Added tests for valid assignment, division-scope enforcement, assignee-only status updates and append-only task events.
- CI, migration consistency and browser verification are pending for the latest branch commit. No production migration, deployment, payment activation or external integration was performed.

## ETG staff attendance and leave — first implementation slice (2026-12-27)

- Added `ETGStaffAttendance` with one record per staff member per local work date, check-in and check-out timestamps, and a uniqueness constraint.
- Added `ETGStaffLeaveRequest` with date validation, reason, pending/approved/rejected/withdrawn states and reviewer details.
- Added append-only `ETGStaffLeaveEvent` history for submissions, withdrawals and owner decisions.
- Added `/business-os/people/` self-service centre. Active ETG staff can check in/out and submit or withdraw pending leave requests. Only the group superuser can view all staff records and approve/decline leave.
- Added overlap checks for pending/approved leave and maximum 90-day request duration. Attendance is staff-entered and does not collect GPS or background device activity.
- Added migration `users.0009_etg_staff_attendance_leave`, responsive interface, dashboard navigation and read-only Django admin views.
- Added tests for duplicate daily attendance, check-out, leave submission/approval, access control, date/overlap validation and append-only events.
- CI and migration checks are pending for the latest commit. No production migrations, deployment, or payment activation were performed.
- Hardened attendance check-out when no check-in exists, serialized concurrent leave submissions per staff account, and restricted Django admin attendance/leave records to read-only access. Added tests for staff privacy boundaries, owner visibility and the missing check-in edge case.

## ETG staff performance and division reporting — first implementation slice (2026-12-27)

- Added owner-only report endpoint `/business-os/performance/` and responsive management report UI.
- Added date filtering for a maximum 366-day period with safe fallback for malformed or reversed date ranges.
- Reports active ETG staff, assigned tasks created in period, tasks completed in period, attendance records, current pending leave requests, and division-level staff/task/open-work counts.
- Staff-level metrics are factual operational counts, not opaque employee scores. Reports explicitly warn against treating them as automatic ratings or employment decisions.
- Staff identity/profile details are limited to the group superuser; non-owner staff receive 403.
- Added dashboard navigation visible only to the superuser and tests for aggregation, owner-only access and invalid date handling.
- CI verification for the latest commits is pending. No production migration, deployment, payroll integration or employment decision automation was enabled.


## Strategic objectives and project governance — 2026-12-27

- Added the ETG Strategic Objectives register at `/business-os/objectives/`.
- Group owner can create division objectives and assign them only to active staff who already hold staff-level access in that division.
- Assigned staff can view and update only their own objectives; group owner can review the full register.
- Progress is constrained to 0–100 by application validation and a database check constraint.
- Only the group owner can formally mark an objective 100% complete; staff can report active or at-risk progress.
- Objective creation and progress changes produce append-only event records.
- Objective ownership and division membership are separate from ETG profile text and marketplace roles.
- Added focused regression tests for assignment scope, progress updates, event immutability, owner-only completion, cross-staff isolation and customer denial.
- New migration: `users.0010_etg_strategic_objectives`. It must be applied only to the isolated Codespaces development database after reviewing the migration graph; do not run production migrations.
- Status: implementation committed; exact-HEAD CI verification pending. Do not call this module production-ready until the full workflow passes on the latest commit.



## Customer self-service account recovery — 2026-12-27

- Connected the sign-in page's Forgot password link directly to the password reset form.
- Added the complete Django password recovery sequence: request, neutral confirmation, token confirmation, password update and completion.
- Added dedicated responsive templates and branded reset email subject/body.
- Uses Django's one-time, expiring password reset token mechanism and configured password validators.
- Unknown email addresses receive the same confirmation response as known addresses to reduce account enumeration.
- Added regression tests for sign-in link, email delivery, unknown email privacy, token-based password change and invalid token handling.
- Local DEBUG email backend is console output; production uses SMTP. Production recovery email is not operational until valid SMTP host, port, sender, credentials and TLS settings are configured in the hosting environment and tested.
- No public route grants ETG staff or administrator privileges.
- Status: code committed; exact latest-commit CI verification pending.



## Delegated HR recruitment authority — 2026-12-27

- Added the explicit Django group `ETG:GROUP:HR` for delegated HR administrators.
- Active staff members in that group can issue and revoke time-limited, single-use ETG staff invitations.
- The Group Owner retains all invitation authority and remains the only role able to grant/revoke division access through the Access Control Centre.
- HR access is restricted to invitation management; it does not grant division permissions, global administrator status, or superuser privileges.
- Invitation records retain the issuing actor and append-only invitation event history.
- Added tests for delegated HR issue/revoke, ordinary staff denial, inactive HR denial and retained owner authority.
- To appoint an HR administrator, the Group Owner must explicitly add the staff account to `ETG:GROUP:HR` using a controlled admin action. No public registration path can add this group.
- Status: committed; latest-commit CI verification pending.




## HR governance follow-up — 2026-12-27

- Added a Group Owner-only HR administrator appointment panel to the ETG
  Access Control Centre. The Group Owner can appoint or remove an existing
  active, non-superuser ETG staff member; ordinary users and HR administrators
  cannot change HR appointments.
- Each appointment/removal writes a Django administrative audit entry with
  actor, target and action. Superuser accounts are excluded from the target
  selection and protected by the lookup.
- HR administrators remain limited to invitation issue/revocation. Division
  access grants and global administrator appointments remain Group Owner-only.
- Added regression tests for appointment, removal, audit entries, non-owner
  denial and superuser protection. CI verification is pending for this change.


## Central collections and staff payroll foundation — 2026-12-27

- Confirmed the owner-selected Enock Shopping funds route: customer collections
  go to ETG's central merchant account. Checkout does not split funds directly
  to individual sellers.
- Existing payment flow creates a single payment per order, waits for provider
  confirmation, then records immutable commission snapshots and posts gross
  clearing, seller payable and ETG commission journals. Seller withdrawals
  remain subject to verified earnings, refund reconciliation, Finance review
  and evidenced settlement.
- Added ETG payroll foundation linked to the existing ETG staff user account:
  masked employee payout profiles, versioned salary terms, monthly payroll
  runs, employee payroll lines and append-only payroll events.
- Added Finance APIs for employee destination submission, independent Finance
  verification, salary-term creation/approval, payroll-run creation/approval
  and evidenced settlement of each salary line. Creator/approver/payer
  separation is enforced.
- Added migration group_finance.0011_staff_payroll and regression tests.
- Critical limitation: employee payroll and seller payout services currently
  record externally completed transfers and evidence; no bank/mobile-money
  disbursement API is called yet. Payroll journal posting, statutory deductions,
  payslips, recipient-provider onboarding, and verified Airtel/card payment
  callbacks/status verification remain outstanding.
- The payment webhook endpoint still fails closed. Only the MTN status-refresh
  path currently verifies payment status in application code. Do not enable
  live Airtel/card checkout or claim all providers are live until their
  provider-specific authenticated confirmation paths pass tests.
- See docs/ETG_CENTRAL_COLLECTION_AND_PAYROLL.md for the complete flow,
  endpoints, safeguards and remaining provider dependencies. Production
  migrations and real-money activation remain approval-gated.


### Payroll API hardening follow-up — 2026-12-27

- Added a Finance supervisor queue for reviewing staff payout profiles and
  rejected duplicate verified provider-recipient references.
- Corrected masked destination validation and added database uniqueness
  constraints for verified recipient references and payroll payment references.
- Added audited deactivation of old salary terms so new effective salary terms
  can be added without overwriting the prior record.
- Added payroll regression tests for staff-only destination submission,
  full-account-number rejection, independent salary approval, verified
  destination gating, and separate payroll creator/approver/payer roles.
- GitHub Actions verification is pending for the latest branch commit.


## Global ETG product vision and ecosystem roadmap — 2026-12-27

- Added `docs/ETG_GLOBAL_PRODUCT_VISION_AND_ROADMAP.md` as the portfolio strategy and delivery guide for ETG One, AI Assistant, Enock Shopping, Wallet/Payments, Business Manager, Academy, Careers, Logistics, Agriculture, Trust & Protection, Global Trade, Connect, Energy & Connectivity and Developer Platform.
- Defined the product architecture as one connected ecosystem with independently usable product workspaces. Shared navigation and consistent standards do not bypass product-specific authorization, privacy boundaries or independent support ownership.
- Added low-bandwidth/low-cost Android, accessibility, localisation, transparent pricing, fraud protection, human support and privacy-by-design requirements.
- Added differentiated concepts: guided business creation, verified earning opportunities, multimodal universal support with human handoff, fair marketplace practices and digital access.
- Defined phased rollout: platform foundation; useful Uganda launch; everyday utility; regional services; global ecosystem.
- Added measurable outcome categories and a governance rule requiring an owner, user problem, security/privacy review, negative tests, documentation and exact-commit CI before a feature is considered complete.
- Linked the roadmap into `docs/ETG_FULL_SYSTEM_COMPLETION_REQUIREMENTS.md` and corrected the company brand line to the official slogan: “Building Technology. Connecting Africa. Empowering the World.”
- This is a strategic requirements/documentation increment, not implementation of all listed products. Existing modules must be audited before adding duplicate features. The immediate next code slice is a product/division registry and service hub, after checking current routes/dashboard components.
- No production deployment, migration, payment activation, external provider connection or real-money movement was performed. CI verification is pending for the new commits.


## ETG product registry and service hub — 2026-12-27

- Added a central code-backed portfolio catalogue in `storefront/etg_products.py` covering 15 ETG product areas, with division, audience, description, honest maturity label, availability note and optional destination.
- Added public service hub at `/services/` using `storefront/etg_service_hub.html`; catalogue distinguishes existing foundations from planned products and does not imply every product is live.
- Added `products_for_user()` so the Business OS destination is not exposed to unauthorised public visitors from the catalogue. Destination pages must still enforce their own server-side access checks.
- Connected the ETG dashboard banner and division navigation to the service hub and aligned its copy with the official ETG slogan.
- Added regression tests for public catalogue visibility and staff-only Business OS navigation.
- No database migration was needed. No deployment, provider activation, or real-money operation was performed.
- Verification status: GitHub Actions has been queued/in progress for the new code commits; do not mark the feature tested until the exact latest branch SHA has a successful CI run.
- Next: use the registry as the single source for division navigation/search, then add product ownership, lifecycle governance and product-specific launch gates. Avoid adding duplicate dashboard cards or claiming a service is live based on a route alone.


## Product governance register — 2026-12-27

- Added Group Owner-only read-only product governance page at `/business-os/product-governance/`.
- Added a shared governance register for the 15 product areas, showing division, audience, maturity, accountable authority, unassigned product owner and common launch acceptance gates.
- Product owners are deliberately shown as “Not yet appointed”; no staff member has been assigned or given new authority by this change.
- Group Owner retains final appointment and launch approval. Ordinary staff receive HTTP 403 for the governance page; product destinations must continue enforcing their own access checks.
- Corrected the service hub access decorator so the catalogue is publicly discoverable, while restricted Business OS destinations remain hidden from public users and independently protected at destination.
- Added regression tests for public catalogue access, staff denial and Group Owner governance access.
- No schema migration was needed. CI verification for exact latest commit `e857c8dabb3a263b6ef44c2aba167c52c3c7bb64` is queued/pending; feature is not yet marked tested.
- Next: create an audited, delegated product-owner appointment workflow with Group Owner approval, division scope, conflict-of-interest checks and immutable history. Only then expose owner management actions.


## Governance access regression correction — 2026-12-27

- GitHub Actions exposed two regressions in the service-hub iteration: the service catalogue was redirecting anonymous visitors despite the intended public design, and the Business OS view was missing its staff-only decorator.
- Corrected the service hub to be publicly discoverable while keeping staff destinations hidden for non-staff and enforcing access at the destination.
- Restored `@staff_member_required` on the Business OS view so anonymous and ordinary customer requests are redirected to staff login.
- These fixes are committed in `20628f44884775850fbfbbe021a46f7f44b56a63`. The exact latest commit's CI result remains pending; do not mark the feature tested until a successful full test run completes.

## ETG marketing and customer acquisition strategy — 2026-12-27

- Added `docs/ETG_MARKETING_AND_GROWTH_STRATEGY.md` as a permanent Group Marketing strategy and operating specification.
- Established a Uganda-first market sequence, followed by East Africa, Africa and international markets only when product availability and local readiness are verified.
- Defined channel roles for Facebook, Instagram, TikTok, YouTube, LinkedIn, WhatsApp Business, website/SEO and permission-based email.
- Defined content pillars, a campaign brief and approval lifecycle, brand/security controls, metrics, and an initial 30-day zero-ad-spend pilot.
- Added product marketing readiness gates and explicit restrictions against misleading availability, earnings, payment, delivery or testimonial claims.
- ChatGPT's role is to prepare and analyse marketing materials; no publishing, customer contact, paid advertising or spending occurs without explicit approval.
- No external accounts were created, no content was published and no advertising spend was made.
- This is a strategy/documentation milestone, not a live marketing campaign.


## 2026-12-27 — Enock Shopping GPS delivery pricing foundation

- Inspected the existing shipping, seller, order and payment code before implementation.
- Confirmed Shipment already stores origin/destination GPS coordinates, Order already has a shipping_fee field, but checkout currently sets shipping_fee to zero.
- Confirmed payment initialization uses Order.total, so a verified delivery quote can be included in central collection after checkout integration.
- Added shipping/distance.py: coordinate validation, configured HTTPS OSRM-compatible road routing, fail-closed no-route/provider handling and deterministic transport fee calculation.
- Added shipping/test_distance.py covering invalid coordinates, missing/insecure routing configuration, route parsing, no-route behaviour, minimum fee and rounding.
- Added docs/ENOCK_SHOPPING_GPS_DELIVERY_PRICING.md covering customer consent, seller pins, multi-seller delivery legs, pricing governance, finance separation, privacy and launch gates.
- Updated ETG_FULL_SYSTEM_COMPLETION_REQUIREMENTS.md.
- Current status: calculation foundation committed; not integrated into seller profiles, customer checkout, order quote snapshots, finance ledger or payment flow. No routing provider or tariff is configured. No live GPS collection, payment activation, deployment or migration was performed.
- Commits: 65132f144062bfee7e481b46a5cb7a698e191b3c; 9c015f611b2039f50e8f4aadda23775facf93421; 87fb8507151a5ce8b1058c7c467e2d678ed3ddde.


## 2026-12-27 — Seller store GPS location workflow

- Added seller collection-point address, latitude and longitude to SellerProfile with paired-coordinate and geographic-range validation.
- Seller owners can submit or update only their own store location through the existing seller profile API.
- Verification fields are read-only to sellers. ETG Logistics/Shopping supervisors and Group Owner can verify a submitted location through `POST /api/sellers/{id}/verify-store-location/`.
- Verification records verifier and timestamp in the seller profile and writes a Django admin audit log entry.
- Any later address or coordinate change clears verification and requires review again.
- Added tests for seller location submission, prevention of self-verification, authorised verification/audit and invalidation after location changes.
- Added migration `sellers.0007_seller_store_gps_location`. Migration is committed only; it has not been applied to any database.
- Still not implemented: browser GPS/map capture, customer delivery pin/consent, pricing policy, route quotation API, multiple seller legs, order quote snapshots and checkout/payment integration.


## 2026-12-27 — Customer delivery location and GPS consent foundation

- Added `shipping.CustomerDeliveryLocation` and migration `shipping.0014_customer_delivery_location`.
- Added authenticated customer API at `/api/shipping/delivery-locations/` for creating, listing, updating and deleting only the signed-in customer's saved delivery locations.
- Manual address-only delivery locations are supported without GPS consent.
- GPS coordinates require explicit consent; the server records the consent timestamp and consent text version. Coordinates are range-checked and must be supplied as a pair.
- Added tests for manual address entry, GPS consent enforcement, timestamp recording, cross-customer privacy and invalid coordinate rejection.
- No browser GPS prompt, map component, checkout integration, route quote, delivery tariff or payment change has been enabled.
- Migration is committed only and has not been applied to any database.


### Additional seller GPS privacy hardening
- Added private `GET/PATCH /api/sellers/{id}/store-location/` endpoint for seller owners and authorised ETG staff.
- Exact address and coordinates are write-only in public seller profile representations and cannot be scraped from seller directory/profile APIs.
- Added tests for public redaction and cross-customer denial.

## 2026-12-27 — Delivery tariff and QR workflow audit

- Added owner-managed `shipping.DeliveryTariff` configuration with zone/currency, base fee, per-kilometre rate, minimum fee, maximum service distance and effective dates.
- New tariffs default inactive. Django admin management is restricted to Group Owner/superuser and admin changes are auditable.
- Added migration `shipping.0015_delivery_tariff` and model tests for tariff validation. Migration is committed only and has not been applied to any database.
- This is a policy/configuration foundation only: route quotation, multi-seller delivery legs, quote snapshots, checkout fee collection and finance posting remain unimplemented.
- Audited QR implementation: shipment QR + shipment-bound OTP verification exists, including staff scanner console, native browser QR scanning with manual fallback, customer/shipment binding and delivery-proof gating. Automated tests cover the core workflow.
- Payment-receipt QR verification is not currently established. Added `docs/ENOCK_SHOPPING_QR_VERIFICATION.md` to keep shipment verification separate from a future public-safe payment receipt verifier.
- CI must be checked for the exact latest branch commit before reporting test success. No production migration, deployment or live payment action was performed.

## 2026-12-27 — Secure customer delivery quote API

- Added `shipping.quotes` service to calculate delivery prices only from verified seller collection coordinates, the authenticated customer's own GPS-consented delivery pin, active ETG tariffs and the configured road-routing provider.
- Added authenticated `POST /api/shipping/delivery-quotes/`. The client supplies seller and saved-location IDs only; client-supplied distances and fees are not used.
- Added immutable `DeliveryQuote` records with a random reference, road distance, route duration, tariff/currency/fee snapshot, provider and 15-minute expiry.
- Quotes fail closed for unverified seller locations, another customer's pin, missing GPS consent, missing/inactive tariff, routing failures and distances beyond the tariff service limit.
- Added automated tests for server-side pricing, client price tampering, cross-customer access, unverified seller location, missing GPS consent, inactive tariffs, maximum route distance, authentication and snapshot immutability.
- Added a read-only Group Owner admin audit view. Added migration `shipping.0016_delivery_quote`; it is committed only and has not been applied to any database.
- Still outstanding: configure and test the routing provider; connect quote references to checkout/order snapshots; aggregate multiple seller legs; add fee to order total and central payment amount; post delivery revenue/carrier payable/refund entries in ETG Finance; build browser GPS/map UI.
- No live payment, deployment or production database operation was performed. Exact-commit CI verification is pending.
- Follow-up auditability hardening: delivery quotes now retain immutable snapshots of the exact seller/customer coordinates used and the base, per-kilometre and minimum tariff values. Added data-preserving migration `shipping.0017_delivery_quote_snapshots`; it refuses to invent missing historical GPS inputs.
- Tariff selection now prefers an active seller-country-specific zone tariff and uses a global tariff only as fallback.

## 2026-12-27 — Delivery quote integration with order checkout

- Added immutable `shipping.OrderDeliveryLeg` and migration `shipping.0018_order_delivery_leg` to attach one quote to one seller delivery leg and prevent quote reuse.
- Marketplace checkout now requires one unexpired customer-owned delivery quote per distinct seller. It validates seller coverage, currency, single customer destination, current seller location verification and unchanged route coordinates.
- Checkout adds accepted delivery fees to `Order.shipping_fee` and `Order.total`; existing payment initialization reads `Order.total`, so the central collection amount includes accepted delivery charges.
- Order API responses expose a customer-safe delivery-leg breakdown with seller name, road distance, currency and fee, without exact GPS coordinates.
- Updated seller checkout tests for mandatory quote use and delivery fee inclusion; added a regression test that seller-backed checkout cannot bypass delivery pricing.
- Platform-owned goods still have no verified distribution-point origin and are not charged a seller delivery leg. This needs a separate ETG fulfilment-origin policy before automatic delivery pricing can apply to them.
- Checkout UI quote selection, live routing-provider configuration, ETG Finance delivery revenue/carrier payable entries, delivery-fee refund allocation and final exact-commit CI remain outstanding. No production migrations, deployment or live payments were performed.

## 2026-12-27 — Delivery fee posting into ETG Finance

- Added `DeliveryFeePostingMap` and migration `group_finance.0012_delivery_fee_posting_map` for the central clearing asset and separate delivery income account.
- After authenticated payment confirmation, the payment workflow now attempts a balanced delivery-fee journal entry, separate from product proceeds and seller commission. The entry is idempotent per order.
- Missing Finance configuration does not reverse a provider-confirmed payment; it creates a `delivery_fee_posting_pending` audit event for Finance follow-up.
- Added Finance-supervisor retry endpoint `POST /api/admin/group-finance/delivery-fees/orders/{order_id}/post/`, requiring a successful payment record and existing delivery legs.
- Added tests for balanced delivery-fee recognition, duplicate-post protection and missing-map handling.
- Carrier payable/cost recognition and delivery-fee refund allocation remain outstanding. Finance must record verified carrier invoices/settlements separately; delivery fees are not automatically profit.
- QR regression review: the shipment QR + shipment-bound OTP + separate delivery-proof workflow remains in place. GPS delivery quotes and Finance posting do not change shipment QR semantics. Payment-receipt QR remains a separate future feature.
- Migration and test suite have not been run against the user's Codespace or production database. Exact-current-commit CI verification is pending.



## 2026-12-27 — Independent delivery partner self-registration foundation

- Added authenticated self-registration for an existing Enock Shopping account at `POST /api/shipping/delivery-partners/applications/`; applicants do not receive ETG staff privileges or a separate login.
- Added private application status retrieval at `GET /api/shipping/delivery-partners/applications/`.
- Applications capture legal name, contact phone, transport mode, service area and (for motor vehicles) licence and registration details. Terms acceptance is required.
- Added pending/approved/rejected/suspended application lifecycle fields and a Group Owner-only review endpoint. Decisions are recorded in Django's admin audit log.
- Approval is not yet a dispatch credential, job assignment, verified payout destination or permission to receive automatic transfers. No identity document uploads or raw bank/mobile-money numbers are collected in this stage.
- Next: connect approved applicants to the independent dispatch/job pool, add provider-verified payout recipient profiles, courier earnings/payable ledger, customer-confirmed QR/OTP completion, and sandboxed disbursement adapter.
- No production migration, deployment or live payout was performed. Exact-commit CI verification is pending.


## 2026-12-27 — Delivery partner application page

- Added the authenticated mobile-friendly Enock Shopping page at `/delivery-partner/`; it is linked from the signed-in Shopping navigation.
- Applicants can submit their application through the page using their existing Shopping account, then return to see the private application status and any review note.
- The form adapts licence and vehicle-registration requirements to motorised transport options and explains that application approval does not guarantee jobs, employee status or payout activation.
- Added page tests for login protection, form rendering, successful submission and duplicate-submission protection.
- Delivery partner registration and review are now represented in both the API and customer-facing page. Dispatch/job pool, assignment, delivery proof integration and payout remain unimplemented.
- Latest branch CI is running; do not treat the page or migration as verified until the exact current commit's workflow succeeds.


## Independent courier dispatch foundation — 2026-12-27

Added `CourierDispatchJob` and append-only `CourierDispatchEvent` records, with migration `shipping.0020_courier_dispatch_job`. Group Owner / Logistics supervisor can publish eligible shipments to the approved independent courier pool. Approved couriers can view open jobs and accept one active job transactionally. Database constraints enforce one job per shipment and one active job per independent courier. The open board omits private seller/customer addresses and GPS pins; only the accepted courier receives exact collection/delivery details. Existing fleet dispatch assignments are checked to prevent duplicate allocation. API and tests are in `shipping/courier_dispatch.py` and `shipping/test_courier_dispatch.py`. Migration is not applied. Courier progress/completion, customer-facing tracking, payout ledger and automatic provider disbursement remain unimplemented; QR/OTP and delivery proof remain mandatory and separate. See `docs/ETG_INDEPENDENT_COURIER_DISPATCH.md`.


## Enock Shopping — seller and courier payout destination foundation

- Added private payout destination profiles for verified sellers and approved couriers.
- Added Finance-supervisor verification endpoints with opaque recipient references and append-only Finance audit records.
- Any payee destination change invalidates prior verification.
- Seller payout requests now require a verified destination and include only approved commission entries from orders with authoritative DELIVERED status.
- Finance rechecks the seller destination at payout review and settlement.
- New migrations: sellers.0008 and shipping.0019. Not applied to any database.
- Automated tests added for masked-only entry, seller/courier ownership, approval requirements, Finance verification and verification invalidation.
- Still pending: courier earnings/payable ledger, courier rate approval, provider API verification/disbursement and full CI result.

## Courier earning ledger foundation — implemented, not a live payout

- Added owner-approved, effective-dated per-delivery rates by transport mode and currency. A rate cannot be active without a separate approver and approval timestamp; the creator cannot approve their own rate.
- Added one immutable courier earning snapshot per shipment, bound to the actual fleet assignment or accepted independent courier job and the immutable delivery-proof record.
- The authoritative shipment transition now attempts to create the earning after delivery proof and DELIVERED state are committed in the same transaction, before fleet assignments are released.
- The service requires an active assigned courier, matching active approved rate and exact successful order payment (amount, currency, customer and order). Missing payment reconciliation or rate places the earning on hold rather than paying or guessing.
- Added append-only earning events and read-only Django admin visibility.
- Added courier-only GET /api/shipping/courier/earnings/; each courier sees only their own earning records and a clear notice that an earning is not proof of payout.
- Duplicate delivery calls cannot create a second earning because the shipment relation is one-to-one and the service is idempotent.
- Added Finance-supervisor-only courier earning queue, approve/reject workflow, and evidence-based settlement endpoints. Approval requires a verified courier destination and posts a separate debit to courier expense / credit to courier payable journal. Settlement requires a different Finance actor, unchanged verified destination, provider reference, settlement evidence and reconciliation reference; it posts debit courier payable / credit clearing and marks the earning paid in one transaction. No provider transfer is initiated automatically.
- COD orders without a matching successful central Payment record remain on hold; no assumed cash collection is treated as ETG-reconciled money.
- Migration shipping.0024_courier_earning_ledger.py is not applied to any database; it follows the reconciled shipping migration chain.


### Courier payout destination privacy regression tests — added, awaiting CI

- Added tests covering approved-courier-only access, private ownership, masked-only destination entry, rejection of full account numbers and Finance-only field tampering, and automatic invalidation of prior verification after destination changes.
- Updated seller payout fixtures to use DELIVERED orders, matching the actual rule that seller earnings are withdrawable only after delivery.
- Latest commits: `bb57554609d5404267a4100f5c8e8a64478caee3` (seller payout fixture correction), `a705a27bcd0e6fbbff0afed9d8df5f89d3ca4601` (courier destination tests), `95070b172c6dede6a225ac85ff0ac8d2b1baf49a` (documentation correction).
- GitHub Actions for the corrected fixtures and new tests is running; do not treat tests as passed until the latest branch-head run completes successfully.


### Courier Finance approval and payable settlement foundation — implemented, CI pending

- Added a dedicated courier payable posting map with distinct active Expense, Liability and Asset accounts; it is separate from seller payable and delivery-fee income mappings.
- Added Finance supervisor endpoints for the courier earning queue, approve/reject review, and evidenced settlement.
- Approval is blocked without Finance-verified payout destination, delivered shipment, delivery proof, reconciled successful payment snapshot, approved rate and configured courier account mapping.
- Courier, delivery-recording actor and approval actor cannot perform conflicting approval/settlement actions. Settlement is performed by a different Finance supervisor.
- Approval posts the courier expense and payable journal. Settlement posts payable reduction against clearing only with provider, evidence and reconciliation references.
- Earning status changes use controlled atomic service transitions and append-only earning events; journal references are unique per earning.
- No live provider API or transfer is initiated. Settlement records an externally completed transfer with evidence only.
- Added group_finance.0013_courier_payable_posting_map; not applied to Codespaces or production.
- Added Finance workflow tests. Exact branch-head CI passed on commit 2b511a3f6dc16d91320b748a3f0d5547d6d2b112 (Django CI run 52381639243). The isolated database migration rehearsal and user Codespaces tests remain pending.


## 2026-12-28 — Courier Finance CI verification

- Exact branch-head commit `2b511a3f6dc16d91320b748a3f0d5547d6d2b112` passed GitHub Actions Django CI (run `52381639243`).
- This verifies the workflow on GitHub's CI database; it does not apply migrations to Codespaces or production, validate provider accounts, or execute real payouts.
- Follow-up: add API-level regression coverage that denies non-Finance users and confirms the Finance queue returns only masked payout destination details, never opaque recipient tokens.


## 2026-12-28 — Controlled courier earning hold resolution

- Added Finance-supervisor-only `POST /api/admin/group-finance/courier-earnings/{id}/resolve-hold/`.
- The action can only move ON_HOLD to PENDING_REVIEW after the exact provider payment is successful and matches the order, customer, provider, amount, currency and reference, and an active independently approved effective-dated courier rate exists.
- Requires delivery proof and DELIVERED shipment; courier, delivery actor, rate creator and rate approver cannot resolve the hold.
- Appends both courier earning and Finance audit events. It does not approve, accrue or pay the earning.
- Cash-on-delivery is deliberately blocked pending a separate remittance and bank-deposit reconciliation workflow; a courier claim alone cannot release cash.
- Added regression tests for late payment reconciliation, COD blocking and delivery-actor conflict. Exact-commit CI is pending.

## Cash-on-Delivery remittance reconciliation design
- Added `docs/ENOCK_SHOPPING_COD_REMITTANCE_RECONCILIATION.md`.
- Defines courier cash declaration as unverified claim, separate custody handover, central deposit evidence, independent two-person Finance reconciliation, exact order/amount/currency matching, unique deposit allocation and append-only audit.
- COD cannot create a successful Payment or release seller/courier settlement until independent deposit reconciliation invokes the same reusable verified-payment posting pathway used by online payments.
- COD remains blocked from courier earning hold resolution; no COD reconciliation models/API, bank integration, production migration or payment activation has been implemented.
- Next engineering step: extract and regression-test shared online payment-success posting service before implementing COD records and reconciliation endpoints.
## Shared verified-payment confirmation service
- Added `payments/services.py` with `confirm_verified_order_payment`, a transaction-safe, idempotent service for payment confirmation after a trusted caller has independently verified evidence.
- Refactored MTN MoMo status refresh to use the shared service, preserving order-paid transition, stock reservation consumption, seller commission snapshots/accounting, delivery-fee journal posting or Finance pending audit, and seller notifications.
- Added service tests for idempotent repeated confirmation and rejection of payment/order amount mismatch.
- This is a foundation for COD reconciliation only. It does not accept courier/client claims, does not implement COD deposits, and does not enable COD payments or payouts.
- Follow-up validation: full CI must pass for the latest branch head; confirm the payment refresh response serializes the updated payment instance (fixed by assigning the service return value).
### Payment-confirmation service hardening
- Shared confirmation now also requires the Payment provider to match the Order payment method, preventing a COD/online-method mismatch from entering the same success pathway.
- Confirmation metadata stores only an allowlisted provider-status label; raw provider payloads, credentials and payer details are not copied into the verified-status field.
- Added regression tests for provider-method mismatch and metadata redaction.
- Full automated CI remains in progress; these latest hardening commits are not yet verified by a completed workflow run.
### COD reconciliation record foundation
- Added immutable `CODCashDeclaration` records that capture the courier, shipment, amount/currency and expected order total snapshot. A declaration is a claim only and does not create or confirm a payment.
- Added immutable `CODDeposit` records for Finance-entered central deposit evidence, using an approved destination alias and unique provider reference; no bank account credentials are stored.
- Added one-to-one `CODReconciliation` snapshots so a declaration and deposit cannot be allocated to multiple reconciliations, plus append-only `CODReconciliationEvent` records.
- Database constraints require positive amounts and consistent pending/approved/rejected decision fields. Reconciliation records are not editable through Django admin; admin views are read-only.
- Added tests for uniqueness, immutability, append-only events and decision-state constraints.
- **Not yet implemented:** courier declaration endpoint, Finance deposit/reconciliation APIs, two-person approval service, shared payment confirmation integration for COD, and COD activation. No migration has been applied to any database.
### COD cash declaration and central-deposit reconciliation workflow
- Added courier cash declarations linked to a delivered shipment and the assigned courier's held earning. The declaration snapshots order total/currency and does not create a payment.
- Added Finance-only central deposit recording with a unique provider reference and configured approved destination alias. `ETG_COD_APPROVED_DESTINATION_CODES` must be configured; arbitrary destinations are rejected.
- Added Finance reconciliation queue/create, supervisor approve and reject endpoints. One declaration and one deposit can be allocated only once; exact amount, order total and currency must match.
- Independent approval excludes the courier, delivery actor, deposit recorder and reconciliation requester. Approval creates a COD Payment and calls the same shared verified-payment service used by online payments, preserving stock, commissions, delivery-fee accounting and notifications.
- COD courier earning hold resolution now additionally requires the payment to link to an approved CODReconciliation. A manually created/succeeded Payment or courier cash claim alone cannot release it.
- Added service-flow tests for assigned courier checks, approved destination allowlisting, exact central deposit reconciliation, payment confirmation and preserving the delivered order state.
- Remaining: full CI on the latest commit, bank statement API/import, deposit reversals/partial/multi-order exception workflows, and explicit owner approval before any production migration or COD activation.
### COD reconciliation security and Finance queue refinements
- Finance COD deposit/reconciliation routes are grouped under `/api/admin/group-finance/`; the courier declaration remains under `/api/payments/cod/declarations/`.
- Finance queue now returns pending reconciliations plus unallocated courier declarations and central deposits, so partial/mismatched cash reports remain visible for manual exception handling.
- Shared payment confirmation now rejects COD payments unless the order is delivered with proof and the exact payment is linked to an approved reconciliation. The idempotent COD path repeats the reconciliation/delivery checks.
- COD commission posting uses the existing `cod_delivered` eligibility event; seller notifications identify reconciled COD after delivery instead of telling sellers to prepare already-delivered orders.
- Declaration and central-deposit records also create append-only ETG Finance audit events. Timestamp checks prevent future collection/deposit records and deposits predating cash collection.
- Latest migration consistency check passed on commit `7d2bf37...`; full automated tests have been running in GitHub Actions. Later route/security/audit refinements have new CI runs queued or in progress; do not mark the COD workflow fully validated until the latest branch head passes.


- **COD deposit reversal safeguard:** added recorded/reversed deposit state, immutable reversal events, independent Finance-supervisor endpoint, and guards that keep reversed deposits out of allocation/approval. Partial/excess and multi-order deposits remain unsupported; no money movement or production migration is enabled.


### COD CI verification and next-stage allocation design — 2026-12-29
- [x] The exact commit `1b2956855f54cea3824e803511984cb4ed0c15b1` passed the complete GitHub Actions pull-request CI workflow: Django system check, migration-file consistency and automated tests all succeeded (run 52392433788).
- [ ] The separate push-triggered workflow for the same commit remains stuck in progress; it does not negate the successful pull-request run, but should be monitored.
- [x] Added `docs/ENOCK_SHOPPING_COD_DEPOSIT_ALLOCATION_DESIGN.md` defining a safe expand-and-contract path for multiple deposits per COD order and one deposit funding multiple COD orders.
- [x] Added immutable allocation/event models and migration `payments.0005_cod_deposit_allocations` with legacy one-to-one reconciliation backfill.
- [x] Added transaction-locked deposit/reconciliation balance reservation, same-currency checks, available-balance calculations, independent allocation decision APIs and full aggregate funding gate.
- [x] Updated Finance dashboard and read-only admin views for partial first deposits, additional deposit allocations and allocation decisions.
- [x] Added regression tests for multiple deposits per order, one deposit across multiple orders, remaining balance and partial funding blocked from payment.
- [ ] Exact latest-commit CI, duplicate/concurrency/reversal regression coverage and isolated migration backfill rehearsal remain outstanding.
- [ ] Partial/excess, duplicate, reversed, ambiguous and concurrent allocation exceptions remain blocked from payment confirmation until the new allocation workflow is implemented and tested.
- No production migration, COD activation, external bank integration, disbursement or real-money transfer is enabled.


### COD deposit allocation implementation update — 2026-12-29
- [x] Added CODDepositAllocation and append-only CODDepositAllocationEvent models with positive-amount, uniqueness and valid decision-state constraints.
- [x] Added payments.0005_cod_deposit_allocations, converting the legacy reconciliation-to-deposit relation to many-to-one and backfilling every existing reconciliation as an allocation snapshot. This migration has not been applied to any database.
- [x] Added transaction-locked allocation creation and decisions, same-currency checks, pending/approved balance reservations, duplicate pair protection and remaining deposit balance reporting.
- [x] Added separate allocation approval/rejection and final reconciliation approval by a different Finance actor. Final payment confirmation requires all allocations approved and their aggregate to equal the exact COD order total.
- [x] Added APIs for additional deposit allocations and allocation decisions; updated Finance queue data, read-only admin records and dashboard controls.
- [x] Added tests for multiple deposits funding one order, one deposit funding multiple orders, available deposit remainder, partial funding not confirming payment, allocation self-approval prevention, and reversal blocked while funds remain reserved.
- [x] The migration/model foundation commit `24aed8835b1e0df715572be77f4311a4d592540c` passed Django system check, migration consistency and automated tests (run 52394913358).
- [ ] Exact latest branch-head CI is not yet confirmed; later service/API/dashboard/test commits require their own exact-head run. A separate queued run is waiting on GitHub Actions.
- [ ] Remaining: duplicate/concurrency/rejection-release/API permission tests, inspect the exact CI test output, and rehearse migration/backfill on a disposable copy of the intended database.
- No production migration, COD activation, bank integration, disbursement or real-money transfer is enabled.

- Latest COD allocation code checkpoint: `83b86eebdf0f07602ae40c6cd9e7618fdb4f7a10` (Finance dashboard now shows aggregate allocated/approved/remaining order balances). The full latest branch still requires a completed exact-head CI run; no production database was migrated.

- Latest allocation regression-test commit: `60addd2c4616767024e2ffe831f84b6635896274`. The migration-only commit passed checks and tests, but that result does not validate the later service/API/UI changes. Exact branch-head CI remains pending.

- [x] Added reconciliation lifecycle safeguards: final rejection is blocked after any deposit allocation is approved; pending allocations are released when a reconciliation is rejected; allocation decisions are blocked once their parent reconciliation is no longer pending.
- [x] Added regression tests for approved-allocation rejection protection, late allocation decisions after reconciliation rejection, and deposit balance release after allocation rejection.
- Latest COD lifecycle guard commits: `308b63fd99807e25ef07add5b07685741a75c6f6` (service safeguards) and `d42b7e7bee8c1f2b2f7eb031687db005e3e9ea0f` (release-balance tests). Exact latest-commit CI is not yet visible in GitHub Actions; do not treat the earlier migration-only passing run as validation of these changes.

- [x] Added COD Finance API permission regression tests: Finance viewer can read the reconciliation queue, Finance staff cannot read it, non-Finance staff cannot record central deposits, and only a Finance supervisor can reach allocation decision processing.
- Latest API permission test commit: `13ac873934d4978b93ad169fd38d0f7fe28da693`. Exact branch-head CI remains pending; prior Actions runs were queued/in progress.


### COD additional-allocation validation hardening — 2026-12-29
- Additional deposit allocations now revalidate that the parent record still represents a delivered COD order, that the declared order total/currency has not changed, and that no Payment record already exists.
- They reject central deposits timestamped before the courier's cash collection and require statement evidence before reserving funds.
- Added a regression test for a deposit that predates the cash collection.
- Commits: `c3a6ee240afbcb8ec900c25b18bf0834ef09d892` (service validation) and `8866ca9e37bd246273cc79f412d39f9d82521c57` (regression test).
- The preceding exact branch-head commit `dd50d409b49ab91a3e471ad8572fd1c1629ae151` passed complete GitHub CI (run 52397481077). These new changes require their own exact-head CI run.
- No production migration, COD activation, external bank integration or real-money movement is enabled.

## COD allocation currency revalidation (2026-12-29)
- Revalidated allocation currency against the central deposit during independent allocation approval.
- Revalidated every allocation and its linked deposit against the COD order currency and positive amount before final reconciliation/payment confirmation. This also protects against inconsistent historical rows preserved by the allocation backfill.
- Added a regression test that simulates legacy currency mismatches and confirms neither allocation approval nor COD payment confirmation can proceed.
- Commits: `87207ab` (service guard) and `2285191` (regression test).
- CI for the latest branch commit must pass before this is marked verified. No database migration was applied and no payment was activated.
- PostgreSQL concurrency testing and migration rehearsal against a disposable/restored legacy database remain release gates.

- Marked `payments.0005_cod_deposit_allocations` intentionally forward-only. A downgrade to the previous one-to-one deposit relation is not safe once deposits are shared; rollout therefore requires a rehearsed backup/restore and forward-repair plan.

## COD allocation migration and CI review (2026-12-29 continuation)
- Reviewed `payments.0005_cod_deposit_allocations`: it converts the legacy reconciliation deposit relation to many-to-one, creates allocation and append-only event tables, and backfills one allocation per existing reconciliation while preserving the linked deposit reference, amount, currency, decision status, actor/time, note and evidence snapshots.
- The migration is intentionally forward-only because a simple reverse cannot restore the former one-to-one relationship after deposits are shared.
- Hardened allocation approval and final reconciliation to revalidate allocation/deposit/order currency, positive amounts, deposit status, date and evidence snapshots before payment confirmation.
- Corrected the allocation design document so it no longer presents an old CI result as validation of current code.
- Commits: `87207ab`, `2285191`, `b84e7a0`, `c7dcb0e`, `df21540`, `0cc1a46`, `b99f5b6`.
- Latest branch head at this documentation update: `b99f5b6d4976e7dd6fb768c6299ba8469e021f4b`.
- Latest exact-head CI has not yet been confirmed successful. Several GitHub Actions runs remain in progress; do not treat older commit CI as proof for this head.
- No migration was applied. The migration still requires a rehearsal on a disposable/restored database with representative legacy records and PostgreSQL concurrency testing before production approval.


## COD allocation migration preflight update (2026-12-29)
- Added a pre-schema migration validation pass to `payments.0005_cod_deposit_allocations`.
- The preflight checks legacy deposit links, positive and bounded amounts, currency consistency, provider and statement evidence, deposit status, and reconciliation decision-state evidence. Inconsistent records stop the migration with a bounded list of affected IDs before the schema alteration/backfill.
- Commit: `831632d040ae7f02ed7a9eb5e0375f532d70a98f`.
- Exact-head CI and migration rehearsal remain outstanding; do not apply this migration to the tracked legacy SQLite database or production.

- Follow-up correction: migration preflight diagnostic strings now render real line breaks in their exception message (`0785b082f10bac3226822a413118107d99e31697`). The latest branch head at this point is `0785b082f10bac3226822a413118107d99e31697`; its CI run is queued, while earlier branch runs remain in progress. No successful CI result is claimed for this head.


## Seller payout recipient snapshot hardening (2026-12-29)
- Added `SellerPayout.destination_verified_at` and migration `sellers.0009_seller_payout_verification_snapshot`.
- Seller payout creation snapshots Finance's destination verification timestamp. Review, settlement and idempotent retry compare the exact snapshot; re-verification invalidates the old request even if the masked account display is unchanged.
- Existing payouts get a null snapshot and must be cancelled/re-requested after current recipient verification; no historical timestamp is invented.
- Added regression test for re-verification between request/review and review/settlement.
- Commits: `79753d2`, `fd46dc6`, `f2b61ef`, `21ab4a7`, plus migration commit recorded in branch history.
- No migration applied to Codespaces or production. Latest CI pending.


## Finance seller settlement readiness report (2026-12-29)
- Added `/api/admin/group-finance/seller-settlement-readiness/`, restricted to Finance supervisors.
- Added a read-only table in the Finance Operations workspace showing each seller/currency's delivered-order approved earnings, confirmed refund reversals, pending/processing/paid payout reservations, available balance for review, and payout destination verification state.
- The report never combines currencies, excludes cancelled/failed reservations, masks destination details, and flags negative balances as Finance exceptions. It does not initiate payouts.
- Added endpoint permission/limit tests and a dedicated calculation regression test. CI status must be checked against current branch head before marking verified.


## Finance seller settlement readiness reporting — implementation handover (2026-12-29)

- Read-only API: `GET /api/admin/group-finance/seller-settlement-readiness/`.
- Finance supervisor only. Bounded limit 1–200 (default 100).
- Computes balances by seller/currency: approved commission entries for delivered orders minus confirmed seller-net refund reversals minus pending/processing/paid payout reservations. Cancelled and failed payout requests do not reserve funds.
- Displays masked destination and verification state only; opaque provider recipient references are excluded.
- Negative balances are flagged; available-for-review is clamped at zero and no payout action is initiated.
- Added Finance Operations workspace table and regression tests for supervisor access, limits, delivered earnings, refunds, payout reservations and private recipient data.
- Relevant commits: `649d4d3`, `82c5489`, `fe941c0`, `119bc4a`, `6a9bf24`, `5d28787`, `8deb235`, `d9f38a0`, `72a650e`, `28be1d2`.
- Latest code commit at this handover: `28be1d240202396fbbe0cc152a27dcf3a50dc735`. CI for this exact head is not yet confirmed; previous workflow runs were queued/in progress.
- No schema migration, production database changes, live payment calls, disbursements or deployment.
- Next: validate this endpoint and workspace in CI; then add Finance exception reporting for carrier costs/delivery-fee allocation and a seller/courier settlement reconciliation report. Keep external transfers disabled.


## Finance courier earnings and settlement workspace (2026-12-29)

- Added the courier earning queue to the Finance Operations workspace using the existing supervisor-only API and existing hold-resolution, review and settlement-evidence endpoints.
- Queue includes courier, shipment status, source type, transport mode, approved rate reference, earning amount/status, hold reason and masked payout destination. Opaque provider recipient tokens are never returned.
- Actions are gated by current status: ON_HOLD → resolve for review; PENDING_REVIEW → approve/reject; APPROVED → record externally confirmed settlement evidence. PAID/CANCELLED records are excluded from the default open queue.
- Backend remains authoritative for verified payment, delivery proof, approved rate, Finance-verified payout destination, independent approver/payer, destination verification snapshot, provider reference uniqueness and courier payable journal posting.
- Courier expense/payable accounting is distinct from seller commission liability and customer delivery-fee income. No external transfer is initiated.
- Added supervisor/unscoped-staff/customer queue permission tests and optimized destination loading. CI must be checked on exact latest branch head; no production migration/deployment.


## Delivery-fee and courier-cost reconciliation design (2026-12-29)
- Added `docs/ETG_DELIVERY_MARGIN_AND_COURIER_RECONCILIATION.md` to define a safe allocation bridge between paid seller delivery legs and approved courier earning snapshots.
- Documented that delivery-fee income and courier expense/payable are separate existing journals; neither currently proves order-level courier cost allocation or delivery contribution.
- Defined amount/currency caps, immutable allocation snapshots, pending reservations, independent approval, transactional concurrency controls, refunds/reversals and exception queues.
- No allocation model/API/report or migration was added in this design step. The next implementation phase must begin with a read-only discovery report and tests; do not infer ambiguous historical relationships.
- No production migration, deployment, live payment or payout was performed.


## Read-only delivery-cost discovery API (2026-12-29)
- Added Finance-protected endpoint `/api/admin/group-finance/delivery-cost-discovery/` with bounded `limit` (1–200).
- It lists existing order delivery legs and courier earning snapshots, checks payment/delivery proof state and deterministic delivery-fee/courier accrual/settlement journal references, and reports discrepancies by currency.
- Added permission, read-only/no-mutation and limit tests.
- This is discovery only: it does not create or infer delivery-leg-to-courier allocations, does not verify external bank statements, and does not calculate order-level delivery contribution.
- Full automated tests and exact-head CI remain to be verified.

- Follow-up hardening: delivery-fee journal reconciliation is now checked once per order against the aggregate order shipping fee, and the sum of immutable seller delivery legs is checked against that order amount. This avoids falsely comparing each seller leg to the entire multi-seller order fee. The currency-level source-total difference is explicitly labelled as not being delivery margin.

- Allocation foundation added: immutable seller-delivery-leg ↔ courier-earning allocation snapshots, pending/approved/rejected decisions, amount/currency constraints, append-only events and Finance-supervisor-only APIs.
- Pending and approved allocations reserve capacity on both source records; transactional row locks protect both sides from over-allocation. Allocation creation requires a confirmed order payment and posted order-level delivery-fee and courier-accrual journals. Courier earning and delivery leg must belong to the same order and currency.
- The allocation workflow does not initiate payouts, alter courier earnings, or create a margin/profit claim. Full PostgreSQL concurrency and realistic fixture tests, branch CI and migration rehearsal remain release gates.

- Finance Operations dashboard now includes a supervisor-only delivery allocation workspace: eligible paid/delivered source discovery, same-order/same-currency selection, pending allocation creation, and independent approve/reject controls with mandatory review notes.
- Eligibility lists require confirmed order payment, delivered shipment proof, posted and reconciled source journals, and approved courier earnings. The API repeats all critical checks server-side; the dashboard is not a trust boundary.
- Duplicate source pairs are rejected explicitly. Pending allocations reserve both source capacities until approved or rejected. No payout or bank/mobile-money transfer is initiated.


### Mobile-money integration safety update
- MTN MoMo collection token request was corrected to send X-Target-Environment and omit the unverified grant_type body; default currency is UGX.
- Non-sandbox MTN hosts now require the explicit ETG_LIVE_MONEY_ENABLED=true switch. This does not itself authorise live money movement.
- Airtel adapter is fail-closed pending verification against the merchant's approved Uganda developer-portal contract.
- Added automated tests for the MTN token headers/body, the live-host gate, and Airtel fail-closed behaviour.
- Actual provider sandbox credentials and sandbox access have not yet been confirmed. No provider requests or real transfers were made during this code change.

## Delivery-cost allocation migration consistency repair — 2026-12-29

The exact-head CI run for the previous allocation change passed Django's system
check but failed `makemigrations --check --dry-run`: Django proposed rebuilding
`ship_delivery_cost_alloc_review_state`. The test step was skipped because the
migration check failed. Added
`shipping/migrations/0020_rebuild_delivery_cost_allocation_review_constraint.py`
to explicitly remove and recreate that constraint from the current model
definition, so the migration state can converge. This is a schema constraint
rebuild only; it does not change application records or authorize running
migrations against any existing database. The new commit must pass the exact
GitHub Actions migration check and full test suite before this repair is
considered verified. No production migration, deployment, or live payment
operation was performed.

## CI regression repair — 2026-12-29

The migration consistency check now passes on the delivery-cost allocation constraint repair. The subsequent full test run exposed six test failures/errors (967 tests ran): two seller-settlement readiness tests were attached to a fixture without the expected users; three seller-payout workflow fixtures did not snapshot the verified destination timestamp; and one MTN token test indexed an omitted optional request payload. Updated the test fixtures/assertion accordingly. These changes correct test setup/expectations; they do not weaken payout destination verification or payment controls. Await a new exact-head CI run before considering the suite green. No live payment operations or production database changes were performed.

## Provider-neutral disbursement engine design — 2026-12-29

Added `docs/ETG_PROVIDER_NEUTRAL_DISBURSEMENT_ENGINE.md`. It defines the shared controlled lifecycle for seller, courier and payroll payouts, including immutable instructions, attempts and events; maker-checker separation; verified opaque recipient references; idempotency; timeout/unknown handling; callback/status verification; separate source liabilities and journals; and sandbox/production release gates. This is a design specification, not a deployed transfer engine. No MTN/Airtel sandbox access is available yet, no disbursement API call has been implemented or sent, and live-money remains disabled. CI for the preceding test-fixture repair is still being checked; do not treat the branch as green until the exact latest head succeeds.



## Provider-neutral disbursement engine — initial code foundation

Added the first shared disbursement data layer for seller payouts, courier
earnings and staff payroll:

- `DisbursementInstruction` stores one immutable payable-source snapshot,
  provider, opaque verified-recipient reference, masked display, amount,
  currency, idempotency key and independent maker/checker/submission identities.
- `DisbursementAttempt` records individual provider attempts using a
  SHA-256 request fingerprint and sanitised status only. Ambiguous outcomes
  are represented explicitly and cannot be resubmitted as a fresh attempt.
- `DisbursementEvent` is append-only and accepts only a small allowlist of
  non-secret diagnostic metadata.
- `group_finance/disbursements.py` prepares instructions from existing
  approved seller payout, courier earning and payroll-line records, then
  supports independent Finance approval. Preparation rechecks destination
  verification and snapshots its timestamp.
- Tests cover immutable source snapshots, creator/approver separation,
  irreversible ambiguous-attempt handling, and append-only safe events.

This is not a live transfer integration. It does not call MTN or Airtel,
does not create provider requests, and does not mark seller/courier/payroll
sources paid. No provider credentials, raw account numbers, phone numbers,
PINs, OTPs, tokens or raw provider payloads are stored. The next code stage
is a Finance-protected API/queue plus a separately gated sender and mock
provider tests; MTN/Airtel sandbox access remains a prerequisite for provider
adapters. Production migration, deployment and live-money activation remain
disabled pending explicit Group Owner approval.


### Disbursement engine implementation update — 2026-12-29

The provider-neutral disbursement foundation now has code, not only a design:
- Finance data models and migration for immutable instructions, sanitised
  provider attempts and append-only events.
- Source preparation services for reviewed seller payouts, approved courier
  earnings and approved payroll lines. They snapshot the payable amount,
  currency, provider, masked destination, opaque recipient reference and
  destination verification timestamp.
- Independent Finance approval revalidates the source and recipient snapshot.
  The creator cannot approve; the eventual sender must be independent of both.
- Finance-supervisor API queue and preparation endpoint:
  `/api/admin/group-finance/disbursements/`
- Independent approval endpoint:
  `/api/admin/group-finance/disbursements/{id}/approve/`
- Model/service tests cover snapshot immutability, independent approval,
  changed-recipient blocking, attempt ambiguity and append-only audit events.
- Provider submission is explicitly disabled in the API response. No external
  provider request is made and no source payout/payroll line is marked paid.

Migration review found a naming collision with the existing Finance migration
sequence; the disbursement schema was moved to `0014` after the existing
`0013_courier_payable_posting_map`. A follow-up migration rebuilds the
state-check constraints to match Django's model expression exactly.
CI on commit `aad775b98739e4db0945eb188e4b3678c24f3de0` passed the Django
system check and migration-file check; its full automated test step was still
running at last inspection. The latest code head is
`ad9df416d113a38667a080ba4bb6066e00075bbb`, with a new CI run queued.
Do not mark this feature production-ready until CI passes on the exact latest
head and provider-specific sandbox integrations, callback authentication,
reconciliation and owner approval are complete.


## Research-informed global commerce roadmap — 2026-12-29

- Added `docs/ETG_GLOBAL_COMMERCE_TRENDS_AND_FEATURE_ROADMAP.md` with research-informed requirements for AI-assisted shopping, social/live commerce, verified reviews, unified inventory and orders, local/cross-border payments, sustainable/circular commerce, merchant tools, global discovery and adoption measurement.
- Incorporated the new requirements into `docs/ETG_GLOBAL_PRODUCT_VISION_AND_ROADMAP.md` and `docs/ETG_FULL_SYSTEM_COMPLETION_REQUIREMENTS.md`.
- Research references include DHL 2026 E-Commerce Trends, NIQ 2026 Commerce Revolution, Worldpay/Global Payments 2026, Shopify 2026 social commerce and Salesforce 2026 commerce trends.
- Priority order is core trust/commerce/finance/delivery/low-data readiness first; Uganda discovery and merchant growth next; regional/cross-border and live commerce after operational readiness; advanced agent-commerce and AR/3D last.
- This is a documented requirements expansion, not an implementation claim. The new features remain planned until code, tests, security/privacy review, exact-commit CI and any external provider/market approvals are complete.
- Existing ETG and Enock Shopping login arrangements remain unchanged. AI purchase confirmation, Finance maker/checker controls, no-real-money-without-approval, and no production changes remain mandatory.


## ETG dashboard — Group Command Centre enhancement (2026-12-29)

- Added a staff-only **Group Command Centre** section to `storefront/templates/storefront/etg_dashboard.html`.
- It links to existing Business OS, Strategic Objectives, People & HR, Finance Control, Finance Operations, Logistics Operations and Marketing & Growth workspaces.
- Product Governance is shown only to superusers; System Health & Quality is shown only when the existing `can_view_health_centre` permission context allows it.
- The section is hidden from non-staff visitors and does not change authentication, credentials, login routes, user models or Enock Shopping's separate workspace/login experience.
- Kept the original ETG dashboard structure and product tiles, including the Enock Shopping entry. Changed the stale fixed division count label to a neutral products/divisions/initiatives label because the tile count is not the same as the canonical product registry.
- Responsive layout added for desktop/tablet/mobile.
- Commit: `539805be3ce8703b6783cdfc4ebd252b946508d3`.
- CI run for this exact commit: queued at last check (run 52411604864); do not claim tests passed until it completes.
- No production deployment, migration or payment activation performed.


## Backend integration work — dashboard and Business OS security (2026-12-29)

- Audited the ETG dashboard routes and backend modules. The project already has Django-backed modules for users, seller/catalogue, orders, payments, commissions, shipping, notifications, messaging, support, education, digital services, advertising, integrations, AI assistant and group finance. Existing API routes are registered in `config/urls.py`; the existence of an API is not proof that every end-to-end workflow is complete.
- Confirmed the dashboard's executive indicators are server-rendered from database queries, including paid sales grouped by currency, paid-order customers, active delivery partners, verified sellers, unread messages/notifications and published announcements. Seller wallet balances are scoped to the signed-in verified seller. No combined multi-currency total is calculated.
- Identified a Business OS data-scope issue: the read-only Business OS overview was staff-only while showing finance registers and group-wide commission/refund totals to every staff member.
- Restricted finance registers, operational finance queues, commission snapshots and refund aggregates to staff with Finance division viewer access or higher (or existing Group Owner/global administrator authority). Unscoped staff still see the non-financial division/access-group overview. Restricted queries are not evaluated for unscoped staff.
- Updated the Business OS page copy to describe the access boundary and corrected its stale company branding to ELEVATE TECHNOLOGIES GROUP.
- Added tests for staff without Finance scope and staff with Finance viewer scope; existing Business OS visibility test now assigns the required Finance viewer group.
- Commits: `d07d02061d204c280d57c0f0d1c1b1fda928c187`, `e0b2808753e0f93b40f91834a0f9efcea00c4328`, `e61985cb4cd86d4fd3e8afa542adbc627d609ea3`.
- CI for these commits was still running at last inspection; do not mark tests passed until the latest branch-head workflow completes successfully.
- No production database changes, migrations, deployments, provider calls or money movement were performed.


### HR invitation authority hardening — 2026-12-29

- Tightened the existing ETG invitation service so HR administrators can issue only staff/viewer invitations, not division supervisor or division owner access.
- HR administrators may revoke only pending staff/viewer invitations they personally issued. The Group Owner retains authority to issue/revoke all valid division invitation levels.
- Invitation acceptance remains bound to the authenticated, active, email-verified user whose email matches the invitation; it grants only the single invited division group and does not change the marketplace customer/seller role.
- Added automated service tests for HR role ceilings and invitation-revocation ownership.
- Commits: `bb754a1023ff941d70e731cd1d35d4436ea365fd`, `f94c57062e806f63d8eb3cff5ef4672d870832fc`.
- This is a security hardening step, not a complete appointment/delegation workflow. Formal product-owner and division-director appointments, scoped approval requests, append-only appointment records and broader HR case management remain outstanding.
- CI for the exact latest commit must pass before this change is treated as verified. No deployment, production migration or real-money action was performed.


### Remaining backend integration programme

1. Build a complete route-to-service-to-model-to-permission map for every dashboard card and division, then add automated route/authorization coverage.
2. Replace display-only staff consoles with data-backed queues and safe, audited actions; enforce division scopes at both page and API layers.
3. Finish the HR appointment/delegation and staff lifecycle workflow, while retaining Group Owner final authority.
4. Complete finance accounting, payroll statutory rules, reconciliations and provider-specific sandbox disbursement adapters only after provider onboarding and owner approval.
5. Complete Enock Shopping order creation, inventory reservation, authenticated payment, delivery, refund and settlement lifecycle end to end.
6. Implement the planned ETG product backends in priority order; keep unavailable products labelled planned rather than linking them to fake or empty functionality.
7. Add integration tests, failure/retry/idempotency tests, browser/device tests, observability, backup/restore proof and launch gates for each module.


## User directory API privacy boundary — 2026-12-29

- Restricted the generic authenticated user API so ordinary staff, sellers and customers can list/read only their own account record.
- Delegated HR can list staff accounts for recruitment/people administration, but cannot browse marketplace customer or seller accounts through this endpoint.
- The Group Owner and existing global ETG administrator group retain full user-directory visibility.
- Added update-time authorization so HR cannot change another staff member's account email, phone, username or preferences through the generic profile endpoint. Another account can be edited only by the Group Owner or global administrator; each user can still update their own permitted profile fields.
- The API serializer continues to keep marketplace role and contact-verification flags read-only. Public registration remains customer-only; staff invitations remain the separate controlled onboarding path.
- Added automated coverage for ordinary staff directory isolation, HR staff-only listing and Group Owner visibility.
- Commits: `1c7b1c1b392cf5abc0f4decb26ff0cfc85972d29`, `1517dd90e7c134e4db2aa030313789c17cdc33c7`, `faabb89e45bf707cb4ccea44130b0de152faba53`.
- The latest exact-head CI run is queued/in progress and must pass before this security change is treated as verified. An earlier run on an older head failed in pre-existing disbursement test fixtures and one Business OS test; those results are not evidence about the latest head.
- No login routes, passwords, credentials, customer/seller roles, marketplace records, production database, deployment or payment behaviour were changed.


## ETG appointment audit foundation — 2026-12-30

- Added `ETGAccessControlEvent`, a dedicated append-only record for Group Owner HR administrator appointments/removals and division-role grants/revocations.
- Added transactional access services that enforce active Group Owner authority, validate active non-owner staff targets, record the before/after access decision and avoid duplicate audit rows when a requested role is already in the requested state.
- Routed the access-control centre's HR appointment and division access actions through those services. Existing invitation acceptance and HR invitation ceilings remain unchanged.
- Added read-only Django admin visibility for the access audit history and automated tests for owner-only changes, superuser protection, idempotent requests and immutable events.
- Added migration `users.0011_etg_access_control_events`. It has not been applied to any production database.
- Commits: `c7f05d1015f370c20d55173fa88867e727a62eea`, `74e9d11749b9589b0133d7e8441b0d58b8db10aa`, `293e01561c9cc8ef16103a6d7997a04ca4506f05`, `62ced68b5f5f09700a4f901447ce70a196fa5fd7`, `9fd81806c88f1215fe0c1c38d159cd0e827f8884`, `c629b43e12594e195b02ca5af72f27b0070c805d`.
- CI for the exact latest branch head must pass before the new audit workflow is treated as verified. The migration remains unapplied and requires the established backup/rehearsal/approval process before any production use.
- Remaining: formal Product Owner/Division Director appointment records and scoped approval requests, staff offboarding audit integration, complete route/API authorization matrix, and browser verification of the access-control UI.


## Product-owner appointment workflow — 2026-12-30

- Added users.ETGProductOwnerAppointment with one active appointment per product, protected staff references, appointment time, revocation time/actor and a retained historical record.
- Added Group Owner-only appointment and revocation services. Only active, non-superuser ETG staff can be appointed; product slugs must exist in the central ETG product registry.
- Replacing an owner revokes the prior appointment and records both revocation and new appointment in ETGAccessControlEvent. Repeating the same appointment is idempotent.
- Connected the Group Owner product-governance page to appointment, replacement and revocation controls. The page remains inaccessible to ordinary staff and customers.
- Appointment does not automatically grant division permissions, payroll eligibility or launch approval. Those remain separate governed decisions.
- Added read-only Django admin visibility and tests for owner-only access, eligibility, invalid products, replacement, idempotency and audit history.
- Migration: users.0012_etg_product_owner_appointments. Not applied to production.
- Verification status: awaiting CI on the latest branch commit; do not treat this as passed until the full workflow succeeds.


## Division-scoped staff workspace and logistics API hardening — 2026-12-30

- ETG Finance and Logistics staff pages now require explicit division-level access rather than relying only on the generic Django staff flag: Financial Control and ledger reconciliation require Finance viewer; refund reconciliation requires Finance supervisor; fulfilment requires Logistics viewer; returns/refunds requires Shopping supervisor.
- Updated the Finance workspace tests to assign the explicit Finance viewer role.
- Shipment operations now use Logistics division roles for shipment-wide access, QR/OTP challenge issue and confirmation, verification history, operations summary, dispatch board, shipment transitions, exception review/resolution and location updates. Read-only functions require Logistics viewer; operational decisions require Logistics supervisor.
- The shipment verification console now requires Logistics supervisor access. The existing QR + shipment-specific OTP verification flow is preserved; it remains separate from payment confirmation and does not itself trigger seller/courier payout.
- Staff without Logistics viewer scope no longer receive group-wide shipment lists. Staff without Shopping viewer scope do not receive group-wide return or seller-fulfilment lists.
- Added an automated regression test that an unscoped staff account cannot read group shipments or the Logistics operations summary. The test is pagination-independent.
- Commits: `9984b6252a7f69eb31d564ac12ec4debf1aff9f5`, `972225ea39437337e0e3529f18bc3e81b2bf74d8`, `71ebf408656a528591d0d08e83fd07953b30557d`, `fe7a799de5af01feeb97e7da4b7916beb73db747`, `62a069124fdb8f06daeb61b45ca4f541ccd94b64`.
- Verification: GitHub Actions for the preceding branch head were still running when these later changes were committed; no successful CI result is yet confirmed for this exact head. Do not treat this work as fully tested until the latest push and pull-request workflows pass.
- Scope remains partial: a full route-to-service-to-model permission audit, all endpoint tests, browser/device QA, and independent review of finance/HR/shipping workflows are still required. No production deployment, migration, live provider integration or real-money transfer was performed.


### Additional Shopping return-control authorization

- Replaced generic Django administrator checks on return review, collection and inspection API actions with an explicit ETG Shopping supervisor permission.
- Added a regression test proving an unscoped staff account cannot approve a customer return.
- Updated the return workflow fixture to grant the explicit Shopping supervisor role to its authorised reviewer.
- Commits: `e0b88c3287aee5565e03b6cbb231bc048663f44b`, `08c3ba47400ec9353f81800f92cf417806ad6edb`, `f9e5189783bbe93e73b05bd015df4ecf24146c57`.
- CI for this latest work is queued; it is not yet verified as passing.



## AI-first Agent Gateway — 2026-12-30

- Added a first read-only ETG Agent Gateway slice in ai_assistant.
- Added authenticated capability discovery at GET /ai/api/agent/capabilities/ and authenticated capability invocation at POST /ai/api/agent/invoke/.
- The only enabled capability is marketplace.catalogue.search. It returns limited public catalogue fields from active ETG-owned and verified-seller listings.
- Added tests for authentication, capability discovery, unknown-action rejection, malformed/short requests and public-data response boundaries.
- Added docs/ETG_AI_FIRST_AGENT_GATEWAY.md with the AI-first architecture, release gates and staged integration plan.
- No order creation, payment, payout, refund approval, account changes, private business data access or external AI provider call is enabled through this gateway.
- Existing login arrangements and product-specific permission boundaries are preserved. The gateway is a starting point, not a complete multi-product AI agent.
- CI baseline warning: GitHub Actions for prior commit 1e1ea284930b92ea1f4b0900de91dc8bdd2fe032 failed. The run executed 1,003 tests and reported 25 failures and 2 errors, mainly because older Shipping/Business OS fixtures still assume generic is_staff access after division-scoped permissions were tightened. These failures must be repaired without weakening the new access controls. The new gateway commit must not be treated as CI-verified until its own workflows pass.
- No production deployment, production migration, provider activation or real-money operation was performed.


## AI-first readiness continuation — 2026-12-30

- The ETG Service Hub now links to the existing authenticated AI Assistant workspace at /ai/ and accurately labels it as a limited foundation. Existing authentication and product workspaces remain unchanged.
- Agent invocation now rejects request bodies over 4 KB, malformed/non-object JSON, extra fields and non-text search queries before capability execution.
- Added regression tests for the strict request boundaries and for the AI Assistant service-hub link.
- This is future-readiness preparation, not a claim that ETG has a complete autonomous agent, voice assistant, generated-media platform or device operating system. Only the read-only public catalogue search capability is enabled.
- Rate limiting, durable gateway audit/correlation, external agent protocol interoperability, provider integration and broader product capabilities remain future engineering and release gates.
- Latest branch CI remains pending; do not mark this stage fully verified until the exact latest commit's workflows pass.


## ETG Agent Gateway audit foundation — 2026-12-30

- Added AgentGatewayAuditEvent and migration ai_assistant.0003_agentgatewayauditevent.
- Gateway discovery and invocation responses now carry X-ETG-Request-ID correlation headers.
- Minimal audit metadata records actor, action category, success/rejected outcome, HTTP status, result count and timestamp. Search text and raw request bodies are deliberately excluded.
- Gateway audit events are read-only in Django admin and reject ordinary model-level updates/deletes. This is application-level protection, not cryptographic or database-owner-proof immutability.
- Added tests for audit creation, correlation IDs, rejected action evidence, result counts and model-level append-only behaviour.
- No production migration has been run. The new migration must be reviewed and applied only in an isolated development database until the established production backup/rehearsal and approval gates are satisfied.
- Shared-cache rate limiting, concurrency-safe abuse controls, external protocol interoperability and provider integration remain future work.


## Product interoperability contract — 2026-12-30

- Added docs/ETG_PRODUCT_INTEGRATION_CONTRACT.md as the shared contract for future ETG product-to-product and external integrations.
- Defines product ownership of data and state, server-side role/division/object authorization, least-data responses, versioning, correlation IDs, idempotency, transaction/concurrency controls, human confirmation, privacy/consent, safe retries and low-bandwidth support.
- Explicitly states that the current Agent Gateway remains limited to read-only public catalogue search; the contract does not activate order, payment, payout, refund or staff capabilities.
- This is an architecture and acceptance contract, not proof that all existing product APIs already conform. Existing endpoints require a separate route-to-service audit and compatibility tests before any claim of full interoperability.
- No production deployment, migration execution, external provider activation or real-money operation was performed.


## Shared ETG product integration registry (2026-12-30)

- Added `integrations/product_registry.py`, reusing `storefront.etg_products.ETG_PRODUCTS` as the source of product identity and maturity.
- Added an explicit capability allowlist. Only the existing read-only `marketplace.catalogue.search` Agent Gateway capability is registered; unimplemented products show no callable capabilities.
- Updated `ai_assistant/agent_gateway.py` to consume the shared capability registry instead of maintaining a separate list.
- Added registry tests for unique product entries, capability ownership, empty capability lists for unimplemented APIs and defensive copies.
- This is an internal source-of-truth foundation, not a public developer portal, API key issuer, webhook manager or proof that every ETG product is integrated.
- Validation must be confirmed by GitHub Actions on the exact branch head before this work is treated as passing.


## Group Owner integration registry dashboard (2026-12-30)

- Added `/business-os/integration-registry/`, a read-only Group Owner page combining all 15 ETG products, active product-owner appointments and explicitly registered capabilities.
- Added owner-only dashboard shortcut. Existing ETG and Enock Shopping login flows were not changed.
- Added access and read-only behavior tests for anonymous, ordinary staff and Group Owner users.
- The page does not issue API credentials, change permissions, enable providers or approve production integrations. Only the read-only public catalogue search is currently registered as callable.
- Exact-commit CI must pass before this work is treated as verified.

## Integration request and approval controls — 2026-12-30

- Added `docs/ETG_INTEGRATION_REQUEST_AND_APPROVAL_WORKFLOW.md` defining product-owner submission, technical/security and finance/compliance review, Group Owner final approval, separation of duties, auditable state transitions and release acceptance.
- Explicitly separated governance approval from technical activation: approval cannot add callable capabilities, enable provider connections, issue credentials or execute external actions.
- The callable allowlist remains unchanged: only read-only public Enock Shopping catalogue search is registered.
- This is a governance specification, not yet a persisted request/approval application workflow. A database-backed workflow, role-enforced screens/APIs, append-only transition events and automated tests remain implementation work.
- No migration, production deployment, provider activation or real-money operation was performed.


## Integration request validation foundation — 2026-12-30

- Added `integrations/request_policy.py` to validate proposed integration metadata against the registered ETG product catalogue, bounded field sizes, capability naming, supported data classifications, scope identifiers and known risk flags.
- The policy rejects unknown fields, duplicate scopes, invalid products and non-HTTPS documentation references. Documentation URLs are references only and are never fetched. It does not accept secret-bearing fields.
- Sensitive risk flags derive required security and finance/compliance review indicators. Validation never authorises activation; `activation_allowed` remains false and the callable capability allowlist is unchanged.
- Added `integrations/test_request_policy.py` with eight policy tests. These tests are committed but have not yet been run in the user's Codespace or confirmed by completed GitHub Actions.
- This remains a validation foundation, not the database-backed request/approval workflow. Persistent requests, reviewer assignments, append-only transition events and Group Owner approval screens/APIs remain outstanding.


## Database-backed integration governance foundation — 2026-12-30

- Added `IntegrationRequest` and `IntegrationRequestEvent` models in `integrations/request_models.py`, registered through `integrations/models.py`, with migration `integrations.0020_integration_request_workflow`.
- Added transactional request services. Active appointed product owners (or Group Owner) may submit validated proposals. Only the Group Owner may progress requests through review and final governance decisions. Request creators cannot be assigned as their own reviewer; decision reasons are required for approval, rejection and changes requested.
- Added read-only Django admin registration and eight workflow tests for submission eligibility, customer/staff denial, owner decisions, separation of duties and append-only event behavior.
- Governance approval does not activate capabilities, enable provider connections or execute external operations. The existing callable allowlist remains unchanged.
- No user-facing request/review pages or API endpoints are connected yet. Delegated security/finance review queues are not implemented. Exact-commit CI, migration checks and browser QA remain outstanding.


## Integration request workspace UI — 2026-12-30

- Added `/business-os/integration-requests/` with product-owner submission and Group Owner review queue. Product owners are limited to appointed products and their own submitted requests; Group Owner can see all products and requests.
- Added request form for scopes, risk flags, data classification, data fields, authentication, audit, failure behaviour and test evidence. The registry now links to the workspace.
- Added view tests for login protection, customer denial, product-owner submission and Group Owner access. These tests and migrations are committed but exact-commit CI is still pending; do not mark as passed until GitHub reports success.
- Delegated reviewer workflow and separate security/Finance attestations remain outstanding; Group Owner currently controls transitions and reviewer assignment. Approval does not activate capabilities.

- Added a direct Integration Requests shortcut to the ETG staff sidebar and Group Command Centre so staff can reach the workspace from the dashboard. Access and data visibility remain enforced by the server-side view and request services.


## Independent integration reviews — 2026-12-30

- Added specialist review records and assignment/submission services for Cybersecurity and Finance/compliance. Assignments require the relevant division supervisor scope and cannot be assigned to the request creator.
- Assigned reviewers can record findings only while their staff account and division supervisor access remain active. Review decisions are included in the request event history.
- Final Group Owner approval is now blocked until all policy-required specialist reviews are approved. Integration approval remains governance-only and does not activate APIs or provider connections.
- Added tests for Finance review gating, unqualified reviewer rejection and reviewer identity checks. Exact-commit CI and migration checks remain pending; no claim of test success is made yet.

- Specialist reviews can be reassigned for a new review cycle after changes are requested; prior findings remain in the append-only request event history.


## Integration release readiness gate — 2026-12-30

- Added migration `integrations.0022_integration_release_gate`, release assessment model and append-only event history.
- Added pre-staging checklist covering sandbox, contract tests, secret management, callback auth, replay protection, least privilege, privacy, monitoring, rollback and reconciliation.
- Appointed product owners can submit evidence; only Group Owner can mark isolated staging readiness after every check and required specialist reviews pass. This does not activate production integrations or perform provider actions.
- Connected the checklist to the integration workspace and added service-level tests. Exact-commit CI remains pending; no test success is claimed until verified.


## Integration health monitoring — 2026-12-30

- Added health status, last-check timestamp, bounded error code and consecutive failure counter to provider connections.
- Added append-only health event history, adapter/manual source distinction, safe error-code allowlist and three-failure escalation to Needs attention. Success resets the counter.
- Restricted provider connection management to Group Owner and displayed health observations in the management workspace.
- Added tests for escalation, reset, manual-check access, error-code safety, event immutability and owner-only connection management. Provider adapters, scheduled probes and notification delivery remain future work.


## System-wide readiness audit — 2026-12-30

- Added `docs/ETG_SYSTEM_WIDE_AUDIT_2026-12-30.md` with a release-readiness assessment, exact CI baseline, grouped failures, external dependencies and ordered next steps.
- The audit baseline `04e807b65748e0ee4c8e4b3deb5c1710abba1f71` passed Django system checks and migration-file consistency, but its automated suite ran 1,056 tests with 28 failures and 3 errors. This is a failed release gate.
- Identified and corrected escaped quote syntax in the integration health management template in commit `e6fa3ccde4dde5d7e8d46e4bc47027ee4861f574`. The correction requires a fresh exact-head CI run.
- Many other failures arise because older tests still assume generic staff access while the current system correctly requires explicit division scopes or Group Owner authority. Update fixtures to use least-privilege roles; do not weaken production authorization. Recheck shipment scoping, QR/OTP, fulfilment state transitions, scanner access and delivery exception response tests after role fixtures are corrected.
- Production database recovery, provider sandbox access, live disbursement, GPS routing configuration, complete browser/mobile QA and deployment approval remain release blockers. No production operation was performed.


## Additional release-safety regression coverage — 2026-12-30

- Added a regression test proving Group Owner cannot manually set an integration connection to CONNECTED; only successful provider verification may activate it.
- Added a recovery test proving a successful health observation does not automatically reconnect an integration after the failure threshold; explicit provider verification remains required.
- Updated the system-wide audit report with these safeguards.
- Latest changes are committed on `solid-invention`; GitHub Actions remains queued/in progress and the exact latest head has not yet passed. No provider adapters or production activation were introduced.

## Public customer registration hardening (2026-12-30)

- The public customer registration API now validates email format and length, validates passwords with the configured Django password validators, rejects non-text field values, and normalizes email addresses to lowercase.
- Registration always creates a CUSTOMER account; client-supplied role, staff and superuser fields cannot grant elevated access.
- The create operation is transactional and catches unique-email race conflicts so concurrent duplicate registrations return a controlled client error.
- Added regression tests for valid registration/login, malformed email, weak password, case-insensitive duplicate email, non-text input and attempted privilege escalation.
- This hardening does not yet provide verified-email activation, SMS delivery, production abuse/rate-limit controls or end-to-end browser testing. Those remain release requirements.

## Seller directory trust boundary (2026-12-30)

- Public seller-directory API responses now include only verified seller profiles. Pending and suspended seller profiles are not exposed through public list or detail lookups.
- A seller can still view their own pending profile, and authorised Shopping viewers or the Group Owner can access the wider directory for review.
- Added regression tests for anonymous listing, pending-profile detail denial, seller self-access and authorised Shopping review.
- This change does not approve sellers automatically. Seller verification remains an explicit ETG review decision, and seller-owned product creation/publication permissions require separate end-to-end audit.


## Verified seller catalogue write boundary (2026-12-30)
- `catalog/permissions.py` now requires an outside seller to have a verified `SellerProfile` before creating or editing catalogue listings. Pending and suspended sellers remain unable to write; existing read-only catalogue access is unchanged.
- ETG staff still require explicit Shopping staff division access for catalogue writes.
- New tests in `catalog/test_verified_seller_catalogue_gate.py` cover pending/suspended denial, verified seller draft submission, and cross-seller edit isolation.
- Seller-submitted products remain drafts; this change does not grant sellers publication or activation authority. Product activation and commission-agreement enforcement remain separate staff/governance controls to audit.
- No production deployment, migration, payment activation or money movement was performed. CI must pass on the latest branch head before this change is considered verified.


## Seller commission agreement and product publication controls (2026-12-30)
- Seller profile administration is now scoped: Shopping viewers can view, Shopping supervisors can manage seller profiles, and only the Group Owner can delete profiles.
- Commission agreement rate/reference/approval fields are editable only by the Group Owner. Approval/revocation actions are visible and executable only by the Group Owner; approval requires a recorded agreement reference. Each approval/revocation writes a Django admin change-log entry. Shopping supervisors cannot bypass this through the seller profile form.
- Product administration is now scoped to Shopping roles. A seller-owned product can be saved as ACTIVE only when its seller is verified and the Group Owner-approved commission agreement has a non-empty reference. Platform-owned products are not subject to seller commission agreement checks.
- Seller product creation through the API remains draft-only; seller-controlled status, commission rate and agreement fields remain read-only. Seller verification is required for seller catalogue writes.
- Added regression tests in `catalog/test_seller_publication_admin_gate.py` for Group Owner-only agreement actions and the two publication gates.
- This is an admin publication safeguard and test coverage; independent legal/document verification of uploaded agreement evidence and a dedicated product review workflow remain future work. No production deployment, migration, provider activation or money movement was performed. CI must pass on the current branch head before these changes are considered verified.


## Seller verification and suspension authority (2026-12-30)
- Seller status remains read-only in the public seller API; applicants cannot self-verify or self-reinstate.
- Seller status is now read-only for Shopping supervisors in Django admin. Only the Group Owner can verify, suspend or reinstate a seller.
- Group Owner status changes create a Django admin change-log entry recording the previous and new status. This is an application audit trail, not a tamper-proof external ledger.
- Added `sellers/test_status_governance.py` covering supervisor read-only access, Group Owner verification and audit logging, and attempted non-owner bypass.
- Current lifecycle remains intentionally conservative: sellers can submit a profile and see their status, while verification/suspension/reinstatement is Group Owner-controlled. A structured seller evidence checklist, documented reason/appeal workflow, independent reviewer assignment and seller-facing decision notices remain to be built.
- No production deployment, migration or payment activation was performed. Latest branch CI must pass before this work is considered verified.


## Seller verification evidence and appeals workflow (2026-12-30)
- Added `SellerVerificationEvent` to preserve seller verification/suspension decision history, reviewer, reason, four checklist flags and a non-sensitive evidence reference. Event records reject ordinary updates/deletes at model level.
- Added Group Owner-only `verify-seller` API action. Verification requires identity, business, contact and location checks, a written reason and evidence reference.
- Added Group Owner-only `suspend-seller` API action. Suspension requires a verified seller, written reason and evidence reference.
- Added seller-owned `submit-appeal` and `appeals` endpoints. A seller can have only one open appeal at a time. Appeal records are protected from deletion.
- Added Group Owner-only `review-appeal` action with required written findings. Reinstatement changes the seller to verified; each appeal state change is preserved in append-only `SellerAppealEvent` records.
- Seller verification and appeal history is available to authorised Shopping viewers in read-only Django admin. Group Owner bypass is explicit in the seller object permission class.
- Added migration `sellers.0010_seller_verification_and_appeals` and API tests for verification checklist enforcement, suspension, appeal privacy, single-open-appeal constraint and reinstatement.
- Important limitation: evidence references point to externally managed evidence; this change does not upload, scan or retain identity documents. Seller notifications are not yet connected. The model-level append-only protections are not cryptographic tamper-proofing.
- No production migration, deployment or payment activation was performed. Run migration checks and the full automated suite in isolated development/CI before any release.


## Seller application status and appeal history page (2026-12-30)

- Added authenticated seller-only page at `/seller-center/status/`.
- A seller can review their own current verification state, recorded seller verification/suspension decisions, the four verification checklist results and appeal history.
- Suspended sellers can submit an appeal from the page; appeal and initial appeal event are created atomically, and the one-open-appeal database constraint remains enforced.
- Sellers with an open appeal see its current status and event history instead of a second submission form.
- Verified sellers receive a link back to Seller Centre; the existing verified-only Seller Centre and listing/order permissions are unchanged.
- Added a link from the Seller Centre dashboard to account status and appeals.
- Added page tests for login protection, own-account status/history, appeal submission and audit event, and verified seller access.
- This page does not upload evidence files or send email/SMS notifications. Evidence is a reference string only; notification delivery still requires configured and tested providers.
- GitHub Actions for the latest branch changes is queued/in progress; no passing result has yet been verified. No production migration, deployment or real-money activation was performed.


## Seller account notifications (2026-12-30)

- Seller verification, suspension and appeal decisions now create private in-app account notifications for the affected seller using the existing notification service.
- Seller status page shows the seller's own account notifications, newest first, alongside verification and appeal history.
- API and page tests assert notification creation and seller-only visibility.
- Notifications are in-app only. Email/SMS/push delivery is not claimed and still requires provider configuration, consent, delivery retries and operational monitoring.
- Notification creation occurs within the same transaction as the seller status/appeal decision so a decision is not committed without its corresponding in-app notice.

- Appeal reinstatement now requires a fresh four-part verification checklist and a new evidence reference; it creates a corresponding SellerVerificationEvent so the seller's verified status is never restored without a matching verification audit record. The API test covers this requirement.
- No provider credentials, external messages, production migrations or deployments were used.



## Seller review centre — 2026-12-30

- Added the ETG staff seller review workspace at `/business-os/seller-reviews/`.
- Shopping division viewers can inspect pending applications and suspended seller account queues.
- Private appeal narratives and evidence references are visible only to the Group Owner; the page does not expose them to ordinary Shopping viewers.
- The workspace is deliberately read-only. Seller verification, suspension, appeal decisions and reinstatement remain on the existing Group Owner-only API actions, which require written reasons and evidence. Reinstatement additionally requires fresh identity, business, contact and location checks.
- Added access-boundary tests for Shopping viewer, Group Owner, unscoped staff and customer access, plus a test confirming the review page does not mutate seller or appeal state.
- This is a staff review queue, not a complete case-management system: evidence files are not uploaded or scanned, and the page does not itself submit decisions. Email/SMS/push delivery remains unconfigured.
- CI must pass on the exact current branch head before this work is treated as verified. No production deployment, production migration or real-money action was performed.


### Seller review queue usability and scale hardening — 2026-12-30

- Added bounded seller/store search (maximum 100 characters) across pending and suspended seller queues; Group Owner search also covers open appeals.
- Added independent pagination (25 records per page) for pending applications, suspended accounts and Group Owner appeal queue to avoid unbounded staff-page result rendering as the marketplace grows.
- Added tests for search filtering and input-length bounding.
- Review centre remains read-only. It does not itself verify, suspend or reinstate sellers; the audited Group Owner API workflow remains the decision authority.
- Latest CI must verify the current branch head before this work is considered tested.


## Private seller case files — 2026-12-30

- Added a Group Owner-only seller case detail page at `/business-os/seller-reviews/<seller_id>/`.
- The case file brings together the seller profile, complete verification/suspension decision history, four-part verification checklist, evidence reference, appeal narratives, reviewer/decision notes and append-only appeal timeline.
- The Seller Review Centre now links to the private case file from seller and appeal rows. Shopping viewers continue to see only the permitted summary queues; the case detail page returns 403 unless the actor is the Group Owner.
- The case file is read-only. Existing audited seller verification, suspension and appeal APIs remain the only decision path. No new permission to approve, suspend or reinstate was introduced.
- Added access and timeline tests in `storefront/test_staff_seller_case_detail.py`.
- Evidence references remain pointers only; no identity-document upload, malware scanning or secure evidence vault is implemented. Exact-head CI must pass before this change is treated as verified.

- Follow-up hardening: private case detail is explicitly protected by login and staff decorators and accepts GET only; non-Group-Owner case links are hidden in the suspended queue. Added tests for anonymous login redirect and POST rejection without changing seller or appeal state.
- Privacy follow-up: the Shopping viewer queue now displays only the latest verification status/date, not internal verification reasons. A regression test confirms internal notes stay out of the viewer queue; the Group Owner-only case file retains the full decision record.
- Seller review read-only enforcement: both the review centre and private case detail now explicitly accept GET requests only. Tests assert POST requests return 405 without changing seller or appeal state, and Shopping viewers do not receive private case-file links.


## Assigned seller case investigations — 2026-12-30

- Added SellerCaseReview and SellerCaseReviewEvent with migration sellers.0011_seller_case_reviews.
- Only the Group Owner can assign or reassign a case. The selected investigator must be an active ETG staff member with explicit Shopping supervisor access and cannot be the seller whose case is under review.
- Assigned supervisors can access only cases currently assigned to their own account. They can submit bounded written findings and one of four recommendations to the Group Owner.
- Investigators cannot verify, suspend or reinstate sellers, cannot change seller status, and cannot access the Group Owner's private case file or other sellers' appeal narratives through the investigator workspace.
- Reassignment clears the current working submission but retains prior assignment/submission events in the append-only application audit history.
- The Group Owner's private case file now provides assignment controls and the complete investigation activity timeline. Assigned supervisors have a separate queue and case submission page.
- Added service and workspace tests for owner assignment, explicit division scope, self-review denial, assigned-only access, recommendation submission, reassignment history and seller-status isolation.
- This is an application-level audit trail, not cryptographic tamper-proof storage. Evidence upload/vault, malware scanning, external reviewer notifications and independent security review remain outstanding. The recommendation is advisory only; final decisions remain in the existing Group Owner workflow.
- No production migration, deployment, provider activation or money movement was performed. Exact-head CI and migration checks must pass before this work is considered verified.

- Follow-up audit hardening: each submitted investigation report now snapshots its full findings and recommendation into an append-only event record, so a later reassignment does not erase the earlier investigation report. Migration sellers.0012_seller_case_review_snapshots adds these snapshots; the Group Owner case file displays the retained history. Investigator eligibility requires an explicit Shopping supervisor/owner division group rather than relying on broad global-admin inheritance.

- Seller case notification follow-up: assignment/reassignment now creates an in-app notification for the investigator; report submission notifies the Group Owner. Notifications contain no appeal narrative, evidence reference or sensitive investigation content. Added tests for notification creation and invalid seller-case assignment. External email/SMS/push delivery remains unconfigured.

- Investigation workflow follow-up: assigning/reassigning a case now creates private in-app notifications for the incoming investigator and, on reassignment, the previous investigator. Submitting findings notifies active Group Owner accounts. Authorised Shopping supervisors also receive a dashboard shortcut to their own assigned investigation queue; staff without the explicit division scope do not see it. Email/SMS/push delivery is not configured.

- Navigation follow-up: ETG dashboard now exposes “My Seller Investigations” only to active staff holding explicit Shopping supervisor/owner division scope (excluding Group Owner, who uses the private case file). Added a dashboard visibility regression test for eligible and unscoped staff.

- Investigation assignment validation now limits this queue to pending applications and suspended seller cases; already verified sellers cannot be assigned as application investigations. Missing seller IDs return a controlled validation error rather than an unhandled lookup failure. Regression coverage added.

- Investigation audit administration: the current investigation assignment and report records, plus their historical events and report snapshots, are now registered in Django admin as read-only and Group Owner-only. Shopping supervisors cannot use the admin to inspect private investigation narratives or modify case records.


## Private seller appeal evidence — 2026-12-30

- Extended the existing general-media quarantine category list with `seller_evidence`; seller evidence remains separate from public advertising/product media and the trade-evidence queue.
- Added bounded PDF/JPEG/PNG/WebP intake (default 10 MiB via `ETG_SELLER_EVIDENCE_MAX_BYTES`), signature-based content detection, generated private quarantine keys, SHA-256 and byte-count metadata. Original filenames are not stored.
- Added SellerCaseEvidence, SellerCaseEvidenceEvent and SellerCaseEvidenceAccessEvent records with application-level append-only event protection and seller/appeal/asset ownership checks.
- Sellers can attach files to their own submitted/in-review appeal. Uploads fail closed while private media storage is disabled or unavailable.
- The existing general-media ClamAV worker scans queued seller evidence. Only clean-scanned assets can be retrieved, and retrieval rechecks private bucket controls, object size, checksum and detected content type.
- Authenticated retrieval is limited to the seller, Group Owner or currently assigned Shopping investigator. Files stream as private attachments with no-store/nosniff headers; no public or signed URL is generated. Every successful access is audited.
- Added evidence visibility in the seller account status page, Group Owner private case file and assigned investigator workspace, plus tests for PDF quarantine, oversized/invalid signature rejection, seller ownership, clean-scan gate, access audit and investigator access.
- Migrations: `integrations.0014_seller_evidence_media_type` and `sellers.0013_seller_case_evidence`.
- Feature remains disabled until private S3-compatible storage and ClamAV worker are configured and verified. No bucket, scanner, production environment or feature switch was changed. Retention/legal-hold policy, real-bucket tests, malware-positive testing, restore testing and independent security review remain outstanding. See `docs/ETG_SELLER_CASE_EVIDENCE_SECURITY.md`.

- Additional safeguards/tests: investigator division scope is rechecked at each download and access to closed-appeal evidence is denied; Seller Centre hides upload controls until both storage and scanning switches are enabled. Added private download response tests for login, attachment/no-store/nosniff headers and POST rejection. See the evidence security document for operational gates.


## Group Owner seller decision centre — 2026-12-30

- Added a separate POST-only Group Owner decision endpoint and forms inside the private seller case file. The existing case-detail route remains GET-only.
- Group Owner can verify pending sellers only after recording a reason, non-sensitive evidence reference and all four identity/business/contact/location checks; can suspend verified sellers with a reason and evidence reference; and can decide submitted/in-review appeals.
- Reinstatement requires a suspended seller, fresh evidence reference and all four verification checks. Seller status, verification history, appeal status and append-only appeal events are updated in a transaction; in-app seller notifications are sent.
- Shopping investigators remain advisory: their reports do not change seller status. Non-owner staff cannot access or submit final decisions.
- Added decision workflow tests for owner-only access, incomplete verification rejection, successful verification/suspension, reinstatement checks, closed appeal protection and POST-only endpoint.
- Follow-up CI audit identified and corrected additional pre-existing test/fixture issues: non-staff seller review requests now return explicit 403; password validators are configured; seller profile privacy tests reflect deliberate 404 hiding; Logistics supervisors can reach only seller collection-point actions; notification assertions use the actual related-case field; paginated seller directory tests read `results`; and anonymous Seller Centre requests now redirect to login.
- CI on the latest branch is still running. No production deployment, migration, provider activation or seller decision has been performed against live accounts.


- Appeal lifecycle hardening: entering “in review” is now recorded as an intermediate state, not a completed review timestamp. Repeating the same in-review transition is rejected with a controlled response rather than attempting an invalid no-op append-only event. Both the Group Owner web workflow and seller API apply the same rule; final outcomes set the review timestamp. Added regression coverage for entering review once, rejecting a repeated transition, and then recording a final outcome.
- Exact-head CI is pending for these follow-up commits. Earlier system checks and migration-file consistency checks passed, but the full suite has not yet been confirmed green.

- Timestamp consistency correction: both Group Owner web decisions and the seller API now leave `reviewed_at` empty while an appeal is merely moved into `in_review`, and set it only for a final outcome. Added API regression coverage for the first transition, duplicate transition rejection, and final outcome timestamp. Exact-head CI is pending; do not treat the change as verified until the full suite completes.

- Seller appeal API hardening follow-up: the API now mirrors the Group Owner web workflow by requiring the seller to still be suspended before reinstatement, and it only sets `reviewed_at` for final outcomes (not the intermediate `in_review` state). Added regression coverage for an invalid reinstatement attempt against a non-suspended seller. Exact-head CI remains required before treating this as verified.


### Customer-facing refund decision audit hardening — 2026-12-30
- Finance refund approval and rejection now both require a customer-visible decision note of 5–1,000 characters. This prevents silent decisions and bounds text exposed in the customer refund record.
- Added regression tests for missing/too-short notes, oversized notes, and ensuring rejected invalid attempts leave the refund pending with no extra event.
- Finance approval still means approved/awaiting external refund; it does not mean the customer has been paid. The separate provider-confirmed reconciliation workflow remains required.
- Exact-head CI is pending; no production migration, deployment, or provider refund was performed.
- Follow-up input hardening: customer-submitted refund reasons are now trimmed, require at least five characters, and are limited to 1,000 characters. Added a regression test confirming oversized reasons are rejected without creating a refund request.


### Finance-scoped refund reconciliation access — 2026-12-30
- The confirmed-refund evidence endpoint now requires explicit ETG Finance supervisor access; generic `is_staff` status alone no longer authorizes recording provider-confirmed refund reversals.
- The refund reconciliation read API now requires explicit Finance viewer access or higher. Finance viewers can inspect the queue but cannot record settlement; Finance supervisors can record confirmed refund evidence.
- Added regression coverage for unscoped staff denial, Finance viewer read-only access, and Finance supervisor settlement access.
- Existing settlement controls remain: approved request linkage, provider reference uniqueness, idempotency key, immutable adjustment, balanced journal reversal, refund event and customer notification in one database transaction. This records evidence of an externally completed refund; it does not call a provider.
- Exact-head CI is queued; this permission change is not yet confirmed by the full suite. No production migration, deployment or money movement was performed.
- Customer update completion: Finance approval and rejection now each generate an in-app notification linked to the refund request and include the bounded written decision note. Approval is explicitly described as awaiting provider refund, not as money already received. Regression tests cover both outcomes. Email, SMS and push delivery are not configured by this change.


### Refund amount integrity at database level — 2026-12-30
- Added database CheckConstraint `orders_refund_amount_positive` so zero and negative refund request amounts are rejected even if a write bypasses the public API serializer.
- Added model validation regression coverage for zero and negative amounts.
- Migration: `orders.0008_refund_amount_positive`, depending on `orders.0007_refundrequest_return_request`.
- Existing customer request validation still enforces positive amount, bounded reason and remaining refundable balance. Finance decision notifications and Finance-scoped reconciliation controls remain in place.
- Migration has been authored but has not been applied to any database. Check exact-head CI and validate the migration on a disposable database before any production planning.


### Customer order refund tracking panel — 2026-12-30
- Added a Buyer Protection refund-history section to the Enock Shopping order detail page.
- It retrieves the authenticated customer's refund-request API list, filters records to the current order ID, and displays request status, requested amount, item, customer reason, Finance decision note, and available refund event history.
- Status messaging distinguishes Finance approval (awaiting provider-confirmed refund) from a provider-confirmed refund recorded in the ledger.
- Output values are HTML-escaped before rendering. The panel is read-only; customer refund creation and Finance decisions continue through their existing permission-checked APIs.
- Browser/device QA and exact-head CI remain required. No new endpoint, money movement, production migration or deployment was performed.
- Staff returns/refunds UI now matches backend validation: approval and rejection both require a customer-visible note between 5 and 1,000 characters, with client-side validation before submission. The backend remains authoritative.
- Customer order details now include a per-item refund request form using the existing authenticated POST endpoint, same-origin cookies and CSRF token. The form validates positive amount and a 5–1,000 character reason in the browser, then refreshes the order's refund history after success. Server-side ownership, paid/delivered eligibility, amount reservation and refund limit remain authoritative. Added a storefront regression test for the customer request/tracking panel. Browser interaction and full CI remain pending.
- CI failure triage: the assigned seller-evidence investigator test used a mocked S3 object client but did not mock the separate private-bucket security verification call. The test now explicitly supplies a passing verification result, matching the other isolated storage tests. This is a test-fixture correction; production private-storage checks remain enforced and storage remains disabled until genuinely configured. Exact-head CI is pending.
- Refund-history data minimisation: the customer order page now requests only the current order's refund history using an optional `order_id` filter. The API applies the authenticated customer's ownership filter before the order filter; malformed IDs return an empty result. Added tests for order filtering, malformed IDs and prevention of cross-customer refund disclosure. This avoids loading a customer's full refund list into the browser and avoids pagination hiding older refunds for the selected order.


### Independent refund dispute workflow — 2026-12-30
- Added `RefundDispute` and `RefundDisputeEvent` with one dispute per refund request, bounded customer reason, resolution status, independent reviewer and timestamp, and append-only event history.
- Customers can open a dispute only after Finance has approved or rejected their refund request; pending, already-refunded and otherwise ineligible states cannot be disputed. Duplicate disputes are rejected.
- Independent Finance supervisor resolution is required. The original refund decision-maker cannot resolve their own decision's dispute.
- A customer-upheld dispute can move a previously rejected refund to approved only after rechecking order eligibility and remaining refundable value. Approved means awaiting provider-confirmed refund; this workflow does not transfer money or mark a refund as paid.
- Finance-upheld disputes preserve the original refund decision. Both outcomes are recorded and the customer is notified.
- Refund API returns dispute status, resolution note, reviewer username and event history. Django admin exposes dispute records as read-only.
- Customer order details now show a dispute form after a reviewed approve/reject decision and display dispute outcome after submission.
- Added API and page tests for eligibility, duplicate dispute prevention, independent reviewer separation, customer-upheld transition and customer-visible dispute history.
- Migration `orders.0009_refund_disputes` is committed but has not been applied to any database. Exact-head CI and browser QA are pending. No live refund API, production migration, deployment or money movement was performed.
- Finance supervisor workspace now includes a separate independent-dispute queue, shows the customer's dispute reason and original Finance note, and supports customer-upheld or Finance-upheld decisions with a required written explanation. It refreshes the queue after a decision and explicitly confirms that dispute resolution does not transfer funds. Page regression assertions cover the new queue and API route. Corrected the page's stale company wordmark to ELEVATE TECHNOLOGIES GROUP. Browser interaction and CI remain pending.
- Regression fix from CI: the generic storefront page renderer now accepts route keyword arguments and retains the order ID in template context. The previous signature caused `/orders/<id>/` to raise a TypeError. The original Finance reviewer and decision note are preserved when an independent dispute upholds a rejected refund; the separate dispute record identifies the independent resolver.


## Refund-dispute review and returns workspace consistency — 2026-12-30

- Refund disputes are represented separately from refund requests, with a one-dispute-per-refund constraint and event history. Customers can dispute reviewed decisions; Finance supervisors resolve disputes, and the original refund decision-maker is barred from resolving their own decision's dispute.
- An independent decision upholding a rejected refund can move it to approved only after order eligibility and remaining refundable value are rechecked. Approval still does not initiate a provider refund; external provider confirmation and Finance reconciliation remain separate.
- The Finance Refund Reconciliation Centre includes an independent dispute queue and resolution controls. Customer order detail displays dispute status and resolution notes.
- Corrected the stale company wordmark in the Returns & Refunds workspace to **ELEVATE TECHNOLOGIES GROUP**. This is a branding correction only; no login, account, payment or production configuration changed.
- Latest code commit before this note: `0aaa0601bb4c44f6d3af2531ebcab5ef057e1aca`. CI for the prior dispute implementation commit had passed Django system checks and migration-file consistency; automated tests were still running when checked. The new branding-only commit requires its own CI run.
- No migration has been applied to any database; no deployment, provider refund, or money movement was performed.


## Refund dispute response deadlines — 2026-12-30

- New refund disputes receive a 72-hour Finance response target recorded as `response_due_at`. Existing disputes are backfilled to 72 hours after their original creation time by migration `orders.0010_refund_dispute_response_deadline`.
- The refund API exposes the due timestamp and a computed overdue flag. The Finance Reconciliation Centre displays the target and highlights overdue unresolved disputes.
- The deadline is an operational target, not an automatic approval or rejection. Expiry never moves money, changes refund status, or closes a dispute.
- Migration is committed but has not been applied to any database. CI and migration consistency must pass on the latest branch before considering this change validated.


## Customer complaint centre — order-linked support requests — 2026-12-30

- Extended the existing ETG Support Ticket workflow rather than creating a duplicate complaint system.
- Support tickets can optionally reference an Enock Shopping order. The customer-facing form only lists orders owned by the signed-in customer; forged references to another customer's order fail form validation.
- Customer support list and ticket detail display the related order reference when present. Tickets without an order remain supported for account, technical and general complaints.
- Added protected nullable `SupportTicket.related_order` relationship and migration `support.0002_supportticket_related_order`, dependent on `orders.0010_refund_dispute_response_deadline`.
- Added tests for valid own-order association and rejection of another customer's order association.
- Existing support ticket privacy, status and notification behaviour remains otherwise unchanged. No attachments or sensitive evidence uploads were added; secure evidence storage still requires verified private storage and malware scanning.
- CI for the prior refund-deadline commit had passed Django system check and migration consistency; automated tests were still running at last check. The complaint association migration and tests require a new full CI run.
- No migration has been applied to any database and no deployment or payment activity was performed.


## Customer complaint intake improvement — 2026-12-30

- Improved the existing support request form so customers submit the initial issue description at the same time as the ticket, rather than creating an empty ticket and having to add a second message.
- Initial description is required (minimum 10 characters, maximum 5,000), whitespace-trimmed and saved as the first TicketReply in the same database transaction as the ticket.
- Form guidance warns customers never to submit passwords, PINs or one-time codes.
- Updated tests to verify the first message is created with the ticket and existing order ownership restrictions remain covered.
- No new table or migration is required for this improvement. CI for the latest branch head is pending; this is not yet verified by a completed full test run.


## Customer Care division permissions — 2026-12-30

- Added a dedicated `customer-care` ETG division to the central group-based access policy; roles are viewer, staff and supervisor, with Group Owner/global administrator access retained through the existing central policy.
- Customer Care staff access is now required for the staff support queue, ticket assignment, support status changes, staff replies and customer-care dashboard. Generic `is_staff` alone no longer grants access to other customers' support tickets or privacy requests.
- Customer Care supervisor access is required for supervisor workload/reassignment controls and privacy-case escalation. Ordinary Customer Care staff cannot perform supervisor-only reassignment.
- Ticket visibility now uses division viewer access; users without the scope see only their own tickets. Customer account login and marketplace account arrangements are unchanged.
- Tests were updated to provision explicit division groups and cover generic staff denial, customer-care staff access and supervisor-only controls.
- This change uses existing Django Groups and requires no database migration. Group Owner must grant the appropriate Customer Care roles before staff can use these workspaces.
- CI for the latest changes is running; no full-suite pass is claimed until it completes.

- Additional assignment hardening: supervisor reassignment now accepts only active staff with Customer Care staff-level access; overdue privacy escalation requires a Customer Care supervisor as its destination. Unscoped ETG staff cannot be assigned customer cases. Tests cover this boundary.

- Workload and assignee lists are also scoped to Customer Care staff/supervisors (plus existing Group Owner/global administrator authority); unrelated ETG division staff are not exposed as support assignees or included in Customer Care workload views. A regression test covers this boundary.

- Customer Care viewer access is read-only: viewers may inspect the scoped ticket queue and ticket details but cannot post replies or change ticket status. Regression coverage added.


## Customer communication centre — refund/dispute integration (2026-12-30)

- Customer Communication Centre now includes refund-request and formal refund-dispute counts and the customer's five most recent records.
- Each displayed case links to the customer's own order detail page. The querysets are scoped by `customer=request.user`; the page does not expose refund reasons, dispute reasons, internal review notes, or other customers' records.
- The page explicitly distinguishes an approved refund awaiting provider transfer from a provider-confirmed completed refund. This avoids implying that an approval itself moved money.
- Added a regression test creating a customer's refund/dispute and another user's private refund, then checking only the signed-in customer's cases appear.
- This is a read-only customer tracking surface; refund decisions, disputes, payment reconciliation and disbursements remain owned by their existing workflows.
- CI has not yet completed for the latest changes. No production migration or deployment was performed.


## Customer communication centre — delivery and returns integration (2026-12-30)

- Added shipment and return counts to the customer communication centre.
- Shows up to five latest shipments and five latest return requests, with status, tracking reference, carrier and estimated delivery date where available. Case links return to the customer's own order detail page.
- Shipment and return querysets are restricted to the authenticated user: `Shipment.order__user=user` and `ReturnRequest.user=user, order__user=user`. No courier GPS coordinates, private delivery notes or another customer's return reasons are displayed.
- This is a read-only status view. Existing Logistics QR/OTP verification, delivery proof, return review and Finance refund workflows remain authoritative and unchanged.
- Added a regression test proving the communication centre lists only the signed-in customer's shipments and returns.
- No schema migration, production deployment, payment or payout action was performed. CI verification is pending.


## Customer order self-service usability (2026-12-30)

- Added retry controls when the customer order list or individual order detail cannot be loaded, so users can recover from temporary connectivity/API errors without navigating away or refreshing the whole app.
- Added accessible live loading status and `aria-busy` updates to the order list for assistive technology.
- Retry actions reuse the existing authenticated order API and do not bypass ownership checks or alter order, shipment, payment, QR/OTP, refund or dispute state.
- This is a lightweight mobile-friendly reliability improvement; it does not claim offline order access or change the existing authentication flow.
- Browser/device QA and CI verification remain pending.


## Marketplace catalogue API and discovery wiring (2026-12-30)

- Corrected the marketplace page so its product container matches the catalogue loader's `#productGrid` target; the page now renders active products from the authenticated/public catalogue API instead of leaving a separate static/empty container.
- Connected search submission and popular-search shortcuts to the existing server-side search endpoint; an empty search resets the catalogue.
- Category options are populated from active API categories and use real numeric category IDs. Category shortcuts resolve their slug/name to the API category ID.
- Sort controls now use the backend-supported ordering fields (`price`, `-price`, `-created_at`).
- Added accessible loading/result states and a retry message if the catalogue API is temporarily unavailable.
- Product API now includes a primary image URL only when a primary image record exists; the URL points to the existing public media delivery endpoint, which enforces the product-image malware scan, moderation and release gates. No unreleased/quarantined media is exposed.
- Product cards now label platform-owned items as Enock Shopping rather than incorrectly calling them third-party seller products.
- Added a serializer regression test for the image metadata field and category label. Browser/device QA and CI for the current branch remain pending.


## Marketplace product card rendering (2026-12-30)

- Replaced the catalogue loader's generic card markup with the marketplace page's actual design classes, so product cards now use the responsive product image, category, product name, seller identity, price and action styles.
- Product image is loaded only from the existing released primary-image URL; the existing public image endpoint remains the security gate. Images use lazy loading and async decoding.
- Product cards distinguish Enock Shopping platform-owned listings from third-party sellers, show verified seller status only when the API reports it, and disable Add to cart when stock is zero.
- The catalogue view prefetches primary image associations to avoid a per-product image query while serializing search results.
- Existing cart, wishlist, product-detail and seller-verification behavior remains the owning application/API responsibility.
- Browser QA and CI remain pending.


## Seller storefront discovery and buyer trust (2026-12-30)

- Public seller storefronts now support bounded product-name/description search, active category filtering, and allowlisted sorting by newest, price or name.
- Product results are paginated at 12 per page; filters and sort are preserved while navigating pages.
- Storefronts continue to resolve only verified seller profiles and active products owned by that seller. Draft, rejected, archived and other sellers' products remain excluded.
- Added lazy-loaded product images using only primary image records and the existing public media endpoint, which retains malware scan, moderation and release checks.
- Product cards now show currency, price, stock availability and a direct product detail link. Search and empty states are mobile-friendly and accessible.
- Added regression tests for seller ownership, active-only filtering, search and category/sort selection. CI and browser/device QA remain pending.


## Buyer trust — verified product reviews

The product review API now limits public review visibility to active products. Creating a review requires an order item for that product belonging to the authenticated customer, a delivered order, and a succeeded payment record. The server sets the verified-purchase flag; callers cannot self-assert it. Reviews can be edited or deleted only by their author. Ratings are constrained to whole numbers from 1 to 5 and review text is length-bounded. A payment prompt, courier cash declaration, or shipment QR scan is not treated as payment confirmation.

This is a first buyer-trust control, not a complete moderation or reputation system. Review reporting, moderation queues, seller response workflow, aggregate-rating UI and abuse/rate-limit controls remain outstanding. COD reviews remain unavailable until a trusted payment record exists. No money movement, production database migration or deployment was performed.


## Marketplace product reputation summaries

The catalogue API now includes aggregate rating and verified-review count for each product. Aggregates include only reviews marked verified by the server after a delivered order and confirmed payment. The product list queryset annotates both values in SQL to avoid a per-product aggregation query. Products without qualifying reviews return a null average and a zero count; the API does not invent ratings. Seller verification remains a separate status and is not inferred from product reviews.

The marketplace frontend still needs to render these fields accessibly, and full abuse reporting/moderation and seller response workflows remain future work. CI and browser verification are required before release.


## Buyer-facing verified ratings and review display

Marketplace product cards and the product-detail modal now display the catalogue API's verified-review average and count, or an honest "No verified reviews yet" message. The server-rendered product detail page also shows the verified aggregate and the latest ten verified reviews only. Review authors, dates, rating, title and comment are escaped through Django template rendering. Customer review submission UI, reporting and moderation remain outstanding; no rating is shown when there is no verified feedback.


## CI regression repair — 2026-12-30
- Fixed missing `Paginator` import used by public seller storefront pagination.
- Added unique email addresses to verified-purchase review test users, matching the user model's email uniqueness requirement.
- Updated Customer Care tests to provide the required initial complaint description and grant the staff reply test agent explicit Customer Care staff scope.
- Changed the Customer Care ticket status endpoint to return an explicit 403 for authenticated staff without Customer Care permission rather than redirecting them through a permission decorator.
- Updated the order-detail regression assertion to match the actual static Buyer Protection panel heading and the refund form guidance injected by the page's existing JavaScript.
- These are targeted regression fixes; the full CI suite must rerun before the branch can be considered green.


## Enock Shopping checkout customer flow — 2026-12-30
- Replaced the permanently disabled checkout preview button with a guarded customer submission flow for Cash on Delivery only.
- Checkout now renders the browser cart summary, requires delivery address/town/district, sends product IDs and quantities to the server-owned checkout endpoint, and relies on server-side price, stock, currency and delivery-quote validation.
- Cart contents are cleared only after the server returns a created order ID; failures retain the cart and show the server's safe validation message.
- Order creation redirects to the customer's order detail page. COD is explicitly described as unpaid until collected and reconciled.
- MTN MoMo and card options remain disabled; no provider collection or live payment was enabled.
- Marketplace seller items still require their own valid customer-owned delivery quote/manual assessment. This page does not invent or bypass those quotes; the backend rejects checkout if required delivery pricing is missing.
- Added a page regression test for the guarded COD flow. Browser/device QA and full CI remain required. No deployment or production migration was performed.


## Checkout delivery-quote integration audit — 2026-12-30

- Follow-up source inspection confirms the order checkout API already requires exactly one valid delivery price for each marketplace seller: either an unexpired customer-owned GPS road-route quote or an accepted manual delivery assessment. It validates seller/location snapshots, common delivery address, currency, quote expiry/use, and seller coverage before creating delivery legs and calculating shipping fees.
- The API accepts `delivery_quote_references` and `manual_delivery_assessment_ids`; it does not trust client-supplied delivery fees. Platform-owned-only orders must not submit seller delivery assessments.
- The legacy cart modal in `storefront/static/storefront/js/app.js` remains fail-closed: `openCheckout()` displays a disabled submit button and `submitCheckout()` does not call the API. This is distinct from the server-rendered checkout page flow documented above and must not be represented as a working cart-modal checkout.
- Cart items currently persist product ID and quantity plus display metadata; the cart does not yet retain a verified seller-to-quote selection. A customer-facing quote/location selector and end-to-end tests are still required to connect multiple sellers to the API safely.
- Road-route quotation also depends on a configured routing provider. No route is to be estimated with straight-line distance or a fabricated fee when routing is unavailable.
- This audit is a source-level finding, not proof of browser operation. No live payment, payout, production migration or deployment was performed.


## Marketplace cart delivery-quote interface — 2026-12-30

- The Enock marketplace cart now retains the seller ID alongside each newly added product line (legacy cart entries resolve seller ownership from the loaded catalogue when possible).
- Replaced the cart modal's permanently disabled preview with a guarded COD flow. Platform-owned-only carts need no seller quote; carts containing marketplace sellers require a separate server-generated delivery quote for every seller before the Place Order control is enabled.
- The customer must enter the full address, town and district, then explicitly request GPS use through the browser permission prompt. The browser creates a customer-owned delivery-location record with consent and the exact composed destination, then requests one quote per seller through the existing authenticated API.
- Only opaque quote references are submitted to checkout. The browser never supplies delivery prices, distances, seller ownership, or payment confirmation. The order API remains authoritative for quote ownership, expiry, currency, seller/location snapshot matching, address matching, stock, product prices and delivery-fee calculation.
- COD remains the only selectable payment method. Mobile money/card, manual assessment selection, pickup, and automatic routing fallback are not enabled by this cart modal. If browser GPS is unavailable/denied, the routing service is unconfigured, a seller is not verified/location-ready, or any quote fails, the customer cannot submit this seller order from this flow; no fabricated fee is shown.
- Quote references are held in page memory only and are not persisted as trusted checkout state. A changed address or expired/used quote is rejected by the backend; the customer must request fresh quotes.
- This is a frontend integration slice. JavaScript/browser tests, multi-seller end-to-end tests, GPS permission UX, routing-provider configuration and full CI remain outstanding. No live payment, production migration or deployment was performed.


## Manual-address delivery assessment checkout path — 2026-12-30

- Added a customer-facing manual-address alternative alongside GPS routing in the marketplace cart checkout. It creates a customer-owned address record without coordinates or GPS consent, then submits one manual delivery assessment request per marketplace seller.
- Customers can refresh the status of those requests, see the Logistics decision and fee when approved, and explicitly accept each approved, unexpired fee through the existing customer-owned acceptance endpoint.
- Checkout enables submission only when all seller assessments in the current checkout session are approved, accepted and not expired. The order request sends accepted assessment IDs and no GPS quote references for this path; the backend remains authoritative and rechecks ownership, seller coverage, acceptance, expiry, currency and address snapshots.
- Address edits clear the in-memory accepted delivery state and require new quotes/assessments. The page separately tracks pending assessment request IDs and accepted assessment IDs so pending or rejected requests cannot be submitted by pressing Enter or bypassing the disabled button.
- The manual path does not assert a road distance; Logistics must review and set the fee. No order or payment is created by requesting or accepting an assessment. COD remains the only enabled payment method.
- This is source implementation only. JavaScript syntax/browser QA, tests for the complete customer-to-Logistics review-to-checkout journey, and full CI are still required. No production migration, deployment or real-money transfer was performed.


## Customer order delivery event history — 2026-12-30

- Extended the customer-owned order serializer's shipment summary with the latest ten delivery events, containing only event type, customer-safe display label and timestamp.
- The order detail page now renders a delivery event history alongside tracking number, shipment status and estimated delivery. The UI escapes all event labels and timestamps before rendering.
- Privacy boundary remains strict: no courier coordinates, customer address snapshots, event descriptions, free-text location notes or internal courier notes are exposed in the order summary. Public tracking remains separately coarse-grained.
- Added regression assertions to CustomerOrderShipmentSummaryTests for event history and absence of private event fields. The order API already scopes orders to the authenticated customer.
- Source changes are committed; CI and browser/device QA remain pending. No production deployment, migration or live courier-location feed was enabled.


## Authenticated customer tracking page integration — 2026-12-30

- Connected the tracking page's order-number search to the existing authenticated customer order-detail API. It accepts the numeric order ID and relies on server-side ownership scoping; a customer cannot retrieve another customer's shipment by guessing an order number.
- Tracking results now use the API's customer-safe shipment summary for status, tracking number, estimated delivery and event history. Delivery method is derived from saved order delivery-leg types (GPS road route or manual address assessment).
- The tracking page renders only event display labels and timestamps using DOM text nodes. It does not show courier GPS coordinates, internal notes, or private shipment-location records.
- Fixed the generic storefront page initializer so it does not overwrite the dedicated tracking page's own renderer. Updated the order-number placeholder to match the numeric ID accepted by the API.
- Event history is capped at the latest ten events. If no shipment exists yet, the page truthfully reports that fulfilment updates are not available.
- Source implementation and regression tests for serializer privacy are committed. Full CI, JavaScript/browser tests, and Android/mobile QA are pending. No live courier map or background polling was enabled.


## Customer delivery tracking connection — 2026-12-30

- Connected the customer order list to the account-protected tracking page when a shipment tracking number exists. Links carry the numeric order ID, not a public tracking token.
- Corrected the tracking search example and guidance to require the numeric order ID used by the authenticated order API. Tracking requests continue to use the signed-in customer's own order endpoint; another customer's order remains inaccessible.
- The tracking page displays the existing customer-safe shipment summary and chronological event labels/timestamps, delivery method, destination and estimated delivery when available. It explicitly explains that recorded updates are not live courier GPS.
- Removed the free-text shipment event title from the customer order serializer response. Customer tracking exposes event type/display label and timestamp only; event descriptions, staff-entered location text, and GPS coordinates remain private.
- Existing QR + shipment-bound OTP verification is unchanged. A tracking status, QR scan, or customer-facing tracking page does not independently prove payment or trigger a seller/courier payout.
- Validation/browser QA still required. Confirm exact workflow status for this commit before claiming CI success. No production migration, deployment, provider call, or real-money transfer was performed.


## Customer communication centre shipment updates — 2026-12-30

- Customer Communication Centre shipment cards now show the latest shipment event category and timestamp alongside carrier, tracking number, estimated delivery and shipment status.
- Shipment events are prefetched with a narrow field selection to avoid an event-query-per-shipment pattern. The template deliberately displays the event category label, not free-text event titles, descriptions, location strings or coordinates.
- Added regression coverage that verifies the customer's own shipment appears while another customer's tracking number and return remain hidden, and private courier note/location text is not rendered.
- This is event-based tracking, not a live courier map or real-time polling. All customer shipment and return querysets remain scoped to the authenticated customer.

- Checkout evidence-state hardening: starting a new GPS or manual assessment request now disables order submission and clears stale evidence from the alternative delivery path; pending assessment IDs are distinct from accepted IDs. This prevents an earlier accepted manual assessment from being accidentally combined with a fresh GPS quote set (or reused after a failed request).


## Customer shipment tracking refresh — 2026-12-30

- The order-detail shipment panel now includes an explicit refresh control. It reloads the authenticated customer's order through the existing order API, checks the returned order ID matches the page, and re-renders the shipment status, estimated delivery date and customer-safe event history.
- Refresh status is announced accessibly; the control is disabled while the request is running and restored on either success or failure. It does not call a public tracking endpoint or expose private courier/customer GPS coordinates, internal free-text notes, OTPs or QR tokens.
- Added a storefront template regression test for the refresh control, status region and event-history container. The existing API serializer supplies only shipment status, tracking number, dates and event types/timestamps for the order owner.
- The customer order-list and modal loader functions were inspected and are already declared async; the earlier apparent missing async was a truncated inspection excerpt, not a confirmed source defect. No change was made to those functions.
- Browser/device QA and full CI remain outstanding. This refresh is customer-initiated, not continuous live GPS tracking. No deployment, production migration or provider transfer was performed.


## Customer shipment milestone notifications — 2026-12-30

- Shipment state transitions now create customer in-app shipment notifications for processing, pickup, in-transit, out-for-delivery, returned and cancelled milestones. Existing delivered-order notification and its COD commission/verified-delivery controls are retained.
- Notifications are linked to the shipment record and use generic progress messages. They do not include the private customer address, courier GPS coordinates, internal Logistics notes, OTPs or QR tokens.
- Added a regression test that advances a shipment through preparation, pickup, transit and out-for-delivery and checks the four customer notifications and absence of internal address/notes.
- Seller item preparation already sends separate customer order notifications for accepted, preparing, ready and handed-over states; this change connects the Logistics shipment milestones to the same customer notification experience without allowing seller updates to advance the shipment or mark the order delivered.
- Tests and CI must still run on the final branch head. This creates in-app notifications only; email/SMS/push delivery channels require separately configured and tested providers. No production deployment, migration or real-money transfer was performed.


## Customer notification centre improvements — 2026-12-30

- Added authenticated `GET /api/notifications/unread-count/`, scoped to the signed-in user's notifications. The storefront header now displays a compact unread badge and accessible count label; if the endpoint fails, navigation remains usable and no count is fabricated.
- Notification API serializer now returns a `target_url` only when the related order belongs to the notification recipient. Shipment notifications resolve through the shipment's order and verify `order__user`; unknown, deleted or non-owned records return no destination.
- Notification centre now displays an unread total, disables Mark all as read when there is nothing unread, and provides a safe View order link for eligible order/shipment updates. Mark-as-read remains recipient-scoped and updates the existing legacy/current read flags.
- Added API tests for unread count scoping and absent target links for unknown related records. Existing list and mutation APIs remain authenticated; clients still cannot create their own notifications.
- UI uses same-origin requests, escaped dynamic text and server-generated internal destinations. No email/SMS/push integration or continuous polling was added; the badge refreshes on page load. Full CI and browser/device QA remain outstanding. No production migration, deployment or real-money action was performed.

- Follow-up: notification centre now synchronizes the global navigation unread badge immediately after mark-one-read or mark-all-read actions, without waiting for another page load. Template regression coverage includes the unread summary and Enock Shopping identity.


## Notification history pagination — 2026-12-30

- Customer notification centre now follows the authenticated API's pagination `next` link and appends older notifications using a Load older notifications control. Existing entries are deduplicated by notification ID.
- The next-page URL is resolved against the current origin and rejected if it points to another origin; requests remain same-origin with session credentials. Dynamic text and destination links continue to be escaped/recipient-authorized.
- Mark-one-read and mark-all-read update the in-memory list, unread total and global navigation badge without reloading the first page. Loading/error feedback is retained even when older entries are already visible.
- Corrected the notification centre CSS newline formatting and added a template regression test for the history control and same-origin guard.
- Full CI and mobile browser QA are still pending. This feature uses the existing API pagination and does not add polling, push, SMS or email. No migration, production deployment or money movement was performed.


## Seller fulfilment queue usability — 2026-12-30

- Seller item fulfilment workspace now follows the authenticated API's pagination `next` link and provides a Load older items control. New pages append without duplicate item IDs; pagination URLs are resolved against the current origin and cross-origin destinations are rejected.
- Queue counts and filters reflect records currently loaded in the workspace. Refresh resets the queue and reloads the first page. A failed older-page request leaves already loaded records visible with an error message.
- After a seller status transition, the UI replaces the item with the server-returned serializer representation and event history; it does not fabricate event timestamps or audit notes.
- Corrected the obsolete ENOCK TECHNOLOGIES GROUP page title to Enock Shopping. Seller and customer authentication are unchanged.
- Existing backend restrictions remain authoritative: verified seller only, seller-owned item only, legal sequential preparation transitions, online orders require successful amount/currency-matched payment, and sellers cannot advance shipment state or confirm delivery. Customer delivery QR/OTP and delivery proof remain separate Logistics controls.
- Added a seller workspace template regression test for pagination controls, same-origin request guard and product identity. CI and browser/device QA remain outstanding. No migration, deployment or payment provider action was performed.


## Checkout duplicate-line inventory protection — 2026-12-30

- Hardened `OrderViewSet.checkout`: repeated occurrences of the same product ID are consolidated into one requested quantity before inventory validation. This closes a concrete oversell edge case where each duplicate line could individually pass against the same unchanged stock balance.
- Product rows are locked in ascending product ID order within the existing atomic checkout transaction, reducing deadlock risk for concurrent carts containing overlapping products in different client-supplied orders.
- A successful checkout creates one order item and one stock reservation for the combined quantity; the existing inventory decrement, reservation lifecycle, expiry/cancellation release rules and payment-confirmation consumption flow remain in place.
- Added regression tests: duplicate lines whose combined quantity exceeds stock are rejected without creating an order or changing inventory; duplicate lines within stock are merged into one order item/reservation and decrement stock once by the combined quantity.
- This improves transaction-level protection on databases supporting row locks (notably PostgreSQL). SQLite development behavior is not a substitute for concurrent PostgreSQL staging tests. CI and database concurrency tests remain pending; no production migration, deployment or real payment action was performed.


## Inventory control and stock movement design — 2026-12-30

- Inspected the existing catalogue and checkout code. Product `stock_quantity` is decremented during checkout; checkout consolidates duplicate product IDs, locks product rows in ascending order and creates `StockReservation` records. Reservation consumption/release events already exist.
- Added `docs/ETG_INVENTORY_CONTROL_AND_STOCK_MOVEMENT.md` as the implementation contract for the next inventory slice: append-only stock movements, on-hand/reserved/available separation, seller-owned adjustments, idempotency, transaction locking, low-stock warnings, supervisor review for higher-risk changes, and inspected-return restocking.
- The document explicitly prevents seller adjustments from bypassing existing order reservations, QR/OTP verification, payment confirmation or Finance controls.
- Important status distinction: this commit adds the design and acceptance contract only. The stock movement model, seller adjustment API, dashboard controls, low-stock alerts and approval workflow are not yet implemented. No database migration, production deployment or payment action was performed.


## Seller inventory adjustment API — 2026-12-30

- Added `catalog.StockMovement`, an append-only application-level audit record for seller-initiated stock adjustments, with actor, product, signed quantity delta, before/after balance, reason, UUID idempotency key and timestamp.
- Added migration `catalog.0004_stockmovement`.
- Added seller-scoped endpoint `/api/catalog/products/<product_id>/inventory/`: GET returns available stock and the latest 50 movements; POST applies a reasoned integer adjustment.
- POST requires an authenticated verified seller and restricts access to that seller's own product. Platform-owned and other sellers' products are not adjustable through this endpoint.
- Adjustments are bounded to +/-100,000, reject zero/fractional/malformed quantities, and cannot make available stock negative. Product row locking and one database transaction protect the balance and movement insert. A retry with the same UUID and same payload returns the original movement; reuse with a different payload is rejected.
- Added `catalog/test_inventory_adjustments.py` covering ownership, verified seller requirement, bounds, negative balance protection, idempotency, movement immutability and history scope.
- Scope limitation: this ledger currently records seller-initiated adjustments only. Existing checkout/reservation lifecycle remains authoritative and is not yet mirrored into this ledger; stock quantity currently represents sellable available quantity after checkout reservations. Low-stock alerts, supervisor review for high-risk adjustments, PostgreSQL concurrency tests and browser UI remain future work.
- No production migration, deployment, payment activation or live-data change was performed. CI and migration consistency must pass before treating this feature as validated.

- Follow-up hardening: the adjustment endpoint rechecks an idempotency key after acquiring the product row lock and handles database uniqueness collisions, preventing concurrent retries from applying a stock change twice. PostgreSQL concurrency tests are still required.


## Seller inventory dashboard — 2026-12-30

- Extended the verified seller dashboard with an inventory overview of up to 50 products owned by the signed-in seller. Product list is filtered server-side by the authenticated seller profile; other sellers' products are not included.
- Added stock status labels, including a low-stock warning at five or fewer available units. This is a simple display threshold, not yet a configurable alert rule or notification.
- Added per-product quantity increase/decrease forms with mandatory reason, integer bounds and a secure UUID idempotency key. The UI submits to the seller-scoped inventory API and refreshes after confirmed success; errors remain visible without clearing the form.
- Added a dashboard regression test for seller-only inventory visibility, low-stock display and adjustment controls.
- Inventory dashboard is currently a first operational slice: it shows available stock (after checkout reservations), not a separate physical-on-hand/reserved ledger. It does not yet include paginated movement history UI, supervisor review queues or automated low-stock notifications. Browser QA, full CI and PostgreSQL concurrency testing remain required.
- No production deployment, migration execution, real-money operation or live customer data change was performed.


## Seller inventory movement history and low-stock alerts — 2026-12-30

- Seller inventory rows now expose a collapsible recent-movement panel. Opening it calls the authenticated seller inventory GET endpoint and displays the latest 50 adjustments with timestamp, signed quantity, before/after stock, reason and actor. Text is inserted with DOM text nodes rather than HTML interpolation.
- Seller inventory dashboard now displays the count of products at or below five available units.
- Inventory adjustments now create an in-app seller notification only when a product crosses from above five available units to five or fewer. Repeated adjustments while it remains low do not create duplicate threshold-crossing alerts. This is an in-app notification only; no SMS, email or push provider is configured.
- Added tests for threshold-crossing notification behavior and dashboard movement-history controls.
- Current limitation: low-stock threshold is fixed at five; seller-configurable thresholds, scheduled stock checks, notification preferences and supervisor review queue are not yet implemented. The history endpoint currently returns only the latest 50 movements per product.
- CI is running for the latest commits; do not consider this feature validated until the exact branch-head workflow passes. Browser QA and PostgreSQL concurrency tests remain outstanding.
- No production deployment, production migration, payment activation or live-data changes were performed.


## Supervisor approval for exceptional seller inventory adjustments — 2026-12-30

- Added `InventoryAdjustmentRequest` and migration `catalog.0005_inventoryadjustmentrequest`.
- Seller adjustments with an absolute quantity change of 50 units or more are registered as pending requests; the product stock balance is not changed at submission. Smaller adjustments continue through the immediate stock-movement transaction.
- Added Shopping supervisor-only queue/review API:
  - `GET /api/catalog/inventory/adjustment-requests/` lists up to 100 pending requests.
  - `POST /api/catalog/inventory/adjustment-requests/<id>/review/` accepts approve/reject and a required 5–500 character note.
- Generic `is_staff` does not grant access; reviewer must hold Shopping supervisor scope (or Group Owner authority through the central access policy). A requester cannot review their own request. Review is one-way; already reviewed requests cannot be reviewed again.
- Approval re-locks the product, rechecks that stock will remain non-negative, updates the product and creates the immutable stock movement in one transaction. Rejection leaves stock unchanged. Seller receives an in-app notification of submission and final review.
- Seller dashboard now distinguishes HTTP 202 pending-review responses from completed adjustments and explicitly tells the seller that stock has not changed yet.
- The threshold of 50 units is a conservative first policy, not dynamically configured. It applies to both positive and negative adjustments. The current queue is API-only; a supervisor dashboard UI, request cancellation, richer evidence attachments, policy configuration and PostgreSQL concurrency tests remain outstanding.
- Added regression tests for immediate changes below the threshold, pending large changes, idempotent pending retries, supervisor approval/rejection, generic-staff denial and maker/checker separation.
- CI is not yet confirmed green for the latest branch head. No production migration or deployment has been performed.


## Supervisor inventory approval centre UI — 2026-12-30

- Added the Group Business OS route `/business-os/inventory-approvals/` and a dedicated responsive supervisor review page.
- The page is protected by the Shopping supervisor division permission; generic staff and Shopping viewers cannot open it. Group Owner authority continues through the central access policy.
- Pending requests display product, seller, requesting account, quantity change, submission time and seller reason. The reviewer must select approve/reject and enter a 5–500 character independent review note.
- The browser submits decisions to the existing authenticated, CSRF-protected review API. The API remains the authority for maker/checker, permission, stock revalidation, transaction and audit state. The page does not duplicate stock-write logic.
- Added a Business OS action link visible only to Shopping supervisors and regression tests for page access and link visibility.
- Queue currently displays up to 100 pending requests and has no pagination or evidence attachment upload. Reviewer identity and notes are preserved by the underlying request record. Browser/device QA remains pending.
- Latest branch-head CI must pass before this UI is considered validated. No production migration or deployment has been performed.

- Added an integration regression test using a real pending seller request to confirm the supervisor page displays product, seller and reason details. This test is included in the inventory API test module and exercises the page through the configured route.


## Configurable low-stock thresholds and supervisor decision history — 2026-12-30

- Added `Product.low_stock_threshold` (default 5, bounded 0–100,000) with migration `catalog.0006_product_low_stock_threshold`.
- Verified sellers can configure the threshold independently for each of their own products from the seller inventory dashboard. The endpoint validates a whole-number range, keeps threshold changes separate from stock adjustments, and exposes the threshold plus current low-stock state in the seller-scoped inventory API.
- Seller dashboard low-stock counts and status labels now use each product's configured threshold instead of a hard-coded value. In-app low-stock notifications trigger only when an adjustment crosses from above that product's threshold to at-or-below it.
- Inventory Approval Centre now shows the latest 50 approved/rejected requests, including product, seller, requesting seller, reviewer, decision time, request reason and review note.
- Added tests for threshold update/readback, invalid thresholds, notification behavior using a configured threshold, and the approval-history display after a supervisor decision.
- Threshold settings are seller-managed alert preferences only; they do not change stock or authorise an adjustment. The exceptional-adjustment threshold of 50 units remains a separate fixed policy pending governance review.
- Browser QA, latest branch-head CI, PostgreSQL concurrency validation and review of all migration dependencies remain required. No production migration or deployment was performed.


## Seller and supervisor inventory snapshot reports — 2026-12-30

- Added CSV inventory snapshot exports for verified sellers and Shopping supervisors.
- Seller export is restricted to the authenticated verified seller's own products. Group-wide export is restricted to the Shopping supervisor division; generic ETG staff and ordinary sellers cannot use it.
- Reports include product ID/name/SKU, seller, product status, system-recorded available stock, configured low-stock threshold, low-stock indicator, count of pending adjustment requests and latest recorded stock-movement timestamp.
- CSV text fields beginning with spreadsheet formula/control prefixes are escaped to reduce CSV formula-injection risk.
- Report labels explicitly say system-recorded available stock. This is not a physical stocktake or full stock reconciliation: checkout reservations reduce sellable stock, and the stock movement ledger does not yet record every checkout/reservation lifecycle event. Do not treat this export as an accounting inventory valuation or physical on-hand report.
- Added tests for seller product isolation and supervisor-only group export. Browser download and cross-browser QA remain pending.
- Latest CI must be checked against the final branch head; earlier workflows were failing the migration consistency check due to a catalog index-name state mismatch. The model and migration index names have been aligned, but a successful exact-head run is required before validation.
- No production migration, deployment, stock write or payment action was performed by the report export.

## Inventory audit protection — 2026-12-30

- Product stock quantity is now read-only in Django admin. Staff can no longer
  silently overwrite the available-stock balance through the ordinary product
  edit form and bypass the stock-movement workflow.
- StockMovement and InventoryAdjustmentRequest are exposed as read-only audit
  records in admin. Add, edit, and delete operations are disabled; the
  supervisor review API remains the intended approval path.
- This is an application-admin safeguard, not tamper-proof database storage:
  privileged database operators and direct bulk/database writes remain outside
  the guarantee. Continue to protect database credentials and audit access.
- No migration or database change was required. Automated tests and exact-head
  CI have not yet been run for this commit.


## Inventory count snapshot foundation — 2026-12-30

- Added an immutable `InventoryCountSubmission` record to preserve the seller,
  product, captured system-available quantity, counted available quantity,
  calculated variance, idempotency key, and later reviewer decision metadata.
- Counts are explicitly of available/sellable stock, not total physical stock
  and not reserved order quantities. The schema does not claim full physical
  inventory reconciliation while checkout/reservation lifecycle movements are
  not all represented in the stock ledger.
- Database constraints require the stored variance to equal counted minus
  captured system stock and permit only one pending count per product.
- Count records are visible as read-only admin audit records; ordinary admin
  add/edit/delete operations are disabled.
- This is the data foundation only. Seller submission API, supervisor review,
  stale-count detection under a product row lock, ledger posting, UI, and tests
  remain to be implemented. No stock balance is changed by this schema.
- Migration `catalog.0007_inventorycountsubmission` depends on the current
  catalog migration `0006_product_low_stock_threshold`. It has not been run
  against any database. Exact-head CI is still required.


## Inventory count submission and supervisor review APIs — 2026-12-30

- Added seller-only `POST /api/catalog/products/<product_id>/inventory/count/`
  for verified sellers to submit an available-stock count with a UUID
  idempotency key and reason. It captures the current system balance and
  calculated variance without changing stock.
- Prevents a second pending count for the same product and scopes seller
  submissions to the seller's own product.
- Added supervisor-only queue and review routes under
  `/api/catalog/inventory/count-submissions/`. Approval locks the product and
  compares its current available balance with the captured balance. If the
  balance has changed, the count becomes stale and no adjustment is posted.
- A non-stale approved variance is applied with a StockMovement audit record
  in the same transaction. Zero-variance approval records the decision without
  creating a zero-delta movement. Review requires a note and forbids self-review.
- Added API tests for submission without stock mutation, seller isolation,
  duplicate pending count, approved ledger posting, and stale-count protection.
- Tests have been authored but not executed in this environment. Exact-head
  CI and migration checks remain outstanding. The count remains an available-
  stock count, not a total physical stocktake; reserved orders are excluded.
