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


## Independent ETG and Enock Shopping applications — 2026-12-27

### Product decision

ETG and Enock Shopping are separate installable products, not two skins over one
shared profile. Each product must have its own application name, icon set, login
entry point, profile experience, navigation, permissions and offline cache.
The products may use the same Django deployment and approved shared services,
but must not share browser authentication state across their production origins.

### Target origins

- ETG: `https://etg.<owned-domain>/`
- Enock Shopping: `https://shop.<owned-domain>/`

The actual domain is intentionally not hard-coded. The owner must confirm an
owned domain or choose/register one before the production host-routing and DNS
configuration is activated. Both hostnames can point to the same Render web
service. They must be listed explicitly in `ALLOWED_HOSTS` and
`CSRF_TRUSTED_ORIGINS`.

### Authentication isolation

- Keep Django session cookies host-only: do not set `SESSION_COOKIE_DOMAIN`
to the parent domain or a wildcard.
- Keep `SESSION_COOKIE_SECURE=True` in production, `HttpOnly=True`, and
`SameSite=Lax` unless a separately reviewed flow requires otherwise.
- A login to ETG must not silently create a Shopping login, and vice versa.
- ETG access continues to require explicit staff/group authorization. An ETG
profile is not an authorization grant.
- Marketplace customer and seller permissions remain independent of ETG staff
roles. Shared user identity references, where needed, do not imply shared
privileges.
- Do not store passwords, session identifiers, access tokens, payment secrets,
or sensitive profile data in service-worker caches, localStorage or IndexedDB.

### Installable app requirements

Each origin will expose its own root-scoped web app manifest and service worker:

| Capability | ETG app | Enock Shopping app |
|---|---|---|
| Application identity | ELEVATE TECHNOLOGIES GROUP | Enock Shopping |
| Start page | ETG dashboard/login | Marketplace home/login |
| Profile | ETG account profile | Customer/seller account |
| Offline shell | ETG navigation and safe read-only dashboard shell | Marketplace navigation and public catalogue shell |
| Offline changes | No privileged administration; local drafts only where explicitly supported | Local cart draft and queued order intent only |
| Sensitive operations | Require server connectivity | Checkout, payments, stock confirmation and order acceptance require server connectivity |

Installability requires HTTPS, a valid manifest, appropriate icons, a service
worker served from the app origin with root scope, and an offline fallback.
The two service workers must use distinct cache names and must never delete or
read the other product's cache.

### Offline and synchronization rules

- Cache only versioned application-shell assets and explicitly approved public
GET responses. Use network-first or no-store handling for account and API data.
- Never cache login, logout, account/profile, staff/admin, Business OS APIs,
payment, checkout, order detail, private messages or personal data responses.
- Public product browsing may show clearly dated cached data while offline.
- A local cart is a draft, not a reservation of inventory or a confirmed order.
- If an order-intent queue is later enabled, display **Pending sync** until the
server re-authenticates the user and validates current price, stock, delivery,
fraud controls and idempotency. Never claim an order or payment succeeded
offline.
- Mobile-money, card payments, refunds, wallet transfers, staff approvals,
role changes and financial actions are online-only.
- Provide a visible online/offline indicator and a last-updated timestamp for
cached data. Clear user-specific local state on logout and account switch.

### Implementation sequence and release gates

1. Confirm the production domain and the exact ETG and Shopping hostnames.
2. Add host-based URL routing with separate ETG and Shopping URL configurations;
keep the current single-host development experience unchanged until both host
values are configured.
3. Add separate login entry points, app shells, manifests, icons and root-scoped
service workers. Keep current account/profile models and permissions separate.
4. Add offline shell and public catalogue caching with explicit cache allowlists.
5. Add IndexedDB cart drafts and robust online reconciliation only after
server-side idempotency and stock/price validation tests exist.
6. Verify independent cookies, CSRF, login/logout, account switching, service
worker scope, cache isolation, offline fallback and online recovery in automated
tests and on Android Chrome.
7. Configure DNS and Render custom domains only after the owner approves the
domain. Do not change production routing or deploy automatically.

### Current status

- Separate ETG and marketplace profile records/experiences: implemented in the
existing application, but they are not yet separate browser authentication
boundaries.
- Host-only Django session-cookie policy: current settings do not set a shared
cookie domain; keep that default.
- Independent host routing, login shells, manifests and service workers: planned,
not yet implemented.
- Offline caching, IndexedDB cart drafts and synchronization: planned, not yet
implemented.
- Production DNS/custom domains and Android installation verification: blocked
until the owner confirms the domain and approves deployment.

### Acceptance tests before release

- Logging into ETG does not authenticate the Shopping origin.
- Logging into Shopping does not authenticate the ETG origin.
- Logging out of either app leaves the other app's session unchanged.
- A normal marketplace customer cannot open ETG Business OS pages by changing
URLs or editing local browser state.
- A cached offline page never presents stale data as a successful payment,
confirmed order, completed staff action or current stock guarantee.
- The two PWAs install with different names/icons and their service workers
control only their own origin.
- Reconnecting safely syncs eligible drafts once; duplicate submissions do not
create duplicate orders.
