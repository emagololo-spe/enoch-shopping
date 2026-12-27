# ETG and Enock Shopping — Independent PWA Implementation

## Objective

Deliver two independently installable Android-friendly web applications:

- **ELEVATE TECHNOLOGIES GROUP (ETG):** group dashboard, Business OS, ETG staff
  access and ETG account profile.
- **Enock Shopping:** customer and seller marketplace, marketplace account,
  catalogue, cart and commerce workflows.

They may reuse the existing Django backend and approved shared services, but
must have separate product identities, browser origins, login sessions,
profiles, permissions, manifests, service workers and offline caches.

## Architecture choice

Use two HTTPS subdomains under a domain controlled by the owner. A shared Django
Render service can serve both hosts using host-based URL configuration. Do not
use only two routes on one hostname as the final security boundary: a root-scoped
PWA service worker and same-host session cookie are origin-scoped, not separate
product identities.

The actual hostnames are configurable and intentionally not guessed. The owner
must confirm or register a domain before production host routing is enabled.

## Authentication and permissions

- Leave Django session cookies host-only; never set the cookie domain to the
  parent domain or wildcard.
- Use HTTPS-only secure session cookies, HttpOnly and SameSite=Lax.
- ETG staff authorization remains server-side and independent of profile fields.
- Marketplace customer/seller roles do not grant ETG access.
- Logging in or out of one origin must not change the other origin's session.
- Never implement offline password validation or client-side privilege checks.

## PWA design

Each origin gets its own manifest, icons, app shell, root-scoped service worker,
offline page and versioned cache namespace. The ETG cache must not be able to
read or delete Shopping cache entries, and vice versa.

Offline support is deliberately limited:

- ETG: app shell and explicitly approved read-only dashboard shell. No offline
  approvals, financial operations, access-control changes or staff actions.
- Shopping: public cached catalogue and a local cart draft. No offline payment,
  stock reservation or confirmed order.
- Any future queued order intent remains visibly **Pending sync** until the
  server authenticates the user, checks current price and stock, applies
  idempotency, and accepts the order online.
- Never cache account pages, staff/admin pages, private messages, login/logout,
payment, checkout, order details or personal API responses.
- Clear user-specific local state on logout/account switch.

## Required verification

1. Separate login and logout sessions on the two origins.
2. Host routing and CSRF protection for both hosts.
3. ETG staff-only access tests and marketplace role-boundary tests.
4. Distinct PWA names, icons, manifests, service-worker scopes and caches.
5. Offline shell and offline recovery on Android Chrome.
6. Proof that sensitive endpoints are not cached.
7. Order queue idempotency and stock/price revalidation before any order-sync
   feature is enabled.

## Release gates

No production routing, DNS, custom-domain, migration or deployment change is
made automatically. The owner first confirms the domain and approves the
production setup. Until then, the current single-host app remains unchanged.

## Status

This document defines the approved implementation direction. Independent host
routing, app shells, manifests, service workers and offline storage are not yet
implemented. The domain decision is the remaining prerequisite for enabling the
two production origins; domain-independent tests and scaffolding can be built
before that decision.


## Implementation progress — host routing foundation

Status: **implemented in code; awaiting CI and domain setup**.

- Added optional `ETG_APP_HOST` and `SHOPPING_APP_HOST` settings. They are blank by default, so existing deployments keep their current routing.
- Added host-routing middleware. When configured, the ETG host uses the existing ETG root dashboard and the Shopping host uses the marketplace homepage at `/`.
- Added a dedicated Shopping URLConf while retaining the existing shared API, health and admin URL patterns.
- Added tests for both host roots and for the default host-only session-cookie policy.
- No DNS, domain purchase, production environment variables or deployment changes have been made.

Next: verify the host-routing tests in CI, then implement independent root-scoped manifests/service workers with a strict static-shell cache allowlist. Private account, admin, API, order, message and payment responses must remain network-only.


## Host-routing regression tests — 2026-12-27

Added discoverable Django tests in `storefront/test_host_routing.py` for:

- ETG host selection of `config.urls`.
- Shopping host selection of `config.shopping_urls`, including a host with an HTTPS port.
- Unconfigured host retaining the default URLConf.
- Shopping root resolving to the marketplace homepage rather than the ETG dashboard.
- ETG root continuing to resolve to the ETG dashboard.
- Django session cookies remaining host-only (`SESSION_COOKIE_DOMAIN` unset).

The tests are placed inside the installed `storefront` app so Django's normal test discovery includes them. CI for the new test commits has been triggered; the final result must be checked before this host-routing layer is marked verified.

Important boundary: URLConf separation is not a separate user database or independent authentication backend. Host-only browser sessions provide origin separation when the two HTTPS hostnames are actually configured. ETG authorization must still be enforced by server-side staff permissions. No custom domain, DNS, Render environment variable, deployment or production database was changed.


## Independent PWA shell implementation — 2026-12-27

Status: **domain-independent code added; CI and browser verification pending**.

- Added separate ETG and Enock Shopping web manifests and distinct SVG app icons.
- Added a root-scoped `/service-worker.js` response. The worker selects a separate cache namespace and offline fallback according to the configured Shopping hostname.
- Service workers cache only their own offline fallback and same-origin static assets. Navigations are network-only; the worker never stores HTML responses, API data, accounts, staff pages, orders, messages, checkout or payment responses.
- Shopping service-worker registration remains disabled until `SHOPPING_APP_HOST` is configured. ETG uses the default ETG worker on the ETG host.
- Offline pages clearly state that no private dashboard data is available offline and that a Shopping cart is not an order or stock reservation.
- Added host-isolation tests for worker selection, cache namespaces, root scope headers and Shopping registration gating.

Release limitations: separate installation and offline behaviour still require two configured HTTPS hostnames, static collection, passing CI, and Android Chrome/browser verification. The SVG icons and manifest metadata are scaffolding, not proof of installability. No domain, DNS, environment variables or production deployment were changed.


## ETG workspace access boundary — 2026-12-27

The ETG group dashboard and ETG account profile now require Django staff authorization. A normal marketplace customer or seller account cannot open the ETG workspace merely by being authenticated. Added regression tests for both view guards. Marketplace pages retain their own normal customer/seller access rules.


## Follow-up security hardening — 2026-12-27

- The ETG dashboard and ETG account profile are now staff-only. Marketplace customer/seller authentication alone does not grant access to the ETG group workspace.
- Shared storefront templates choose the Shopping manifest only on the configured Shopping host; otherwise they use the ETG manifest. The root service worker is registered on secure origins and selects its own host-specific cache namespace.
- Service-worker static asset cache writes are awaited within the fetch handler, avoiding a late `waitUntil` lifecycle call.
- The host-dependent service-worker script response now uses `Cache-Control: no-store` and `Vary: Host` so intermediaries should not reuse one application's worker script for the other hostname.
- Regression tests cover non-staff denial for ETG dashboard/profile and host-specific worker headers.

CI remains the release gate. Separate hostnames, staff account provisioning and real-device installation/offline verification are still pending.

## Dedicated ETG staff sign-in — 2026-12-27

Status: **implemented in code; CI verification pending**.

- Added a separate ETG staff sign-in route at `/etg/login/` and a dedicated group-branded sign-in page.
- The form accepts an ETG staff username or email address and authenticates through Django's standard session authentication.
- The form rejects marketplace-only customer/seller accounts. ETG dashboard and group profile redirect unauthenticated visitors to this ETG sign-in route.
- Existing marketplace sign-in and public registration routes remain unchanged.
- Added regression tests for staff sign-in, email-based sign-in, customer denial, and protected-page redirects.
- The ETG profile now describes the dedicated staff sign-in and separate group profile accurately.

Important architecture boundary: ETG and Shopping still share the Django user table and password identity records. The separate login page and staff-only authorization separate the workspace experience, not the underlying identity database. Host-only cookies provide independent browser sessions only after the two HTTPS hostnames are configured. Staff accounts must be provisioned by an authorised owner; public marketplace registration never grants ETG staff status.

Next: verify the new authentication tests in CI, then add an owner-controlled staff onboarding workflow with invitation expiry, one-time token hashing, explicit staff approval and audit history. Do not expose an ETG public registration form or automatically promote marketplace users.


## Marketplace registration privilege-boundary regression tests — 2026-12-27

Added tests proving that public API registration always creates a normal marketplace customer even if a client submits forged `role=admin`, `is_staff=true` or `is_superuser=true` fields. The public registration endpoint explicitly assigns the customer role, and the user serializer keeps role and verification flags read-only. The test suite now protects this boundary against accidental future changes.

This does not create ETG staff accounts. ETG staff must be created by an authorised owner through a separate, audited onboarding workflow. CI for the newest commit must pass before this security boundary is considered verified.


## ETG access-control CI correction — 2026-12-27

The first full CI run after enforcing staff-only ETG dashboard/profile access
found older dashboard tests still authenticating ordinary customer accounts or
requesting the protected dashboard anonymously. The application-level
authorization checks behaved as intended; those tests were updated to use
staff fixtures where they inspect ETG dashboard content and to expect the
dedicated ETG login redirect for anonymous/customer requests.

The ETG profile separation tests now use a staff-enabled account while
continuing to assert that its marketplace role remains CUSTOMER. The
delivery-KPI dashboard test now authenticates an ETG staff account as well.
This is test alignment, not a relaxation of the staff-only access rule.

Verification status: Django system check and migration checks passed on the
previous CI run. The updated automated suite is running against the latest
test commits; do not mark the security change verified until that run passes.
