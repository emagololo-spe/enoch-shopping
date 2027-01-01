# ELEVATE TECHNOLOGIES GROUP (ETG)

Enock Shopping Center is ETG's first commerce product and an integrated division of the wider group platform. This repository is evolving from the marketplace foundation into the shared ETG Business OS and product ecosystem. The goal is one connected platform for group administration, identity and access, finance, operations, monitoring, quality assurance and independently managed product divisions.

Founded by Enock, Elevate Technologies Group (ETG) is built around the promise “Building Technology. Connecting Africa. Empowering the World.” The marketplace remains a distinct customer-facing product, while reusing ETG's shared services. ETG's central platform should also help authorised developers detect application errors, explain them, propose corrections, add regression tests and verify fixes through GitHub Actions before approved releases. The live application must not execute arbitrary code or silently change production systems.

## Included now

- Responsive Enock marketplace storefront
- Product catalog, categories and search
- Individual C2C and business/B2C seller profiles
- Seller verification flag
- Customer registration, login, logout and account
- Local wishlist
- Local shopping cart
- Authenticated checkout
- Inventory validation and stock deduction
- Orders and order history
- Product reviews API
- Buyer/seller messaging API foundation
- Countries and currency-rate API foundation
- Payment model/API foundation
- Shipping zones and shipment tracking API foundation
- Render deployment configuration
- WhiteNoise production static files
- Optional demo data command

## Run in GitHub Codespaces (recommended)

Open this repository in GitHub Codespaces. The devcontainer automatically installs
`requirements.txt`, starts Django on port 8000, forwards the port privately and
opens the forwarded application in the browser.

The Codespaces startup script uses a separate ignored SQLite database named
`.local-dev.sqlite3`. Its migrations are local to that Codespace and do not
touch Render or any production database. Startup output is written to
`/tmp/etg-django.log`.

If the browser does not open automatically, open the Codespaces **Ports** tab,
find port **8000**, and choose **Open in Browser**. Do not browse to
`0.0.0.0:8000`; that is the server bind address, not the browser URL.

To start manually in a Codespaces terminal:

```bash
bash .devcontainer/start-dev-server.sh
```

For a traditional local computer, create a virtual environment and install
dependencies with `pip install -r requirements.txt`, configure a disposable
development database, then run Django on `127.0.0.1:8000`. Do not run
`makemigrations` or migrations against a production database as part of local
setup. Production database recovery and migration require a verified backup,
rehearsal and explicit approval.

## API

- `/api/users/`
- `/api/sellers/`
- `/api/catalog/products/`
- `/api/catalog/categories/`
- `/api/cart/`
- `/api/orders/`
- `/api/reviews/`
- `/api/messages/`
- `/api/localization/countries/`
- `/api/localization/rates/`
- `/api/payments/`
- `/api/payments/cod/declarations/` (authenticated assigned-courier cash declaration; not payment confirmation)
- `/api/admin/group-finance/cod-deposits/` (Finance deposit recording; requires configured approved destination alias)
- `/api/admin/group-finance/cod-reconciliations/` (Finance queue and reconciliation submission)
- `/api/admin/group-finance/cod-reconciliations/{id}/approve/` and `/reject/` (Finance supervisor decisions)
- `/api/shipping/`

## Render

The included `render.yaml` defines the web service and PostgreSQL database. The build script installs dependencies, checks dependency consistency and migration drift, then collects static files. It does not create migration files. Database migrations run only when `ETG_RUN_MIGRATIONS=true`; the Render Blueprint keeps this disabled by default. Review the migration plan, verify a restorable backup and approve a controlled release before enabling any production migration.

For production, configure a real payment provider, object storage for product images/media, email/SMS/WhatsApp providers, courier integrations, domain/DNS, monitoring, backups and marketplace legal/tax rules.

## Important production note

This repository is a substantial marketplace foundation, not a claim that every external service is already live. Payment gateways, KYC/identity verification, AI providers, courier APIs, tax engines and country-specific compliance must be connected with their respective credentials and commercial/legal configuration.


## Production commerce phase added

- Seller Center dashboard endpoint: `/api/sellers/dashboard/`
- Payment initialization abstraction: `/api/payments/initialize/`
- Refund request workflow: `/api/orders/<id>/request-refund/`
- Return request API: `/api/shipping/returns/`
- Shipment tracking API
- Notification API
- International currency conversion endpoint
- Country tax-rate field
- Admin operations dashboard: `/api/admin/dashboard/`
- Expanded order pricing fields: subtotal, shipping fee, tax and total

### Real provider integrations

The application now has provider-neutral interfaces, but live money movement must be connected to licensed/approved providers and credentials. Do not treat the placeholder/manual payment provider as a production payment gateway.

Recommended integration layers:
- Payment gateway adapter
- Mobile-money adapter
- Card processor
- Courier adapter
- Email/SMS/WhatsApp notification adapter
- Currency-rate provider
- Tax/compliance provider
- Identity/KYC provider

These adapters should be configured per country and enabled only after testing, legal review and provider approval.

## Payment and DHL integrations

The production-commerce layer now includes provider adapters for:

- **MTN MoMo Uganda** collections and transaction-status checks. Configure `MTN_MOMO_*` variables. MTN's Uganda Open API provides RequestToPay/collection and transaction-status capabilities.
- **Airtel Money** collections using the Airtel Africa Developer Portal. Configure `AIRTEL_MONEY_*` variables and use the country-specific application credentials issued by Airtel.
- **International cards** through a Stripe-compatible PaymentIntent architecture. Configure `STRIPE_SECRET_KEY`; card details stay with the processor rather than Enock's database.
- **DHL Express MyDHL** shipment tracking. Configure `DHL_API_*` and `DHL_ACCOUNT_NUMBER` for an active DHL Express customer account.

New endpoints include:

- `POST /api/payments/initialize/` with `provider=card|mtn_momo|airtel_money`
- `POST /api/payments/{id}/refresh-status/`
- `POST /api/payments/webhooks/{provider}/`
- `POST /api/shipping/shipments/{id}/refresh/`

Provider credentials are deliberately excluded from source control. Live activation still requires the provider's onboarding, business/compliance approval and production credentials.


## Cybersecurity and Digital Trust

The restricted Cybersecurity Operations Centre is available at `/business-os/cybersecurity/`. It provides read-only, role-scoped visibility into staff access governance, privileged-account counts, pending invitations and recent access changes. Cybersecurity supervisors can review the latest audited access events; viewers receive aggregate metrics only.

This is an access-governance oversight feature, not an intrusion-detection system, vulnerability scanner, penetration test, or proof of security. Independent identity-provider, hosting, repository and application monitoring remain necessary. The control baseline is aligned as a development reference with the stable OWASP ASVS 5.0.0; ETG has not been independently assessed or certified against it. See [`docs/ETG_CYBERSECURITY_OPERATIONS_STANDARD.md`](docs/ETG_CYBERSECURITY_OPERATIONS_STANDARD.md) for the defensive control baseline, incident-response workflow and release gates.


## ETG Black Site — owner-only cybersecurity workspace

A proposed confidential cybersecurity operations workspace is specified in [`docs/ETG_BLACK_SITE_CYBERSECURITY_ARCHITECTURE.md`](docs/ETG_BLACK_SITE_CYBERSECURITY_ARCHITECTURE.md). The first read-only dashboard slice is now present at `/business-os/black-site/`. It reuses the existing access-control event ledger and requires an exact owner ID plus a recent server-side MFA session assertion. The feature is disabled by default. The repository does not yet wire a trusted MFA flow to issue that assertion, so the route remains inaccessible until that integration is completed and reviewed. CI tests have been authored but not run here. Full telemetry ingestion, incident/evidence workflows and independent security review remain outstanding. The existing `/business-os/cybersecurity/` workspace remains the current access-governance oversight feature.


## ETG remote camera monitoring

The owner-only remote camera monitoring architecture is documented in
`docs/ETG_REMOTE_CAMERA_MONITORING_ARCHITECTURE.md`. It covers ETG office
premises and designated staff working areas, with privacy notices, no covert
monitoring, no audio by default, private camera networking, MFA-gated live
sessions, audited PTZ controls and optional recording subject to retention and
legal review.

**Current status:** architecture and integration plan only. No camera hardware,
provider, gateway, stream, recording store, credentials, camera models,
migrations or production settings have been connected. The feature remains
unavailable until device inventory, privacy review, secure gateway selection
and tested owner-only integration are complete. Never commit camera credentials
or expose raw RTSP/ONVIF endpoints publicly.


## ETG AI assistants

The target multi-assistant platform, security boundaries, Enock Shopping isolation, delivery phases and release gates are documented in [`docs/ETG_AI_ASSISTANTS_ARCHITECTURE.md`](docs/ETG_AI_ASSISTANTS_ARCHITECTURE.md). This is currently a specification only; AI providers and executable assistant workflows are not connected or enabled.


### ETG AI Control Centre (initial safe slice)

The `ai_assistant` app now includes a reviewed 12-role assistant registry and an owner-only, fail-closed registry dashboard at `/business-os/ai/`. It is disabled by default. To expose the registry in a non-production test environment, configure `ETG_AI_CONTROL_CENTRE_ENABLED=true` and `ETG_AI_CONTROL_OWNER_USER_ID` to the exact Django user primary key for the owner. Do not enable this until the account and MFA controls have been reviewed. The dashboard lists roles and boundaries only; it does not connect providers or activate agents. Tests are authored but have not yet been executed.
