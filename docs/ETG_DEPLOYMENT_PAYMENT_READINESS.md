# ETG deployment and payment readiness checklist

**Status:** preparation only — 2026-12-30  
**Target branch:** `solid-invention`  
**Production deployment:** not authorised or performed  
**Live-money processing:** disabled by default

This checklist is the handover point for completing payment onboarding and deployment. A code change or a green CI run does not mean that a provider account is activated or that production is safe to launch.

## Payment code changes in this pass

- Confirmed provider failures can be retried through a new audited attempt with a fresh transaction reference; pending/unknown outcomes cannot be blindly retried.

- Stripe PaymentIntent amounts are converted using Stripe currency minor-unit rules. UGX and ISK use Stripe's documented two-decimal backwards-compatibility representation and only whole currency units are accepted.
- Stripe status can be retrieved server-to-server and is matched against the stored ETG reference, exact amount and currency before an order is marked paid. If PaymentIntent creation times out after Stripe accepted it, a metadata search can recover the intent without blindly creating another; Stripe Search is eventually consistent, so an empty result remains unresolved and must be checked again later.
- Stripe live API keys are disabled unless `ETG_LIVE_MONEY_ENABLED=true`; test keys remain available for sandbox work.
- New payment attempts no longer copy provider payloads wholesale into Payment metadata. Terminal success/failure updates also discard legacy raw provider payloads, tokens and the no-longer-needed card client secret. While a card payment is pending, only its checkout client secret is retained for the authenticated buyer.
- MTN collection results retain only a transaction reference and a short status label; the raw collection response is not saved.
- Airtel Money remains fail-closed until the current approved Uganda merchant API contract and webhook/status verification are available.
- Stripe webhook events are signature-verified with a 300-second tolerance, exact PaymentIntent/reference/amount/currency matching and terminal-state duplicate protection. MTN and Airtel callbacks remain fail-closed until their provider-specific authentication and replay controls are implemented.
- Seller, courier and payroll disbursements remain evidence-based/manual. No real payout API is enabled.

## Secrets and environment configuration

Never commit credentials or paste them into source code, chat, screenshots or logs. Add secrets only in the hosting provider's private environment settings.

### Shared production configuration

- `SECRET_KEY`: unique, private production Django secret.
- `DEBUG=False`.
- `DATABASE_URL`: the intended persistent PostgreSQL database connection.
- `ALLOWED_HOSTS`: exact production hostname(s), comma-separated.
- `CSRF_TRUSTED_ORIGINS`: exact HTTPS origin(s), comma-separated.
- `ETG_RUN_MIGRATIONS=false` by default. Review and back up the database before any controlled migration.
- `ETG_LIVE_MONEY_ENABLED=false` until the Group Owner separately authorises live processing after provider and security approval.

### Stripe card testing

- `STRIPE_SECRET_KEY`: test-mode key only during sandbox validation.
- `STRIPE_PUBLISHABLE_KEY`: publishable test key for the customer-side Stripe.js confirmation flow; that checkout flow still needs implementation and must remain disabled until tested.
- `STRIPE_WEBHOOK_SECRET`: the endpoint-specific signing secret from the Stripe test-mode webhook configuration.
- Stripe test mode must be used to verify create-intent, buyer confirmation, server-side status lookup, exact amount/currency matching, duplicate requests, cancelled/failed payments and delayed status.
- The customer checkout UI still does not confirm a Stripe PaymentIntent with Stripe.js; online card/mobile-money checkout remains unavailable/disabled until the publishable key, approved UI flow and end-to-end sandbox tests are completed.
- Signed Stripe webhook handling now verifies `Stripe-Signature` with a 300-second tolerance, requires a succeeded PaymentIntent, and matches the exact stored intent reference, ETG external reference, amount and currency before confirmation. Automated tests are added; exact-head CI and Stripe sandbox verification are still pending. Do not treat a browser redirect as payment confirmation.
- Live Stripe keys must remain disabled unless the formal production release gate is passed and the live-money switch is explicitly approved.

### MTN MoMo Uganda

The repository currently has a collection adapter, not a complete production-ready collection-and-disbursement integration. Obtain the Uganda sandbox subscription key, sandbox API user and API key from the official developer portal. The sandbox uses EUR and `X-Target-Environment: sandbox` only; it cannot process UGX. For Uganda production, MTN's 12 October 2026 One API migration requires `https://momoapi.momo.africa`, Partner Portal User ID/Credential Token, the Collections subscription key, `mtnuganda` and UGX. Every RequestToPay uses a persisted UUIDv4 transaction reference distinct from the ETG external order ID. Test request-to-pay, transaction status, rejection, delayed status, timeout, duplicate request and mismatch cases.

### Airtel Money Uganda

Do not add guessed endpoints, payloads or callback signatures. Obtain the approved Uganda API contract, sandbox credentials, status semantics, callback signing details, idempotency and reversal process first. The adapter intentionally remains disabled.

## Hosting and release sequence

1. Confirm the intended Render web service and persistent PostgreSQL database in the Render dashboard; do not assume an old service name or URL is still the active target.
2. Confirm production hostname, HTTPS, allowed hosts, CSRF origins, persistent media/storage strategy, secret configuration and health-check response.
3. Build from the reviewed `solid-invention` pull request only after the latest exact-head Django CI, dependency audit and CodeQL checks are complete and green.
4. Review `python manage.py makemigrations --check --dry-run` and `python manage.py migrate --plan` against a safe staging database.
5. Take and verify a production database backup before any production migration. Preserve the legacy SQLite database and its checksum; do not overwrite or migrate it as a shortcut.
6. Apply migrations only through a reviewed, one-time controlled release procedure. Do not leave automatic migrations enabled by default.
7. Deploy to staging first; verify login, customer/seller separation, marketplace checkout, order ownership, support privacy, role permissions, QR/OTP delivery checks, finance ledger integrity, refund controls and rollback.
8. Complete provider sandbox tests with the actual approved merchant credentials. Reconcile test transactions against provider statements.
9. Run a security review and backup/restore exercise. Confirm logs do not expose secrets, raw provider payloads, full phone/account numbers or customer-private data.
10. Obtain explicit Group Owner approval before merging to `main`, production deployment, production migration, provider production activation or any live-money switch.

## Current blockers before payment can be completed

- No MTN MoMo sandbox API credentials have been provided to the development environment.
- Airtel Uganda's approved sandbox API contract and credentials are still required.
- Stripe test credentials and a verified Stripe merchant setup are required for end-to-end card testing.
- Stripe signed webhook handling is implemented with terminal-state duplicate protection; exact-head CI and live Stripe sandbox verification remain pending. MTN and Airtel callbacks remain fail-closed until their provider-specific authentication and replay controls are implemented.
- Automated seller, courier and payroll disbursement adapters are not enabled.
- The exact target Render service, production domain, database backup state and current production environment variables must be verified before deployment.
- Latest CI and security results must be checked on the final commit, not an earlier commit.

## Safety boundary

This branch contains development changes only. No production database has been migrated, no production deployment has been performed, no provider credentials have been inserted, and no live payment or payout has been sent by this work.


## Payment implementation references

- Stripe's official currency rules: https://docs.stripe.com/currencies (amounts are in minor units; UGX has a documented two-decimal backwards-compatibility exception and cannot include fractional shillings).
- Current implementation checkpoint is on `solid-invention`; verify all CI and security checks against the final commit before release.


## MTN MoMo One API migration — 2026-12-30

MTN's official MoMo Developer Community announced a mandatory API platform migration on 12 October 2026. The current Uganda production configuration must use:

- Base URL: `https://momoapi.momo.africa`
- Partner Portal User ID: `MTN_MOMO_USER_ID`
- Partner Portal Credential Token: `MTN_MOMO_CREDENTIAL_TOKEN`
- Subscription key: `MTN_MOMO_SUBSCRIPTION_KEY`
- `X-Target-Environment: mtnuganda` on token and collection/status requests
- Currency: `UGX`

The old API User/API Key variables are retained only for sandbox compatibility. Legacy production hosts and credentials are rejected by the updated adapter. Sandbox remains on `https://sandbox.momodeveloper.mtn.com`, with the legacy sandbox credential pair and EUR-only sandbox currency. The application will not silently convert UGX order amounts to EUR; use a separate sandbox fixture/order in EUR for provider testing.

Live processing remains disabled unless the production configuration is complete and `ETG_LIVE_MONEY_ENABLED=true` is separately approved. This code update does not enable live payments or replace merchant onboarding, callback authentication, replay protection, reconciliation or production certification.

Official MTN migration notice: https://momodevelopercommunity.mtn.com/product-updates (MoMo API Upgrade — One API, 12 October 2026).


## Build and CI hardening — 2026-12-30

- The Render build script now runs `python -m pip check` after dependency installation to catch incompatible installed packages before startup.
- Django CI now runs the same dependency-consistency check and collects static assets with `python manage.py collectstatic --no-input`, matching the deployment build path more closely.
- These checks are newly added and remain unverified until the latest exact branch-head workflows complete successfully.


## Container build and operational health improvements — 2026-12-30

- The Docker image no longer runs `makemigrations` during image creation. Migration files must be reviewed and committed as source code, not generated inside a deployment image.
- Static collection uses a disposable build-only Django key; the running service must still receive its own private `SECRET_KEY` from the host secret store.
- The protected Health Centre now reports recent worker heartbeats, recent recorded integration health observations and aggregate active incident counts. It does not probe external providers or expose instance IDs, credentials or incident descriptions.
- Database migrations remain disabled by default in the Render Blueprint. No production migration or deployment was performed in this pass.
- Latest Django CI and security workflows for the exact final branch commit must complete successfully before any release decision.

## Stripe webhook implementation checkpoint — 2026-12-30

- [x] Stripe webhook endpoint validates the provider signature using `STRIPE_WEBHOOK_SECRET` and a 300-second timestamp tolerance.
- [x] Only `payment_intent.succeeded` can confirm a card order; other event types are acknowledged without changing payment state.
- [x] The PaymentIntent ID, ETG external reference, exact amount and currency must match the stored payment and order before the shared confirmation service is called.
- [x] A signed success event can recover an uncertain create-intent request by its unique ETG external reference, then match amount/currency before confirmation.
- [x] Duplicate success deliveries are idempotent after the payment reaches its terminal succeeded state; unknown local intents are acknowledged without disclosing local order existence.
- [x] Webhook body size is bounded; raw event payloads, card data and secrets are not persisted.
- [ ] Stripe sandbox endpoint registration, test credentials, exact-head CI, failure/timeout/replay exercises and merchant onboarding remain pending.
- [ ] Live money remains disabled; webhook code alone does not authorise production collection.
