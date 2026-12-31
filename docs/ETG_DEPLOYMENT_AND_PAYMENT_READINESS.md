# ETG / Enock Shopping — deployment and payment readiness

**Purpose:** a practical release gate for the Uganda-first pilot. This is a readiness record, not evidence that a provider account, payment, hosting subscription or production release has been purchased or activated.

## 1. Current code-side safeguards

- Render Blueprint uses a managed PostgreSQL connection, DEBUG=False, generated SECRET_KEY, HTTPS host configuration and ETG_RUN_MIGRATIONS=false by default.
- build.sh installs requirements, checks migration drift and collects static files. Production migrations remain disabled until a separately backed-up and rehearsed release is approved.
- Health endpoints are split: /health/ is minimal public liveness; /business-os/health/ is private, read-only and owner/Infrastructure-supervisor scoped.
- Payment initialization is idempotent per order and blocks uncertain retries. MTN status refresh requires matching provider external reference, exact amount and currency. Stripe signed webhooks now validate the signature and match PaymentIntent reference, ETG metadata, amount and currency before confirmation; sandbox validation is still pending. MTN and Airtel callbacks remain fail-closed.
- Airtel Money remains disabled pending a verified merchant-specific Uganda API contract. Card intent creation is not a complete live card-payment lifecycle while signed webhook verification is unavailable.
- COD claims require delivery proof, a central-account deposit record and independent Finance reconciliation before payment confirmation.
- Seller payouts/refunds and courier/payroll transfers are not automatic bank/mobile-money disbursements. Finance evidence and approved controls remain required.

## 2. Paid services and accounts to arrange before production

Do not pay for all items at once. Confirm a small Uganda pilot first, then purchase only the dependencies that are actually needed:

1. **Hosting:** Render web service and a persistent managed PostgreSQL plan suitable for production backups, availability and expected traffic. Confirm current pricing and retention directly in Render before selecting a plan. The free development database is not a production backup strategy.
2. **Domain and DNS:** register/renew the chosen ETG and Enock Shopping domains and configure TLS. Keep the two product identities distinct; separate hostnames are optional until domains are acquired and routing is verified.
3. **Payment merchant onboarding:** apply for an ETG-owned/authorised MTN MoMo collection account and Airtel Money Uganda merchant account. Obtain official production credentials, callback requirements, settlement terms and written confirmation of permitted use. Never send PINs, OTPs or secret keys in chat or commit them to GitHub.
4. **Email delivery:** choose a transactional email provider/domain sender, configure SPF, DKIM and DMARC, then test account verification, password reset and security notices.
5. **Durable private media storage:** choose an S3-compatible bucket with private access, encryption, lifecycle/backup policy and least-privilege credentials. Enable uploads only after malware scanning and access-control checks are verified.
6. **Monitoring and recovery:** configure host alerts, error monitoring, database backups and a tested restore procedure. A monitoring subscription is optional for the first pilot; a working backup/restore plan is not.
7. **Legal/financial readiness:** confirm merchant ownership, settlement destination, customer terms/refunds, privacy notice, tax/accounting treatment and any applicable Uganda regulatory obligations before taking public payments.

No current vendor price is embedded here because prices, availability and plan limits change. Check the vendor's official checkout at purchase time and keep receipts under the company account.

## 3. Secrets and environment variables

Set secrets only in the hosting provider's encrypted environment settings, never in source control or screenshots. Required categories include:

- SECRET_KEY, DATABASE_URL, DEBUG=False, ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS.
- MTN MoMo sandbox: `MTN_MOMO_BASE_URL=https://sandbox.momodeveloper.mtn.com`, legacy sandbox `MTN_MOMO_API_USER` / `MTN_MOMO_API_KEY`, `MTN_MOMO_TARGET_ENVIRONMENT=sandbox`, EUR-only sandbox currency.\n- MTN MoMo Uganda production migration: `MTN_MOMO_BASE_URL=https://momoapi.momo.africa`, `MTN_MOMO_USER_ID`, `MTN_MOMO_CREDENTIAL_TOKEN`, `MTN_MOMO_SUBSCRIPTION_KEY`, `MTN_MOMO_TARGET_ENVIRONMENT=mtnuganda`, `MTN_MOMO_CURRENCY=UGX`; `ETG_LIVE_MONEY_ENABLED=false` until the live release gate is signed off.
- Airtel client credentials only after the Uganda adapter and callback/status verification are implemented; current adapter intentionally remains disabled.
- Stripe test secret and webhook signing secret for sandbox validation; live secret remains disabled until merchant approval, full confirmation tests and release approval.
- SMTP credentials and DEFAULT_FROM_EMAIL after domain authentication.
- Private object-storage credentials and scanner settings only after private bucket and malware-scan verification.

Do not put actual account numbers, mobile-money PINs, OTPs, personal payment credentials or customer records in environment variable names, docs or GitHub issues. Use approved account aliases for internal reconciliation references.

## 4. Mandatory release sequence

- [ ] Review latest branch checks, resolve CodeQL/dependency findings and pass full Django CI on the exact release commit.
- [ ] Review all outstanding PR changes; verify the actual diff is limited to intended project files. Do not merge while unexplained bulk changes or unresolved critical security findings remain.
- [ ] Create a verified database backup and rehearse restoration into an isolated database.
- [ ] Inspect python manage.py migrate --plan against the production schema and approve the exact migration set; never use an automatic startup migration.
- [ ] Configure paid hosting and persistent database, domain/TLS, email and private storage as needed for the chosen pilot.
- [ ] Complete provider merchant onboarding and sandbox-to-production certification; add authenticated callbacks, replay protection, amount/currency/reference validation and reconciliation tests before live collection.
- [ ] Run smoke tests for registration, login/recovery, customer/seller separation, catalogue, checkout, payment, refund, delivery QR/OTP, customer support, admin access and backups.
- [ ] Confirm support ownership, incident contacts, rollback steps and customer communications.
- [ ] Obtain explicit owner approval for production migration, live payment enablement, PR merge and deployment.

## 5. Explicitly not ready to enable

- Live MTN collection: requires approved production merchant credentials and end-to-end verification.
- Airtel Money collection: adapter is intentionally disabled pending official Uganda contract implementation and tests.
- Live card confirmation: signed webhook verification is implemented in code but not yet verified end-to-end with Stripe sandbox credentials; an intent alone must not mark an order paid.
- Automated refunds, seller payouts, courier payouts and payroll transfers: no live provider disbursement engine is enabled.
- Public live TV/radio, external social publishing and paid advertising: require content rights, provider access and separate approval.

## 6. What the owner will need to fund when code readiness is confirmed

The owner will be given a short, itemised list with the vendor, purpose, required plan/account, exact setup step and current official price source for each necessary item. No purchase, subscription, transfer or deployment is made by this checklist. Start with hosting/database, domain and payment merchant onboarding; add email/storage/monitoring according to the pilot's actual needs.

## MTN MoMo One API — mandatory Uganda production migration

MTN's official developer community announced the One API migration on 12 October 2026. For Uganda production, use `https://momoapi.momo.africa`, the Partner Portal User ID and Credential Token, the subscription key, and `X-Target-Environment: mtnuganda` on token and payment requests. Production currency is UGX. The previous API User/API Key pair is retained in this code only for EUR sandbox testing; the legacy production proxy endpoint is rejected. Do not enable live collection until MTN confirms merchant approval and credentials, callback authentication, reconciliation and sandbox-to-production certification are complete.

Official migration notice: https://momodevelopercommunity.mtn.com/product-updates.


## Stripe signed webhook checkpoint — 2026-12-30

The card webhook endpoint now checks Stripe's signature and timestamp tolerance, accepts only succeeded PaymentIntent events, and verifies the exact PaymentIntent ID, ETG external reference, amount and currency before invoking the shared idempotent payment-confirmation service. Duplicate success events do not repeat order/commission effects. Configure `STRIPE_WEBHOOK_SECRET` only in the private host environment. This remains a code implementation checkpoint until Stripe sandbox delivery, exact-head CI and reconciliation tests are green.
