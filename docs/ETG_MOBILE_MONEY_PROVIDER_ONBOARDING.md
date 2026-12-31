# ETG MTN MoMo and Airtel Money API Onboarding Checklist

Status date: 2026-12-29
Scope: Uganda-first merchant collections and disbursements for ELEVATE TECHNOLOGIES GROUP (ETG).

## Current status

- The owner reports access to both MTN MoMo and Airtel Money merchant accounts.
- The owner does not yet have sandbox API access or sandbox credentials.
- No provider credentials have been supplied to ChatGPT or committed to the repository.
- No live payment or disbursement has been initiated by this development work.
- ETG live-money feature flags must remain disabled.

A merchant wallet/account is not the same as approved API access. The business must obtain the appropriate API product subscriptions, sandbox credentials, testing approval, and production onboarding from each provider.

## MTN MoMo Uganda

Official starting points:
- MTN Uganda Open API information: https://www.mtn.co.ug/helppersonal/mtn-open-api/
- Developer portal: https://momodeveloper.mtn.com/
- MTN Uganda merchant information: https://www.mtn.co.ug/momo/merchant/
- MTN Uganda payment system rules: https://www.mtn.co.ug/mtn-mobile-money-payment-system-rules/

Requested products for ETG:
1. Collections / RequestToPay.
2. Disbursements / Transfer.
3. Transaction status and account-holder validation as applicable to the subscribed products.

Sandbox onboarding sequence (follow the portal's current instructions):
1. Create/sign in to a developer account.
2. Select Uganda and subscribe to Collections and Disbursements separately.
3. Generate sandbox subscription keys, API user and API key as documented by MTN.
4. Keep Collection and Disbursement credentials separated in ETG configuration.
5. Run success, rejection, timeout, duplicate request, delayed status and insufficient-balance tests.
6. Keep sandbox requests on `https://sandbox.momodeveloper.mtn.com`, with `X-Target-Environment: sandbox` and currency `EUR`. MTN's sandbox does not accept UGX; never relabel an UGX customer order as EUR.
7. Submit business KYC and test evidence through MTN's official go-live process before requesting production credentials.

Production is a separate approval. Do not copy sandbox credentials into production or assume sandbox approval grants live access. MTN's Uganda documentation describes KYC/AML and technical/security requirements for participants.

### MTN One API migration (announced 12 October 2026)

MTN's official MoMo Developer Community migration notice requires the updated production integration to use:
- Base URL: `https://momoapi.momo.africa`.
- Partner Portal `User ID` and `Credential Token` instead of the legacy production API User/API Key pair.
- The Collections subscription key.
- `X-Target-Environment: mtnuganda` on token, collection and status requests; this header is mandatory on token generation.
- Uganda production currency `UGX`.

The legacy sandbox remains separate: `https://sandbox.momodeveloper.mtn.com`, `X-Target-Environment: sandbox`, EUR, and sandbox API User/API Key credentials. Do not mix credentials between platforms. See MTN's [One API migration notice](https://momodevelopercommunity.mtn.com/product-updates).

Every RequestToPay must use a UUID version 4 in `X-Reference-Id`. Persist that identifier before making the provider request and reuse it for status checks and any permitted retry. Keep the ETG order reference in `externalId`; these two identifiers serve different purposes.

## Airtel Money Uganda

Official starting points:
- Airtel Africa developer portal: https://developers.airtel.africa/
- Airtel Uganda enterprise portal: https://enterprise.airtel.ug/

Onboarding sequence:
1. Sign up or sign in to the Airtel developer portal.
2. Select Uganda; the portal indicates applications are managed by operating country.
3. Register an ETG application.
4. Request the Uganda products required for collections and disbursements/payouts.
5. Obtain the current official API documentation, sandbox environment details and credentials for the approved products.
6. Confirm authentication, callback/webhook signing, transaction status semantics, idempotency and reversal/refund processes from the current Uganda documentation.
7. Run provider sandbox tests and complete Airtel merchant onboarding before requesting production activation.

Do not implement guessed endpoints, payloads, callback signatures or status meanings. Airtel's API details must be taken from the authenticated portal and approved Uganda product documentation. The existing Airtel adapter therefore remains fail-closed.

## Secure credential handling

- Never paste API keys, client secrets, private keys, PINs or OTPs into ChatGPT, source code, screenshots, Git commits or issue reports.
- Store sandbox credentials only in a private local/Codespaces secret store for sandbox testing.
- Store production credentials only in the approved production secret manager after formal approval.
- Use separate credentials for collections and disbursements where the provider issues separate products.
- Rotate/revoke credentials immediately if exposed.
- Do not log authorization headers, tokens, full phone numbers, account numbers or raw provider payloads containing personal data.

## ETG launch gates

Before any sandbox integration is called complete:
- Provider's official Uganda API contract is saved/referenced internally.
- Correct sandbox base URL and environment identifiers are confirmed.
- Authentication and token refresh are tested.
- Requests use unique ETG transaction references and safe retry behaviour.
- Provider status is verified server-to-server; a customer prompt or browser redirect is not proof of payment.
- Amount, currency, order reference and provider transaction ID are matched.
- Duplicate callbacks, replay, delayed/unknown status, reversal, refund and timeout cases are tested.
- Collection and disbursement credentials and permissions are separated.
- Payout maker-checker approval, verified recipient destinations, limits and reconciliation are tested.
- No automated retry can send a second transfer after an uncertain result.

Before production:
- Provider has approved the business and exact API products for Uganda.
- Business/legal/KYC/AML and settlement account requirements are satisfied.
- Provider production credentials and callback configuration are independently verified.
- End-to-end sandbox evidence and security review are approved.
- ETG Finance reconciliation, refunds, dispute handling, transaction limits and incident response are operational.
- Group Owner explicitly authorizes live activation.

## ETG architecture decision

Use a shared provider-neutral transaction orchestration layer, with separate MTN and Airtel adapters. Collections, seller settlements, courier settlements and payroll must remain distinct business liabilities/workflows even if they share a secure disbursement transport layer. Every outbound transfer needs a unique idempotency reference, independent approval, status verification and immutable audit events.

Live money must remain disabled by default. No production deployment, migration, provider onboarding submission or real transfer is authorized by this document.


## Payment integration implementation checkpoint — 2026-12-30

- Stripe card PaymentIntent creation now uses currency-specific minor-unit conversion. UGX follows Stripe's documented two-decimal backwards-compatibility rule and rejects fractional shilling values.
- Stripe server-side PaymentIntent retrieval now normalises status, amount, currency and the ETG metadata reference for the existing exact-match confirmation service.
- Stripe live secret keys are rejected unless the separate `ETG_LIVE_MONEY_ENABLED=true` release switch is set. Keep this false throughout sandbox testing.
- Provider payloads are not stored wholesale in payment metadata; the buyer receives only the card client secret needed for checkout.
- Stripe webhook signature verification, replay protection and event deduplication are still not implemented; webhook endpoint remains fail-closed.
- MTN collection remains dependent on approved Uganda sandbox credentials. Airtel remains disabled pending its exact merchant API contract.
- CI must pass on the final branch head before this checkpoint is treated as verified.
- Stripe currency reference: https://docs.stripe.com/currencies
