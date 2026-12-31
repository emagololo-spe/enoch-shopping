# ETG Database Architecture

## Current implementation

- Django modular monolith.
- SQLite is the local fallback; `DATABASE_URL` selects the configured
  production database, and Render declares managed PostgreSQL.
- Custom `users.User` is the configured authentication model.
- Current app data ownership is separated across users, sellers, catalog,
  cart, orders, reviews, messaging, localization, payments, shipping and
  notifications.
- Current migrations were generated from installed models and successfully
  applied to a new disposable SQLite database.
- Legacy `shop_*` schema remains in tracked `db.sqlite3`; it has not been
  migrated or imported. Production schema is unknown.

## Relationship ownership

- `User` is the identity root.
- `SellerProfile` belongs to one `User`.
- `Product` belongs to one category and optionally to a seller; null seller
  means platform-owned.
- `Cart` belongs to one user; cart items reference products.
- `Order` belongs to a user; order items reference products.
- Payment is one-to-one with order; shipment is one-to-one with order.
- Reviews relate user and product; messages relate buyer, seller, product and
  sender; notifications relate to a user.
- Localization countries and currency rates are reference data.

## Migration status and rules

- Current-app migrations: generated and fresh-SQLite validated.
- Existing legacy SQLite upgrade: rehearsal was blocked before changes by
  `admin.0001_initial` being applied before its current dependency
  `users.0001_initial`. Do not upgrade the legacy database in place or fake
  migration state; use a new target and a separate data transfer.
- Production PostgreSQL: not inspected or tested.
- Do not use the old `shop` migration ledger as proof that new app schema
  exists.
- Keep schema migration and business data transfer separate.
- Do not fake migration state, drop legacy tables, or apply production changes
  without restored backups and approval.

## Target operating model

Use PostgreSQL as the production relational database, managed migrations,
explicit ownership, strict FK/unique constraints, and separate migration and
data-transfer plans. Keep the modular monolith until a concrete scaling need
justifies service separation. Store uploaded media outside ephemeral app
filesystem for production; the current project documents this as pending.
