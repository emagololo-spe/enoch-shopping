# ETG Legacy Database Migration Runbook

Status: planned only. The current database remains unchanged. Production
PostgreSQL has not been inspected.

## Source and target

- Source is the legacy `shop_*` schema and its migration ledger.
- Target is the current Django schema (`users`, `catalog`, `cart`, `orders`,
  `payments`, `shipping`, and related apps).
- Current-app schema migrations are separate from legacy data transfer.
- Keep source and target databases distinct during rehearsal and import.
- Never point a rehearsal command at the production database by default.
- Do not upgrade the existing legacy database in place. A temporary-copy
  rehearsal was blocked before changes because its applied
  `admin.0001_initial` predates the new `users.0001_initial` dependency.
  Faking or rewriting this recorded history is not an approved remedy.
- Provision a fresh target database, apply the validated current migration
  graph there, and transfer only after backup, mapping and identity decisions.
- `render.yaml` calls `build.sh`, which currently executes `makemigrations`
  and `migrate`. No deployment was triggered. Do not deploy these changes
  through that pipeline until automatic migration is gated and a release is
  explicitly approved.

## Blockers before transfer

1. Preserve legacy accounts 1 and 2 and their original IDs; never merge,
   delete or overwrite either account. Inspect and retain each account's
   related business records.
2. Establish shared-email ownership from available verification evidence.
   Keep that email only on the verified owner account. Require the other
   account owner to verify a replacement address; never invent one.
3. If ownership remains uncertain, preserve the account and its dependent
   records in restricted source/staging recovery; do not enable login or
   transfer dependent rows until human review resolves it. Prevent the shared
   email's password-recovery flow from granting access to both accounts.
4. Record original and resolved account identity mappings and verification
   evidence in an access-controlled audit manifest. Do not place raw sensitive
   evidence in Git.
5. Legacy user 3 has a blank email, which also conflicts with the current
   unique-email constraint if more than one target user has an empty value.
   Verify a replacement address or hold that account in restricted recovery;
   do not synthesize an address.
6. Owner-approved mapping for user role, verification, country and phone fields.
7. Approved product visibility mapping. Legacy products have no active field;
   use `pending` unless an explicit decision says otherwise.
8. Approved order status/payment mapping. Preserve the original payment state
   as source metadata only if an approved destination exists. Do not create
   synthetic `Payment` records.
9. Owner decision on whether the legacy order `total_price` has a meaningful
   subtotal decomposition. No tax or shipping amounts were recorded.
10. Preserve legacy rows for wishlists, profile extensions, feedback, loyalty,
   music, discounts, FAQs, blog/news, SMS and all other unmapped models.

Current review: both accounts 1 and 2 have `is_verified=False` and a non-null
verification token. Historical model source defines `is_verified` as email
verification; neither account has a previously verified address in available
records. Email ownership remains unestablished. Their migration disposition is
`PENDING_IDENTITY_REVIEW` in the plan only. No database field or password-reset
behavior has been changed. Keep both records and dependent data in the
read-only source/restricted staging and block transfer or shared-email recovery
for both until a human decision is supported by verification evidence.

## Proposed import stages

1. Freeze source writes or use an internally consistent snapshot.
2. Run source schema/count/FK report and store it with source checksum.
3. Produce a dry-run manifest with each source PK and disposition:
   `transfer`, `conflict`, or `unmapped`.
4. Validate all unique fields and FK references before opening a target
   transaction.
5. In one target transaction, load in dependency order: users; categories;
   products; seller profiles only when evidence exists; carts/items; orders;
   order items; notifications; shipments/returns.
6. Keep a stable source-PK to target-PK mapping for every inserted object.
   Preserve original PKs only where unused and relationships remain valid;
   otherwise assign deterministic target IDs and retain source IDs in the
   manifest.
7. Do not overwrite existing target rows. Treat matches as explicit
   idempotency checks and report conflicts.
8. Commit only if validations pass. Otherwise roll back the target transaction.
9. Generate a post-import report and verify every source row has a disposition.
10. Keep the source snapshot read-only and retained under the data owner’s
    retention policy.

The transfer should be implemented as an explicitly configured, repeatable
management command after approval. It should have dry-run, apply and verify
modes, require source and target aliases, and refuse to run if checksums or
expected database identities do not match. No transfer command exists yet.

## Known source-to-target issues

- `shop_user` has 3 rows and a duplicate email across IDs 1 and 2.
- User 1 is related to 1 category/product, 1 cart with its 1 cart item, and
  one row in each profile table. User 2 is related to 2 categories, 6 products,
  1 empty cart, 5 wishlists and one row in each profile table. User 3 has the
  blank email, 1 order, 2 wishlists, 2 notifications and one row in each
  profile table.
- There is no legacy seller table. Category ownership alone does not establish
  seller identity.
- No email ownership conclusion can be made from account activity, privilege
  flags, usernames or matching email values. Human verification is required.
- `shop_product` has 7 rows; products have no SKU, slug, currency or seller.
  Two products share a display name, so names cannot be used as identifiers.
- `shop_order` has 1 row and `shop_orderitem` has 0 rows. A complete order
  basket cannot be reconstructed.
- The one order's legacy `total_price` is known, but no subtotal, tax or
  shipping breakdown exists. Do not assign semantic meaning beyond preserving
  it as the total.
- The order contains a tracking number, but there is no shipment-event history.
- The legacy payment state is stored on the order. There is no payment table,
  provider reference, callback or verified transaction record.
- `shop_review` has no product foreign key in its table definition.
- The legacy wishlist has 7 rows but there is no current wishlist model.
- Profile data appears in `shop_user`, `shop_profile` and `shop_userprofile`;
  preserve all values until a deterministic field-level resolution is approved.
- Legacy `shop_category.user_id` has no equivalent in current `Category`.
- Legacy foreign keys point to legacy table IDs. Never assume IDs are
  interchangeable if target tables already contain records.

## Required backup and verification

SQLite source:

- Use SQLite's backup API to create a consistent copy; do not copy a live
  database file blindly.
- Record byte size and SHA-256.
- Run `PRAGMA integrity_check` and `PRAGMA foreign_key_check` against the copy.
- Retain original media with its database snapshot.

PostgreSQL source, once access is authorized:

- Use a provider snapshot or custom-format `pg_dump`.
- Restore to a new isolated database and verify the restore before rehearsal.
- Compare schema, table counts, migration records and FK checks.
- Production is not currently accessible from this environment; no PostgreSQL
  verification is claimed.

After rehearsal:

- Compare counts and PK maps for all mapped tables.
- Confirm every FK resolves and all source rows are transferred, conflicted or
  explicitly unmapped.
- Verify no source rows or schemas changed.
- Verify new identity constraints, sequences and uniqueness on both SQLite and
  PostgreSQL.
- Test controlled account authentication without logging password hashes.
- Repeat import on a clean restored fixture to verify deterministic results.

## Stop conditions

Stop before writes if backups cannot be restored, the source checksum changes,
duplicate identity decisions are unresolved, status/amount mappings are
ambiguous, FK checks fail, or production ownership/access is not established.
Production migration/import requires separate explicit approval after a
reviewed rehearsal.
