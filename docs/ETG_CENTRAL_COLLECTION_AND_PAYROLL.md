# ETG central collections, seller settlement and staff payroll

## Commercial funds route

Enock Shopping uses a central-collection model. Marketplace payment requests are sent through ETG's configured merchant credentials. The selected merchant account is the collection destination; seller split-payment or seller-controlled merchant routing is not used at checkout.

1. Customer checks out and chooses MTN MoMo, Airtel Money or card.
2. The order is created as pending and stock is reserved.
3. The payment service creates one payment record per order and sends the collection request using ETG's merchant credentials.
4. The order remains pending until the provider confirms the exact amount, currency and external reference.
5. On verified success, the order is marked paid, stock reservations are consumed, and immutable commission snapshots are created for eligible verified sellers with approved commission agreements.
6. The group-finance ledger records gross proceeds as a clearing asset, seller net earnings as a seller liability, and ETG commission as platform income.
7. Sellers request withdrawals against approved, unreversed earnings. Finance reviews each request, checks refunds and liabilities, and records the externally completed payout with provider reference and settlement evidence. The payout journal reduces seller liability and central clearing.

Platform-owned products do not create seller commission liabilities. Refunds must be provider-confirmed and posted as reversals before the available seller balance is calculated.

## Important payment readiness limits

- Provider credentials are environment configuration only; never place secrets in source, database fields, GitHub, or support messages.
- The configured provider merchant account is the central collection endpoint. The application does not currently initiate seller disbursements automatically.
- The payment webhook endpoint deliberately fails closed until provider-specific webhook signature/authentication and replay protection are implemented.
- The current status-refresh implementation supports MTN MoMo; Airtel Money and card confirmation need provider-specific status/webhook verification before those methods can be advertised as fully live.
- A provider request being accepted or a customer seeing a payment prompt is not proof of payment. Do not mark an order paid without authenticated, amount/currency/reference-matched confirmation.
- Reconcile provider settlements against the central merchant statement and marketplace clearing ledger. Do not pay sellers from unverified order totals.
- Test sandbox credentials and settlement statements before enabling live collection. Production activation and database migrations require the owner's separate approval.

## Employee account and payroll route

Every recruited ETG employee uses their existing ETG staff user account. Payroll records reference that same staff user; no duplicate payroll login is created.

### Employee payout destination
- Staff submits a payout method and masked display destination at PUT /api/admin/group-finance/staff/payment-profile/.
- Full bank account numbers, full phone numbers, mobile-money PINs, OTPs and passwords are not stored by this feature.
- Finance supervisor reviews the queue with GET /api/admin/group-finance/staff/payment-profiles/ and verifies the destination through the payout provider or bank onboarding process, recording its opaque recipient reference at POST /api/admin/group-finance/staff/payment-profiles/{user_id}/verify/.
- A staff member changing the masked destination automatically loses its previous verification and requires a new independent review.

### Salary terms and payroll
- Finance staff records salary terms at POST /api/admin/group-finance/staff/compensation/. A supervisor can deactivate old terms at POST /api/admin/group-finance/staff/compensation/{id}/deactivate/ before adding a replacement, preserving historical records.
- Another Finance supervisor approves the terms at POST /api/admin/group-finance/staff/compensation/{id}/approve/.
- A draft payroll run is generated from approved active monthly salary terms at POST /api/admin/group-finance/payroll/runs/.
- Payroll approval at POST /api/admin/group-finance/payroll/runs/{id}/approve/ is blocked until every included employee has a Finance-verified payout destination. The creator cannot approve their own run.
- Each completed salary transfer is recorded at POST /api/admin/group-finance/payroll/lines/{id}/settle/ with a unique provider reference and evidence reference. The payroll creator and approver cannot settle the same run.
- Payroll events and finance audit records are append-only. A run is marked paid only when every payroll line has evidenced settlement.

### Provider onboarding research (Uganda)

- MTN Uganda publicly lists separate MoMo Open API products for collections and disbursements. Its published product information also identifies transfer, transaction-status and account-holder-validation capabilities. ETG must obtain the dedicated Disbursement product subscription key and complete business KYC; collection credentials alone must never be reused as payout authorization. Uganda production configuration must use the MTN Uganda target environment and UGX, not the sandbox EUR defaults.
- Airtel Uganda's Enterprise portal describes both collections and disbursements, including salary/wage payouts. Airtel's developer portal is country/product-specific; the exact Uganda disbursement API contract, authentication, callback verification, recipient validation and sandbox behaviour must be obtained from ETG's own approved developer application before implementation.
- No provider endpoint, signature format, callback secret, status mapping or recipient reference format should be guessed from another country, provider, or collection API.
- Initial integration must be sandbox-only and cover accepted, rejected, timeout, duplicate, delayed callback, invalid recipient, insufficient merchant funds and reconciliation cases. A transfer request accepted by the API is not proof that the recipient was credited.

Official provider references:
- MTN Uganda Open API product overview: https://www.mtn.co.ug/helppersonal/mtn-open-api/
- MTN MoMo disbursement and validation overview: https://momodevelopercommunity.mtn.com/general-information-14/pay-enabling-seamless-payouts-for-all-business-to-business-and-to-customers-311
- Airtel Uganda Enterprise collections and disbursements: https://enterprise.airtel.ug/about/at-a-glance
- Airtel Africa developer portal: https://developers.airtel.africa/developer

### Not yet automated
Payroll currently records approvals and evidence for transfers completed through a bank or mobile-money provider. It does not yet call a disbursement API or generate a payroll journal. Provider-specific disbursement onboarding, recipient validation, signed callbacks/status reconciliation, maker-checker payment execution, payslips, tax/statutory deductions and payroll journal mapping remain required before automatic salary payment can be enabled.

## New payroll API

| Purpose | Endpoint |
|---|---|
| Employee submits masked destination | PUT /api/admin/group-finance/staff/payment-profile/ |
| Finance lists/verifies destinations | GET / POST /api/admin/group-finance/staff/payment-profiles/ and /{user_id}/verify/ |
| List/create salary terms | GET/POST /api/admin/group-finance/staff/compensation/ |
| Approve/deactivate salary terms | POST /api/admin/group-finance/staff/compensation/{id}/approve/ or /deactivate/ |
| List/create payroll runs | GET/POST /api/admin/group-finance/payroll/runs/ |
| Approve payroll run | POST /api/admin/group-finance/payroll/runs/{id}/approve/ |
| Record evidenced salary payment | POST /api/admin/group-finance/payroll/lines/{id}/settle/ |

All Finance endpoints require the existing Finance division roles. Approvals and settlements require Finance supervisor access. The employee destination endpoint requires an active ETG staff account.


## Mobile-money provider readiness (sandbox-first)

- MTN MoMo collection token requests now include the required X-Target-Environment header and no longer send an invented OAuth grant_type JSON payload. The adapter retains the historical EUR fallback for sandbox configuration; order currency is supplied by the order and must match the provider environment. Confirm the currency supported by the merchant's sandbox before testing UGX transactions.
- MTN collection requests to a non-sandbox host are blocked unless ETG_LIVE_MONEY_ENABLED=true. Keep this setting false in development and staging. This is an additional gate, not production approval.
- Airtel Money is deliberately fail-closed. Its historic endpoint and payload assumptions have not been verified against this merchant's approved Uganda application. Do not enable it or add production credentials until the merchant-specific API contract, callback/status verification, and disbursement documentation have been checked.
- MTN collection sandbox support is not equivalent to MTN disbursement support. Seller, courier and payroll transfers still require a separately implemented and tested disbursement adapter, independent approval, idempotency and reconciliation.
- Neither provider is considered live-ready until sandbox transactions, authenticated status verification, reversals/refunds, reconciliation, merchant onboarding and owner-approved production controls have passed.
- Never commit API credentials. Configure them directly in the hosting secret manager. Do not send credentials in chat or source code.
