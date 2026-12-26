# ETG Migration and Legacy-Data Recovery Report

Status: current-model initial migrations have been generated and verified on a
new disposable SQLite database. A restored-copy upgrade rehearsal was blocked
by inconsistent historical migration order. No legacy or production database
was changed, and no legacy-data transfer was implemented.

## 1. Legacy `shop_*` model inventory

The tracked SQLite database contains the following legacy tables:

| Legacy table | Rows | Primary relation |
|---|---:|---|
| `shop_user` | 3 | Password and profile-bearing account |
| `shop_category` | 3 | Category owner and product parent |
| `shop_product` | 7 | Category parent |
| `shop_cart` | 2 | User parent |
| `shop_cartitem` | 1 | Cart and product parents |
| `shop_order` | 1 | User parent |
| `shop_orderitem` | 0 | Order and product parents |
| `shop_wishlist` | 7 | User and product parents |
| `shop_profile` | 3 | One profile relation per user |
| `shop_userprofile` | 3 | One profile relation per user |
| `shop_notification` | 2 | User parent |
| `shop_discountcode` | 1 | Standalone |
| `shop_loyaltypoints` | 2 | User parent |
| `shop_music` | 1 | Standalone |
| `shop_faq` | 1 | Standalone |
| `shop_feedback` | 5 | User parent |
| `shop_giftcard` | 0 | Optional user parent |
| `shop_loyaltypointhistory` | 0 | User parent |
| `shop_offer` | 0 | Standalone |
| `shop_pageview` | 0 | User and product parents |
| `shop_productimage` | 0 | Product parent |
| `shop_purchase` | 0 | User and product parents |
| `shop_returnrequest` | 0 | Order and user parents |
| `shop_review` | 0 | User parent; legacy table lacks product FK |
| `shop_smsmessage` | 0 | User parent |
| `shop_userpoints` | 0 | User parent |
| `shop_userpreference` | 0 | User parent |
| `shop_userpreference_preferred_categories` | 0 | Preference/category relation |
| `shop_userpreference_recommended_products` | 0 | Preference/product relation |
| `shop_userregistrationstatistic` | 0 | User parent |
| `shop_viewedproduct` | 0 | User and product parents |

Legacy foreign keys point to `shop_user`, `shop_category`, `shop_product`,
`shop_cart`, and `shop_order`. No orphan cart items, order items, or wishlist
rows were found in the readable local sample. The sample has one order with no
order items; the legacy purchase table is empty, so its line items cannot be
inferred.

## 2. Current model mapping

| Legacy source | Current destination | Planned transformation |
|---|---|---|
| `shop_user` | `users.User` | Preserve password hash, username, staff/admin flags, joined/last-login timestamps, and is-active state. Map phone and profile fields only where a current field exists. |
| `shop_category` | `catalog.Category` | Preserve ID, name and slug. Set `is_active=True`. Legacy category owner is not present in the current model and must not be inferred. |
| `shop_product` | `catalog.Product` | Preserve legacy ID mapping and category. Map price, stock and timestamps. Generate unique SKU and slug using explicit, reviewed prefixes. Legacy schema has no active flag, seller, currency or SKU; import as pending unless the owner approves otherwise. Legacy products have no seller relation and should remain platform-owned. |
| `shop_cart` | `cart.Cart` | Preserve ID mapping and `updated_at`; collapse to one cart per transferred user. |
| `shop_cartitem` | `cart.CartItem` | Map cart and product relationships, quantity and unique product/cart pairs. |
| `shop_order` | `orders.Order` | Preserve ID mapping and user. Preserve `total_price` as total. Do not treat it as goods subtotal or infer shipping/tax without approval. Map status and payment method explicitly. |
| `shop_orderitem` | `orders.OrderItem` | Map order/product IDs, quantity and price snapshots. Name snapshots come from the corresponding product at transfer time; do not fabricate seller names. |
| `shop_wishlist` | No current model | Preserve in an immutable transfer manifest until an approved wishlist model is implemented. Do not silently delete or count as transferred. |
| `shop_notification` | `notifications.Notification` | Map user and read state. Separate legacy `message`/timestamp from current title/kind fields. |
| `shop_profile`, `shop_userprofile` | No complete current field set | Preserve legacy records outside current tables during migration rehearsal. Map profile picture and phone only to approved current fields. |
| `shop_returnrequest` | `shipping.ReturnRequest` | Map order, user, reason and status with an explicit status vocabulary. No rows exist in the local sample. |
| `shop_review` | `reviews.Review` | Legacy source has no product foreign key. A row can only be recovered if product attribution is independently reconstructed; no rows exist locally. |
| `shop_order.tracking_number` | `shipping.Shipment` | Create a shipment only for an existing order. Preserve tracking number and address. Event/location history cannot be inferred. |
| `shop_purchase`, points, discounts, music, FAQs, gifts, offers, blog posts, feedback and SMS | No corresponding current core model | Preserve in the legacy archive until a matching approved model exists. |

Unmapped tables must remain untouched during migration and transfer. They must
not be dropped or represented as productively transferred data.

## 3. Historical migration recovery

Remote GitHub history provides partial historical source:

- Immediately before the legacy app was deleted,
  `34d500416f342dd51377434ae8fb096fba622e49` contains `shop/models.py` and
  only `shop/migrations/0001_initial.py`.
- Earlier GitHub commits contain `shop.0001_initial` and alternate 0002–0009
  source migrations. Commit `442a0ecd767df77be889371d9479079c3f4b8542`
  includes:
  `0002_alter_loyaltypointhistory_reason_returnrequest.py`,
  `0003_giftcard.py`, `0004_blogpost.py`,
  `0005_newslettersubscription.py`, `0006_profile_bio.py`,
  `0007_comment.py`, `0008_chatmessage.py`, and
  `0009_alter_product_created_at_and_more.py`.
- The exact migration ledger names applied to the local database are:
  `0002_auto_20241030_0851`, `0003_alter_user_bio`, `0004_purchase`,
  `0005_alter_wishlist_options_alter_wishlist_added_date_and_more`,
  `0006_user_is_verified`, `0007_user_verification_token`,
  `0008_alter_profile_user`, `0009_userprofile`,
  `0010_alter_userprofile_profile_picture`, `0011_cart_updated_at`,
  `0012_alter_orderitem_options_alter_orderitem_order_and_more`,
  `0013_alter_orderitem_options_alter_orderitem_order_and_more`,
  `0014_order_is_payment_required_order_payment_method`,
  `0015_alter_order_payment_status_userpoints`, `0016_product_view_count`,
  and `0017_faq`. GitHub has zero exact-path commit matches for these ledger
  names, so they cannot be reconstructed directly.

The exact 16 later migration filenames in the SQLite ledger have no matching
GitHub path history. Alternate 0002–0009 source chains are not evidence that
they are equivalent to those ledgered operations. The database ledger records
names and applied timestamps, not migration operation definitions; it is an
archaeological record, not an instruction to restore or replay the old `shop`
chain.

The missing `orders.0001_initial` and `users.0001_initial` files do not exist
in repository or remote commit history. They must be generated from the current
models and reviewed, not synthesized from the old schema.

## 4. Schema and relationship conflicts

- The local database has one duplicate email across `shop_user` (legacy IDs 1
  and 2); legacy user ID 3 has an empty email. The current
  `users.User.email` is unique, so these records cannot all be inserted
  unchanged into the target user table.
- Identity review outcome: both accounts are unverified. The legacy rows have
  `is_verified=False` and non-null verification tokens for IDs 1 and 2.
  Historical `shop/models.py` at commit
  `34d500416f342dd51377434ae8fb096fba622e49` identifies `is_verified` as the
  email-verification flag and describes token-based verification. A present
  token is not proof of verification. Neither account has a previously
  verified email according to available records.
- No reliable evidence establishes who owns the shared email. Matching email
  text, usernames, staff/superuser flags, activity state or login timestamps
  do not establish ownership. The legacy table does not enforce unique email,
  and no external verification evidence was available.
- Recovery disposition for both accounts: `PENDING_IDENTITY_REVIEW` in the
  recovery plan only; the database rows were not edited. Preserve both original
  IDs and related records. Do not merge, delete, rename or overwrite either
  account, or assign the shared email, until a human verifies ownership.
  Prevent shared-email password recovery from authorizing both accounts.
  No password-reset implementation was found in the current `users` or
  `config` Python modules, and no recovery behavior was changed; enforce this
  restriction before enabling recovery for transferred accounts.
- Once ownership is verified, retain the email only for that account; require
  the other owner to independently verify a replacement email. Never invent
  addresses. Keep unresolved accounts and dependent records restricted in the
  read-only source or protected staging; do not transfer to active users.
- Maintain an access-controlled audit mapping containing source account ID,
  original address, verification-evidence reference, reviewer, decision,
  timestamp and final mapping. Keep raw address/evidence out of Git and general
  reports.
- The third legacy account also has no email. Handle it through verified
  replacement or the same restricted holding path: the new unique-email
  constraint can store only one empty string. Do not fabricate an address.
- Account 1 is inactive and is related to one category/product, one cart with
  one item, one row in each profile table and one loyalty row; it has no order.
  Account 2 is active and is related to two categories/six products, one empty
  cart, five wishlists, one feedback row and one row in each profile table; it
  has no order. Both are marked staff/superuser in the legacy database, but
  privilege flags are not identity evidence and must not be copied without an
  approved access decision. There is no legacy seller table.
- Read-only relationship counts by legacy user ID:

  | User ID | Categories | Products through owned categories | Carts/items | Orders | Wishlist | Feedback | Other |
  |---:|---:|---:|---:|---:|---:|---:|---|
  | 1 | 1 | 1 | 1 / 1 | 0 | 0 | 0 | 1 loyalty row; one row each in both profile tables |
  | 2 | 2 | 6 | 1 / 0 | 0 | 5 | 1 | one row each in both profile tables |
  | 3 | 0 | 0 | 0 / 0 | 1 | 2 | 4 | 1 order; 2 notifications; 1 loyalty row; one row each in both profile tables |

- No legacy seller table exists. Category ownership is not proof of seller
  ownership. User IDs 1 and 2 have products through category ownership, while
  user 3 owns the legacy order; do not infer seller roles from this.
- Category slugs and wishlist user/product pairs are currently unique where
  required. Duplicate category slug and duplicate wishlist pairs were not
  detected.
- Legacy IDs do not conflict conceptually with current IDs, but current IDs
  can already exist when this database is used by the new application. Each
  transfer must use a deterministic `legacy_id -> current_id` map rather than
  assuming that preserving PK is sufficient.
- The legacy user table used Django password hashes. Hashes can be copied
  intact, but authentication behavior must be tested because the current custom
  user model changes table and app labels.
- Legacy product has no slug, seller, currency or SKU. Current Product requires
  slug and SKU and enforces unique values. Generate values only after collision
  checks, using a documented prefix and legacy ID.
- Legacy category has a legacy owner but current Category does not. It must not
  be assigned as a seller or staff owner.
- Legacy order lacks the current subtotal/tax/shipping breakdown. Preserve
  `total_price` as total; do not infer its decomposition without approval.
- Legacy order status and payment status values do not exactly match current
  status choices. The mapping table is required rather than raw string casting.
- The current app has a separate `Payment` model, but legacy orders have only
  payment-status/method fields and there is no legacy payment ledger or
  provider reference. Do not create synthetic payment records.
- Legacy orders contain tracking numbers but no shipment event history. Any
  shipment status/carrier mapping needs an explicit policy.
- Legacy user `is_verified`, staff/superuser flags, location and phone do not
  directly encode the current `role`, `country` and `phone` fields. Do not
  infer seller accounts or promote roles without an approved mapping.
- Legacy `shop_review` lacks product attribution. Legacy `shop_wishlist` has no
  current model. Both must be blocked or preserved instead of dropped.
- Legacy profile data has duplicate representations in `shop_profile` and
  `shop_userprofile`. Conflict resolution must prefer a recorded, deterministic
  field policy.

## 5. Current-app migration graph and verification

Django 5.2.20 generated current-model migrations:

- `users.0001_initial`
- `sellers.0001_initial`, `sellers.0002_initial`
- `catalog.0001_initial`, `catalog.0002_initial`
- `orders.0001_initial`, `orders.0002_initial`
- `cart.0001_initial`, `cart.0002_initial`
- `reviews.0001_initial`, `reviews.0002_initial`
- `messaging.0001_initial`, `messaging.0002_initial`
- `payments.0001_initial`, `payments.0002_initial`
- `notifications.0001_initial`, `notifications.0002_initial`
- `localization.0001_initial`
- `commissions.0001_initial`

Django split circular relationships into initial and add-field migrations.
The existing `shipping.0001_initial` dependencies now resolve to the real
`orders.0001_initial` and `users.0001_initial`; its operations were not changed.
`storefront` has no models. `commissions` is now registered and has a real
initial migration for the existing commission ledger. `advertising` remains
outside the current migration graph.

Follow-up commission policy: `Commission.commission_rate` has no implicit
default; the caller must supply the rate from an approved partner agreement.
An explicit 0% rate remains valid. Migration
`commissions.0002_alter_commission_commission_rate` removes the old implicit
5% default. This does not yet implement agreement records, payment eligibility,
refund reversals or settlement reconciliation.

Validation on a newly created disposable SQLite database passed: all built-in
and installed-app migrations applied, `manage.py check` passed,
`makemigrations --check --dry-run` reported no changes, SQLite
`integrity_check` returned `ok`, and `foreign_key_check` returned zero rows.
This validates a fresh schema only, not an upgrade of legacy SQLite or
PostgreSQL.

A second rehearsal copied `db.sqlite3` to a temporary SQLite database and ran
the current migrations there. Django stopped before applying anything with
`InconsistentMigrationHistory: Migration admin.0001_initial is applied before
its dependency users.0001_initial`. The old database records admin migrations
as applied before the new configured `AUTH_USER_MODEL` (`users.User`) existed.
The temporary copy was discarded; the source was not changed. Do not resolve
this by faking migration history. Treat the old database as a read-only source
and transfer data to a separately provisioned target database instead of
upgrading it in place.

The focused commission test suite passes with 4 tests, including explicit-rate
requirement, duplicate prevention, calculation and 0% handling.
`makemigrations --check --dry-run` reports no model changes. PostgreSQL testing
was unavailable because no connection configuration or `psql` was present.

Deployment migration execution is gated: `render.yaml` sets
`ETG_RUN_MIGRATIONS=false`, and `build.sh` runs migrations only when that
environment variable is explicitly `true`. No deployment or production
database migration was triggered.

Do not add empty migrations or manually record applied migration rows. Review
the generated migrations before committing them.

## 6. Safe legacy-data transfer

Use a separate, reviewed, rerunnable management command or ETL job after the
target migration graph is applied. It must not be embedded in migration
`RunPython` unless the owner explicitly approves that strategy.

Required behavior:

- Accept a source database and target database explicitly; never default to
  production.
- Run in dry-run mode first and produce a JSON manifest.
- Use `transaction.atomic()` on the target database.
- Use a mapping table or staging manifest for legacy-to-current primary keys.
- Preserve source IDs in target tables when the target is empty and the target
  constraints allow it; otherwise create deterministic mapped IDs.
- Insert in FK order: users, categories, products, carts, orders, order items,
  notifications, shipments and returns.
- Never overwrite a target record. Resolve existing identities by deterministic
  key rules or report a conflict.
- Do not invent or reassign seller profiles, wishlist data, payment records,
  product seller ownership or review product attribution.
- Do not alter or delete legacy `shop_*` tables during transfer.
- Mark each target record with a transfer source and legacy ID in an approved
  manifest or provenance field. Do not add a claim without an available field.
- The command should support `--dry-run`, `--apply`, `--verify`, and a source
  snapshot/checksum check.

## 7. Data protection and backup plan

Before any approved implementation run:

1. Stop or schedule writes to the source database.
2. Copy the SQLite database using the SQLite backup API or an equivalent
   consistent backup mechanism. Record SHA-256 and byte size.
3. Run `PRAGMA integrity_check` and `PRAGMA foreign_key_check` on the backup.
4. For PostgreSQL, take a provider snapshot or `pg_dump --format=custom`,
   restore it into an isolated database, and run representative integrity/count
   queries.
5. Preserve media files and the password-hash state with the database backup.
6. Keep the source snapshot, migration manifest and transfer manifest as
   separate immutable artifacts.
7. Test restore by creating a fresh database and application process against
   the restored copy before transfer rehearsal.

After transfer:

- Compare source and target counts for every mapped table.
- Compare FK reachability and PK mappings.
- Verify password login for a controlled test account only, never print hashes.
- Verify duplicate identities were excluded or resolved explicitly.
- Verify no target table gained unexpected rows.
- Verify every source ID was transferred, conflicted or listed as unmapped.
- Reject transfer if source checksum changed, target FK checks fail, or any core
  count exceeds a bounded approved delta.

## 8. Isolated test strategy

### SQLite rehearsal

- Create a disposable SQLite database outside `db.sqlite3`.
- Apply the complete generated migration graph.
- Run `showmigrations --plan`, migration plan and all focused tests.
- Restore a copied legacy database into a separate source fixture.
- Run the transfer command in dry-run mode.
- Run apply once, rerun apply, and verify that rerun creates no duplicates.
- Run `PRAGMA foreign_key_check` and compare manifests.
- Restore a clean copy and repeat the reheated transfer.

### PostgreSQL rehearsal

- Restore the PostgreSQL or SQLite-converted fixture into a disposable
  PostgreSQL instance.
- Apply the complete migration graph.
- Run PostgreSQL migration plan and constraints checks.
- Exercise the transfer command with explicit source/target database settings.
- Verify sequences, foreign keys, unique constraints, decimal values,
  timestamps, and primary-key mappings.
- Repeat with a clean restore and confirm idempotency.

### Required verification

- Authentication and password-login smoke tests.
- Category, product, cart and order FK tests.
- Duplicate-email conflict test.
- Wishlist and unmapped-record preservation test.
- Migration drift check.
- Shipping and return relation tests.
- No production credentials or customer values in test fixtures.

## 9. Exact remaining recovery sequence

1. Review generated migration files before committing them as code.
2. Gate the Render build so it cannot apply migrations automatically; do not
   deploy until the target and release plan are approved.
3. Obtain read-only production PostgreSQL access and confirm who owns backups.
4. Create checksummed SQLite/PostgreSQL backups and test restoration.
5. Provision a separate target database; do not upgrade the legacy database
   in place because of the applied admin-migration dependency conflict.
6. Both shared-email accounts currently remain pending identity review.
   Preserve source records and hold their dependent imports until human
   ownership verification; stop if ownership cannot be established.
7. Build a transfer manifest and rehearse import on disposable/restored SQLite
   and PostgreSQL targets.
8. Compare counts, FKs, PK mappings, authentication, and unmapped records.
9. Obtain separate explicit approval before production cutover or any writes.
