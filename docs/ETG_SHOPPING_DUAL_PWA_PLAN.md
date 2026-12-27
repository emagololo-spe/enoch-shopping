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


## ETG staff invitation design — implementation specification

This section defines the next staff-onboarding increment. It is a design specification only; no invitation model or database migration has been added.

### Security and account rules

- Only an authenticated ETG owner (Django superuser) may issue or revoke an invitation. Staff status alone is not sufficient.
- Invitations are addressed to one normalized email address and one approved ETG division/role. The invite cannot grant superuser status or Django permission flags.
- Generate a cryptographically random, high-entropy bearer token. Persist only a SHA-256 digest; never store or log the raw token.
- Invitation records need issuer, normalized email, division, role, created time, expiry, consumed time, revoked time, and token digest. The digest must be unique. Keep an append-only audit record for issue, revoke, expiry handling, acceptance and activation.
- Acceptance must lock the invitation row inside a database transaction and re-check digest, expiry, revocation and consumption immediately before changing account state. This prevents concurrent reuse.
- Use a short configurable expiry (default proposal: 72 hours), single use, and rate-limit token attempts. Return generic invalid-link errors so the endpoint does not disclose whether an email has an invitation.
- Do not email passwords. The invitee sets their own password using Django password validators; use a trusted email-delivery provider before enabling email dispatch.

### Existing-account protection

- If the email has no account, acceptance may create an inactive, unprivileged account first, then activate it only after all acceptance checks succeed.
- If the email already belongs to a marketplace customer or seller, do not silently convert or elevate that account. Require the invitee to authenticate to that existing account, verify that its email matches the invitation, and explicitly accept. Preserve the marketplace role and seller/customer data.
- Never turn an existing account into a superuser. Invitation acceptance may set is_staff=True only after a valid owner-issued invitation has been accepted. Assign only the invited ETG division group.
- The invitation must not be accepted by an authenticated user whose verified email differs from the invited address.

### Operational workflow

1. Owner creates an invitation from the ETG access-control centre.
2. System stores token digest and audit event; raw link is shown once or sent through configured email service.
3. Invitee opens the acceptance page, authenticates or sets a password, and confirms the invitation.
4. Server atomically consumes the invitation, activates the account as staff, assigns only the invited division role and writes an audit event.
5. Owner can review invitation status and revoke any unused invitation.
6. Revocation and role removal are audited; account deactivation remains a separate owner-controlled action.

### Rollout gates

- Add model and migration only after the current test suite is green.
- Add tests for owner-only issuance/revocation, invalid/expired/revoked/used tokens, token hashing, email mismatch, existing marketplace-account preservation, no superuser escalation, concurrent single-use acceptance, password validation and audit completeness.
- Keep invitation delivery disabled until a verified email provider is configured. In development, expose the generated link only to the owner through a clearly marked local-only flow.
- Keep ETG login, marketplace login, and host-scoped sessions separate. A separate invitation does not by itself create an independent user database.


## ETG staff invitations — implementation progress (2026-12-27)

Implemented on branch `solid-invention`:

- Added `ETGStaffInvitation` and append-only `ETGStaffInvitationEvent` models with unique SHA-256 token digest, normalized email, division, role, issuer, expiry, acceptance and revocation fields.
- Added migration `0006_etg_staff_invitations.py`.
- Added owner-only service functions to issue, revoke and accept invitations. Raw high-entropy tokens are returned only at issuance; only their digest is persisted.
- Acceptance requires an authenticated active account with a verified email matching the invitation. It uses a database transaction and row lock, preserves the existing marketplace role, never grants superuser status, activates only `is_staff`, and assigns only the invited division group.
- Added the owner access-centre invitation form, pending invitation list and revocation action. The one-time token is shown to the owner in the issuance response; no automatic email provider is configured.
- Added a signed-in invitation acceptance form where the invitee submits the token in a POST body rather than placing it in a URL.
- Added service and page tests for hashing, owner-only issuance, email matching, verified email, single-use acceptance, expiry, revocation, division scoping, marketplace role preservation and immutable audit events.

Security limitation: the invitee must already have an account and must verify its email before accepting. The invitation flow does not create accounts or send email. This avoids silently creating or elevating accounts before identity is established. The new migration must be applied in the development Codespace before testing these pages. Do not apply it to production until the full CI suite passes and deployment is explicitly approved.

Verification: the previous baseline CI suite passed on commit `11d3450da06075ad886ae7e72d8a6dbcb12dd0c0`. Migration checks passed on commit `ccb03eb15226d243f2a3321973e2650c1f637cf3`; the complete invitation implementation is awaiting its own CI result.
- Follow-up hardening: successful invitation issuance now uses Post/Redirect/Get, preventing a browser refresh from repeating the creation POST. The raw token is handed to the first redirected GET through a short-lived session value and removed from the session when displayed; a subsequent refresh does not display it again. A regression test checks the redirect, one-time display, and single invitation record.
- Added persistent invitation-attempt throttling: up to 10 POST attempts per network address in a 15-minute rolling window. Only an HMAC digest of the server-provided remote address is stored; raw IP addresses and submitted tokens are not recorded. Attempts older than 24 hours are pruned during new submissions. Requests over the limit receive HTTP 429 with a wait message.
- Remaining before production consideration: concurrency tests against PostgreSQL, full CI verification for the latest commits, and a configured secure invitation-delivery process.

### ETG profile permission-boundary hardening (2026-12-27)

- ETG self-service profile forms may update display name, job title, biography, language and time zone only.
- A user-supplied division value is ignored. The profile now displays division labels derived from server-controlled ETG division groups; global ETG administrators see the full division list.
- Regression tests verify that a staff user cannot assign themselves a division by editing their profile and that only a granted division is displayed.
- This is a display/authorization clarity improvement; actual endpoint authorization continues to rely on `has_division_access` and scoped group checks, not profile text.
 The token display remains a development/owner handoff, not an email workflow.
