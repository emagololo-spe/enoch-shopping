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

## ETG as one integrated platform

Enock Shopping Center is the first commerce product and a core division inside
ETG. It is not intended to become a separate, disconnected system. ETG should
provide the shared identity, navigation, permissions, audit, configuration,
monitoring, support, analytics and administration capabilities used by its
products. The marketplace remains a distinct product experience and domain,
but is operated through shared ETG foundations and controlled service
boundaries.

The intended relationship is:

- **ETG Group Platform:** central Business OS, identity/access control,
  audit/compliance, product registry, system health, release quality,
  monitoring, support and group reporting.
- **Enock Shopping Center:** marketplace product integrated with the group
  platform for identity, finance/commissions, payments, notifications,
  logistics, media safety, customer support and operational reporting.
- **Other ETG products:** independently scoped divisions that reuse approved
  shared services rather than copying or duplicating them.

### Built-in application quality and repair workflow

ETG should continuously help its owner and authorised developers find and
correct application mistakes. The quality workflow is:

1. **Detect:** run Django system checks, migration-drift checks, automated
   tests, dependency/security checks and deployment health checks in CI.
2. **Explain:** report the failing component, check/test name, safe error
   summary, affected release/commit and suggested next action.
3. **Prioritise:** classify issues by security, data integrity, customer impact,
   availability and maintainability.
4. **Correct:** propose a minimal code/configuration fix, add a regression test,
   and preserve a reviewable change history.
5. **Verify:** rerun the relevant tests and full CI checks; only mark a fix
   verified when the checks pass on the exact branch commit.
6. **Release safely:** require authorised review and an approved deployment;
   apply database migrations through a controlled release process.

The live application must not execute arbitrary shell commands, edit source
files, alter production data or deploy its own fixes from a web request.
Automated suggestions and safe diagnostics may be available in the Business OS;
code changes must go through version control and CI, with human approval for
production-impacting actions. Never expose secrets, customer data, raw
environment values, private storage paths or sensitive stack traces in
diagnostic reports.

### Current quality-control baseline

- GitHub Actions is the source of truth for repository checks and test results.
- Django system and migration consistency checks are part of CI.
- Application-level health endpoints report service availability only; they
  must not be mistaken for a full correctness or security assessment.
- The next platform milestone is a central ETG Application Health and Quality
  Centre that consolidates approved CI results and safe runtime checks without
  granting the web application code-execution privileges.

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


## Separate ETG and Enock Shopping profiles — 2026-12-26

ETG Group identity and Enock Shopping marketplace profiles are separate records and experiences.

- Shared authentication may let a person sign in once, but it does not merge their profile data or permissions.
- `users.ETGAccountProfile` stores group-level display name, position, division, biography, language and time-zone preferences.
- Marketplace customer identity, seller/store profile, orders, delivery details, wallet and commission records remain in their existing marketplace domains.
- ETG group staff and administrator access is granted through the existing controlled access-management process; editing an ETG profile does not grant privileges.
- The ETG dashboard account links now point to `/etg/account/`; the existing `/account/` route remains the Enock Shopping profile experience.
- The new ETG profile page is sign-in protected and only edits the current user's ETG profile. It does not edit the marketplace role or customer/seller records.


## Marketplace brand relationship
Enock Shopping retains its own marketplace name, visual identity, customer and seller
profiles, catalogue, orders and commerce workflows. Its shared site shell identifies
it as an Elevate Technologies Group (ETG) company. ETG group identity and permissions
remain separate from marketplace customer/seller identity.
