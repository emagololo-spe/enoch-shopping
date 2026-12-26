# ETG Master Architecture

## Architecture status

ETG is a strategic direction, not an operational multi-division platform yet.
The existing Enock Shopping Center Django application is the working
foundation. The current repository is a modular monolith with a server-rendered
marketplace and REST API.

## Current domains

- Identity: custom Django user model, session authentication.
- Marketplace: seller profiles, catalog, categories, cart and orders.
- Commerce support: payments, commissions package, shipping, reviews and
  messaging.
- Shared support: localization, notifications, advertising package and
  storefront.

`commissions` and `advertising` currently are not installed Django apps;
their models are not part of the configured migration graph.

## Intended boundaries

Keep identity, marketplace, business operations, payments, communications,
media and analytics as explicit modules with defined ownership and permissions.
Share a user identity only through controlled references. Keep payment records,
partner liabilities, ETG revenue and operational events distinct. Add API or
service boundaries only when ownership, scaling or reliability needs require
them.

## Current foundation blockers

- Current migrations now have a fresh SQLite baseline; only fresh-database
  schema creation has been validated.
- Legacy `shop_*` data has not been transferred.
- Production PostgreSQL status is unknown.
- Duplicate legacy user email and unresolved account-role mappings block safe
  import.
- MFA, audit logging, verified payment webhooks, object storage, production
  backups and incident response remain incomplete or unverified.

## Progressive roadmap

1. Migration and data preservation.
2. Identity, permissions, audit and deployment baseline.
3. Marketplace orders, seller operations and verified payment lifecycle.
4. Commission Exchange and business operations after approved rules.
5. POS, AI, education, media, logistics, international partnerships and
   infrastructure as separately scoped phases.

No division should be presented as operational until its services, approvals,
tests and production monitoring exist.


## Background worker monitoring
The Infrastructure Operations Centre reads the ETGWorkerHeartbeat registry. Workers report an opaque instance identifier, status and timestamps; sensitive hostnames, command arguments and secrets are not stored. A running heartbeat becomes stale after the configured freshness window. Missing heartbeats are reported as not reporting, never assumed stopped. The general-media scan worker is the first integrated worker. Other workers require explicit heartbeat integration before they can be represented as monitored.
