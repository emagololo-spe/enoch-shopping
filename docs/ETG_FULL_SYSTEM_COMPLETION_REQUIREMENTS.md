# ETG Full-System Completion Requirements

**Parent company:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Official slogan:** Building Technology. Connecting Africa. Empowering the World.  
**Repository:** https://github.com/emagololo-spe/enoch-shopping  
**Active development branch:** solid-invention  
**Deployment target:** Render (production changes require separate approval)

## Purpose and completion rule

This register is the master acceptance checklist for completing the ETG group platform and its products. The existing dashboard image-parity checklist remains the detailed visual reference. This file groups all work into verifiable delivery gates.

A requirement is not complete merely because a page, model, button or placeholder exists. Mark it **Complete** only when its workflow works end-to-end, permissions and failure cases are tested, documentation is current, and the exact branch commit passes CI. Mark provider, legal, domain, hardware or operational dependencies **External dependency** until actually provisioned and verified. Never represent planned integrations or divisions as live.

## Product and identity boundaries

- ETG is the parent-company Business OS and group workspace.
- Enock Shopping is a separate marketplace product with its own customer/seller experience, catalogue, cart, orders, profile and support.
- Other ETG products/divisions must have clear ownership, separate navigation and scoped permissions.
- Current ETG and Shopping login experiences and profiles are distinct, but the Django user identity table is shared. Do not claim independent identity databases until deliberately migrated and tested.
- Keep ETG and Shopping installable as separate PWAs on separate HTTPS hostnames when domains are configured.
- Offline mode is limited to safe app-shell/public data and clearly marked local drafts. Payments, checkout, account changes, staff approvals, private messages, finance and privileged actions remain online-only.
- A queued shopping action is not an order, stock reservation or payment until server acceptance.

## Delivery gates

### Gate 0 — Source, database and release safety
- [ ] Exact branch/commit and CI status tracked for every change.
- [ ] Reproducible Codespaces setup and complete hosting requirements maintained.
- [ ] Django system checks, migration drift checks and full automated tests pass.
- [ ] Current and legacy database schemas, migrations, backups and restore paths documented.
- [ ] Legacy `shop_*` data migration mapped and rehearsed on restored disposable copies.
- [ ] Production PostgreSQL state inspected read-only; no production migration without owner approval.
- [ ] Build/deploy workflow cannot silently run unreviewed migrations.
- [ ] Release, rollback and smoke-test instructions documented.

### Gate 1 — ETG corporate workspace and identity
- [ ] ETG dashboard matches every element in `ETG_IMAGE_DASHBOARD_PARITY_CHECKLIST.md`.
- [ ] Separate ETG and Shopping navigation, login pages, profile records, manifests, service-worker caches and host-only sessions verified on configured HTTPS domains.
- [ ] Staff onboarding, invitation, verified-email acceptance, revocation, expiry, audit and recovery workflows tested.
- [ ] Owner and group-administrator responsibilities are explicit; emergency access and recovery are documented.
- [ ] MFA/2FA, secure recovery, session management and suspicious-login controls implemented.
- [ ] Profile data cannot grant access; division memberships come only from approved access-control operations.
- [ ] Staff directory, job/position records, onboarding/offboarding and account deactivation controls completed.
- [ ] Search, notifications, messages, preferences, help/support and accessibility workflows completed.

### Gate 2 — Business OS, roles and governance
- [ ] Division directory and scoped dashboards for every approved division.\n- [ ] Strategic objective register, accountable division owners, target dates, progress updates and append-only activity history (initial owner-led slice implemented; broader annual planning and approval workflow remain).
- [ ] Role matrix for viewer, staff, supervisor, division owner and group administrator.
- [ ] Every sensitive view/API checks authorization server-side and has negative tests.
- [ ] Access grants/revocations, policy changes and administrative actions audited.
- [ ] Approval workflows support maker/checker separation for high-risk operations.
- [ ] Central configuration, feature flags, product registry and operating procedures.
- [ ] Application Health & Quality Centre aggregates safe runtime checks and CI status; it cannot execute arbitrary shell/code or self-deploy.
- [ ] Operational incident, escalation, service-status and maintenance workflows.

### Gate 3 — Enock Shopping marketplace
- [ ] Customer registration, email/phone verification, sign-in, profile, privacy and account recovery.
- [ ] Seller application, identity/business verification, approval, store setup and suspension.
- [ ] Product catalogue, images, moderation, search, categories, stock and pricing.
- [ ] Cart, checkout, order creation, stock reservation, idempotency and order lifecycle.
- [ ] Delivery addresses/pins, fulfilment, shipment tracking, proof of delivery and exceptions.
- [ ] Shipment QR + OTP verification is regression-tested; payment receipt QR must independently verify authenticated central payment records. Shipment QR/OTP source and tests exist; receipt QR remains outstanding.
- [ ] Owner-controlled delivery tariffs, road-route quotes, per-seller delivery legs, immutable order quote snapshots, checkout/payment and ETG Finance integration (server quote API and checkout fee inclusion implemented; Finance delivery-income map, idempotent journal posting and supervisor retry endpoint added; routing configuration, customer UI, carrier costs and refund allocation remain outstanding).
- [ ] Customer/seller messaging, notifications, reviews, returns, refunds and disputes.
- [ ] Mobile-first responsive UI, accessible forms, low-bandwidth performance and PWA offline boundaries.
- [ ] No live checkout until the complete order, inventory, provider and reconciliation gates pass.

### Gate 4 — Finance, payments and Commission Exchange
- [ ] Provider sandbox and production onboarding, secure credentials and signed webhook verification.
- [ ] Idempotent payment intents, callback validation, reconciliation and refunds/reversals.
- [ ] Immutable, currency-aware ledgers separating customer funds, seller liabilities and ETG revenue.
- [ ] Explicit, approved commission agreements; no implicit default rates.
- [ ] Seller settlement eligibility, payout approval, provider confirmation and statements.
- [ ] Wallet, withdrawals, chargebacks, disputes, financial audit and fraud controls.
- [ ] Maker/checker approvals, limits, exception queues and daily reconciliation.
- [ ] Tax, accounting and regulatory review for Uganda and each later market.

### Gate 5 — Group divisions and product portfolio
- [ ] Business software: POS, inventory, purchasing, supplier/customer management, invoices and branches.
- [ ] AI and automation: consent, data minimisation, division scopes, audit, rate limits, provider readiness and human approval for high-impact actions.
- [ ] Education: course catalogue, enrolment, progress, assessments, certificates and instructor tools.
- [ ] Digital services and marketing: service listings, bookings, contracts, delivery, billing and support.
- [ ] Advertising: advertiser onboarding, moderation, rights, campaign delivery, billing, reporting and abuse controls.
- [ ] Media/TV/radio/music/video: licensed content, rights, schedules, moderation, streaming and takedown workflows.
- [ ] Logistics/transport: carrier onboarding, dispatch, tracking, delivery evidence, fleet and exception management.
- [ ] International trade: verified parties, supplier/buyer due diligence, trade documents, compliance, contracts and logistics.
- [ ] Global Connect: provider-specific OAuth, least-privilege scopes, secure token storage, health checks, revoke and audit.
- [ ] Hardware and infrastructure: device management, support lifecycle, network operations and safe pilots.
- [ ] Each division is labelled Planned/Partial/Live based on actual verified capability.

### Gate 6 — Shared platform, reliability and security
- [ ] API versioning, authentication, throttling, object-level authorization and documentation.
- [ ] Central audit events, structured logs, monitoring, alerting and privacy-safe diagnostics.
- [ ] Private object storage, malware scanning, quarantine, moderation, retention and deletion.
- [ ] Background worker lifecycle, retries, idempotency, dead-letter handling and monitoring.
- [ ] Database backups, tested restore, disaster recovery and recovery-time objectives.
- [ ] Threat model, security testing, dependency review, secret scanning and incident response.
- [ ] Privacy notices, consent, data access/export, correction, deletion and retention controls.
- [ ] Accessibility, localisation, Uganda-first currency/time zone and low-bandwidth resilience.
- [ ] Performance, load, concurrency and browser/device compatibility testing.

### Gate 7 — Hosting, launch and operating readiness
- [ ] Domain ownership and DNS for ETG and Shopping hostnames.
- [ ] TLS/HTTPS, security headers, environment variables, database and object storage verified.
- [ ] Email/SMS, payment, identity, maps, logistics, streaming and other providers configured only after onboarding.
- [ ] Production migrations reviewed, backed up, rehearsed and explicitly approved.
- [ ] Staging smoke tests, rollback plan, monitoring and support ownership.
- [ ] Uganda pilot, merchant/customer feedback, incident exercises and acceptance sign-off.
- [ ] Market-by-market legal, privacy, tax, consumer protection, payments and logistics readiness before expansion.

## Current known status (2026-12-27)

### Implemented foundations (not all yet CI-verified on latest branch tip)
- Django modular-monolith foundation, ETG dashboard and Enock Shopping marketplace.
- Separate ETG/Shopping host-routing and PWA foundations; independent HTTPS domains are not configured.
- ETG staff login gate, group profile record and division-scoped access-control foundations.
- Owner-issued, single-use invitation model/service/UI, token hashing, verified-email acceptance, audit events, revocation, one-time token display and persistent attempt throttling.
- Latest ETG profile hardening ignores user-supplied division claims and displays only server-granted divisions.
- Customer privacy/support, media quarantine, seller image moderation, logistics and other domain foundations are documented in the existing specialist checklists.
- GitHub Actions checks include Django system check, migration consistency and automated tests.

### Known incomplete or blocked
- Latest CI for commit `a6966a03c535a9fe871244915d81110c0152b3b1` was still running when this register was created; do not claim the latest tests passed until completed.
- The current app migration baseline has been tested on a fresh disposable database, but legacy `shop_*` data transfer and production PostgreSQL state are unresolved.
- Separate ETG and Shopping account experiences do not yet mean separate user tables/password identities.
- Production domains, provider credentials, secure invitation email, object storage/scanner, live payments, live media, maps/streaming and carrier connections require external setup.
- PostgreSQL concurrency tests for invitation single-use and other financial/inventory workflows remain required.
- Full division-specific dashboards, complete governance/approval, MFA, health centre, finance settlement and many portfolio products remain incomplete.
- Do not deploy, migrate production, activate checkout/payments or publish external integrations without explicit approval and completed safety gates.

## Working method
1. Read this register and the specialist docs before each new development increment.
2. Select one small, high-value vertical slice with customer and owner benefits.
3. Inspect the existing implementation before editing; avoid duplicate models/routes.
4. Implement complete code plus regression tests and update requirements/docs.
5. Commit to `solid-invention`; verify the exact commit with GitHub Actions.
6. Record completed, partial, planned and external dependencies honestly.
7. Continue to the next unfinished dependency. Do not mark the entire system complete until all applicable gates have passed and external launch prerequisites are satisfied.


## Global product ecosystem requirements

The strategic portfolio, product boundaries, phased rollout, inclusion requirements, revenue principles, measures and delivery governance are defined in `docs/ETG_GLOBAL_PRODUCT_VISION_AND_ROADMAP.md`. That document is part of this master acceptance register.

- [ ] Connected ETG service hub with independently usable product workspaces.
- [ ] ETG One identity experience only after SSO/session threat review; product-specific authorization remains mandatory.
- [ ] ETG AI Assistant with transparent AI disclosure, data minimisation, grounded knowledge, human handoff and no autonomous high-impact decisions.
- [ ] Enock Shopping buyer/seller journeys, buyer protection, refunds, disputes and safe central settlement.
- [ ] ETG Business Manager: stock, sales, receipts, expenses, invoices and reporting.
- [ ] ETG Academy and Careers with verified providers/employers and transparent certificate/job legitimacy.
- [ ] ETG Logistics and Agriculture with verified partners and operational exception handling.
- [ ] ETG Trust & Protection, Global Trade, Connect, Energy & Connectivity and Developer Platform only as individually scoped products with documented dependencies.
- [ ] Low-bandwidth, low-cost Android, accessibility and localisation tests across representative devices and networks.
- [ ] Product registry records status, owner, audience, data boundaries, access policy, dependencies and acceptance criteria.
- [ ] Pilot metrics measure repeat use, successful tasks, satisfaction, merchant outcomes, reliability, accessibility and safety—not downloads alone.
- [ ] Each product is labelled Planned/In development/Implemented/Tested/Live/External dependency; no planned feature is represented as operational.

The roadmap does not authorize production deployment, database migrations, real-money transactions, stored-value wallets, lending or external communications. Those remain separately approval-gated.


### Product registry and service hub
- [ ] Verify CI for the service hub implementation on the exact latest branch commit.
- [x] Central catalogue for 15 product areas with maturity labels, audience, division, availability notes and optional destinations.
- [x] Public ETG service hub at `/services/` with responsive product cards and honest availability information.
- [x] Staff-only Business OS destination is not linked to unauthorised public visitors from the catalogue; destination authorization remains independently enforced.
- [x] ETG dashboard links to the service hub.
- [ ] Add product owners, division governance, data classification, risk/dependency registers and formal launch approval per product.
- [ ] Drive global search and navigation from the central catalogue without exposing restricted workspace data.


### Product governance register
- [x] Group Owner-only read-only governance view for the ETG product portfolio.
- [x] Common launch acceptance gates and explicit unassigned owner state.
- [x] Public service hub discovery while restricted Business OS destinations remain independently protected.
- [ ] Verify governance and service hub regression tests on the exact latest branch commit.
- [ ] Implement owner appointment/delegation with Group Owner approval, division scope, no self-approval, revocation and immutable audit history.
- [ ] Add product-specific risk, dependency, budget and launch approval workflows; no product is live solely because it appears in the registry.


### GPS-based delivery distance and transport pricing
- [x] Add a fail-closed road-routing and transport-fee calculation foundation in the shipping app.
- [x] Validate geographic coordinates and accept road distance only from an explicitly configured HTTPS OSRM-compatible routing service.
- [x] Reject unavailable routes rather than silently using straight-line estimates.
- [x] Add unit tests for routing validation, provider failure, fee calculation, minimum fee and rounding.
- [ ] Add verified seller store/collection-point GPS locations and customer-consented delivery pins.
- [ ] Add owner-controlled delivery tariffs, zones, distance limits, quote expiry and multi-seller delivery legs.
- [ ] Snapshot accepted delivery quotes on orders and include fees in checkout totals before payment initialization.
- [ ] Separate transport income, carrier payable and delivery costs in ETG Finance; test refunds and reconciliation.
- [ ] Configure and contract-test a routing provider with suitable Uganda coverage and privacy/availability terms.
- [ ] Complete staging tests and owner approval before production migration, deployment or live collection.

Implementation detail: see `docs/ENOCK_SHOPPING_GPS_DELIVERY_PRICING.md`. The routing provider is not configured and checkout still charges no automatic delivery fee. This foundation does not make the feature live.

- [x] Add seller store address/GPS fields, seller-owner update API, staff verification and verification invalidation on location edits. See `docs/ENOCK_SHOPPING_GPS_DELIVERY_PRICING.md`.

- [x] Add private customer delivery-location API with optional GPS coordinates, explicit consent timestamp and customer-only access. Checkout UI and order linking remain pending.

- [x] Keep seller collection-point coordinates and exact address private from public seller profile responses; expose them only through a seller-owner/authorised-staff endpoint.


### Independent delivery partner network
- [x] Add authenticated self-registration for independent delivery partner applicants using their existing Enock Shopping account.
- [x] Capture applicant identity/contact, service area, transport method and applicable licence/vehicle registration information.
- [x] Require terms acceptance and create applications in pending-review state.
- [x] Add private applicant status retrieval and Group Owner-only approve/reject decisions with audit logging.
- [x] Add a responsive customer-facing application/status page at `/delivery-partner/` and signed-in navigation entry.
- [ ] Complete identity, phone and document verification with privacy-safe evidence retention and human review.
- [ ] Create an independent courier identity and dispatch model that does not require every partner to be an ETG employee or an external fleet company.
- [ ] Publish available delivery jobs and implement race-safe job acceptance, cancellation, reassignment and partner suspension.
- [ ] Integrate existing shipment-specific QR/OTP and separate delivery proof with the independent courier's assigned job.
- [x] Create private seller and courier payout destination profiles with Finance-supervisor verification, masked display values, opaque recipient references and automatic invalidation when destination details change.
- [ ] Create a distinct courier payable ledger and approved earnings/rate workflow, separating courier earnings from ETG delivery revenue and seller earnings.
- [ ] Integrate provider-supported disbursements, sandbox reconciliation, retries/idempotency and Finance approval before any automatic live payment.
- [ ] Verify exact-commit CI and stage the full workflow before production migration or launch.

Application approval alone does not grant job access or trigger payment. No real-money payout or production migration is enabled.


## Independent delivery partner dispatch acceptance gates

- [x] Approved independent courier application exists separately from ETG staff employment.
- [x] Group Owner / Logistics supervisor can publish eligible shipments to the independent courier pool.
- [x] Approved courier can view open jobs and accept a single active job.
- [x] Database constraints and transactional acceptance prevent duplicate courier/job allocation.
- [x] Open job listings hide exact customer and seller addresses/GPS coordinates; accepted courier alone receives those details.
- [x] Dispatch publication and acceptance have append-only audit events.
- [ ] Courier collection/transit/delivery workflow with safe status transitions and exception handling.
- [ ] Customer-visible assigned courier details and consent-aware tracking.
- [ ] Preserve and integrate shipment-bound QR + OTP verification and independent delivery-proof workflow for courier completion.
- [ ] Courier earnings ledger, fee split and Finance approval/reconciliation.
- [ ] Verified provider-recipient profile and automatic payout adapter, sandbox tests and owner approval.
- [ ] Courier dispute, cancellation, reassignment, refunds/chargebacks and payout-hold controls.

- [ ] Structured service-area matching and courier eligibility filtering before a job is visible/claimable.
- [ ] Verified identity and phone checks integrated into partner approval; current application review is manual.


### Seller and courier payout destination foundation (implemented; not live disbursement)
- [x] Seller-owned private payout destination registration for mobile money or bank, masked values only.
- [x] Approved-courier-owned private payout destination registration, masked values only.
- [x] Finance-supervisor verification endpoints for both payee types with append-only Finance audit records.
- [x] Changing a payee's destination clears the old opaque recipient reference and requires re-verification.
- [x] Seller payout requests require a currently verified destination and cannot override it in the request.
- [x] Seller payout availability is restricted to approved commission entries on orders with authoritative DELIVERED status.
- [x] Finance rechecks the seller destination before approving or recording settlement.
- [ ] Verify recipients through official MTN/Airtel/bank APIs; current Finance verification is an evidence-backed manual control, not automated provider validation.
- [x] Create immutable courier earnings from completed assigned jobs and approved rates; hold when payment/rate reconciliation is incomplete.
- [x] Add Finance-supervisor review/approval and rejection with independent-actor checks and append-only audit.
- [x] Add separate courier expense/payable/clearing account mapping and journal accrual/settlement postings.
- [x] Require verified courier destination before approval and recheck unchanged verification before settlement.
- [x] Record external courier payout with unique provider reference, evidence and reconciliation reference; mark paid only with the payable journal posted.
- [ ] Add automated disbursement adapters, authenticated status callbacks, reconciliation and sandbox testing.
- [ ] Run exact-commit CI and migration rehearsal before owner approval; no production migrations or real transfers are authorised.

### Courier earning ledger foundation (implemented; Finance payout still pending)
- [x] Configure effective-dated owner-approved courier rates by mode and currency with independent approval.
- [x] Create one immutable earning snapshot per delivered shipment and assigned courier.
- [x] Bind earning to the accepted fleet assignment or independent courier job and immutable delivery proof.
- [x] Require exact successful order payment; hold earnings when payment or rate reconciliation is incomplete.
- [x] Add append-only earning events and courier-only earnings history endpoint.
- [ ] Add Finance review/approval, separate courier liability posting and available-balance reconciliation.
- [ ] Add official provider payout execution adapters, authenticated callbacks and automated settlement reconciliation; current settlement records externally completed transfers only.
- [ ] Add a controlled Finance process to resolve COD and other held earning exceptions.


### Courier Finance settlement status
- [x] Finance-supervisor-only earning queue, review, approval and settlement APIs.
- [x] Independent approval and settlement actors; delivery recorder cannot approve the same earning.
- [x] Separate courier expense and courier payable accrual journal on approval.
- [x] Separate courier payable and clearing settlement journal with evidence references.
- [x] Payout destination verification and change invalidation checks at approval/settlement.
- [ ] Automated MTN/Airtel/bank disbursement and authenticated provider status callbacks.
- [x] Exact branch-head GitHub Actions CI passed on commit 2b511a3f6dc16d91320b748a3f0d5547d6d2b112 (run 52381639243).
- [ ] Isolated database migration rehearsal and Codespaces validation.


### Courier Finance verification update — 2026-12-28
- [x] Exact branch-head CI passed on `2b511a3f6dc16d91320b748a3f0d5547d6d2b112`.
- [ ] Add and pass API-level Finance permission and payout-token privacy regression tests.
- [ ] Rehearse all pending migrations on a disposable copy of the intended database before any live database action.


### Courier earning hold resolution
- [x] Finance supervisor can resolve a hold only after exact provider payment and independently approved effective rate are verified.
- [x] Resolution moves the earning only to pending Finance review; it does not approve or pay.
- [x] COD release remains blocked until cash-remittance and bank-deposit reconciliation with independent Finance controls are implemented.
- [ ] Run exact branch-head CI and isolated migration/database rehearsal.


- [x] COD unused-deposit reversal safeguard: independent Finance-supervisor action, immutable deposit event, Finance audit, no self-reversal, and allocation/approval rejection for reversed deposits.
- [ ] COD partial/excess/multi-order deposit allocation and formal reversal/refund handling remain outstanding.


### COD deposit allocation and exception handling — 2026-12-29
- [x] Exact commit `1b2956855f54cea3824e803511984cb4ed0c15b1` passed the complete pull-request CI workflow (run 52392433788), including automated tests and migration consistency.
- [x] Documented the expand-and-contract schema and accounting design in `docs/ENOCK_SHOPPING_COD_DEPOSIT_ALLOCATION_DESIGN.md`.
- [x] Add immutable COD deposit allocation and allocation-event records; preserve existing reconciliations with a verified migration backfill (rehearsal still required).
- [x] Support one deposit funding multiple COD orders and multiple deposits funding one COD order.
- [x] Enforce transaction-locked balance reservations, per-currency allocation, no-over-allocation and duplicate prevention.
- [ ] Add stress/concurrency CI coverage and duplicate/reversal edge tests.
- [x] Require independent allocation approval by a separate Finance actor and full aggregate funding before creating a single successful COD Payment.
- [x] Update Finance APIs, admin and COD dashboard with available and allocated balances.
- [x] Add regression tests for multiple deposits funding one order, one deposit funding multiple orders, available remainder and partial funding blocked from payment.
- [ ] Complete regression tests for partial/excess exception states, duplicates, reversals, ambiguous evidence, concurrent allocation, payment idempotency and legacy backfill rehearsal.
- [ ] Complete isolated migration rehearsal and exact branch-head CI before any production approval.
- COD remains inactive for real-world collections; no production migration, bank integration or money transfer is authorised.

- Seller payout destination verification must be snapshotted at request time and revalidated at Finance review and settlement. Re-verification invalidates the prior payout request, even when the masked destination string is unchanged. Existing requests without a snapshot require cancellation and a new request after destination re-verification.

- ETG Finance includes a supervisor-only seller settlement readiness report. It calculates delivered-order seller net commission less confirmed refund reversals and pending/processing/paid payout reservations, grouped by seller and currency. It is read-only, masks recipient data, flags negative balances, and does not initiate transfers.

- Finance Operations must include a supervisor-only courier earning queue showing shipment/delivery/payment/rate evidence, hold state, verified masked destination and separately accounted courier payable. Resolve/review/settle controls must reuse guarded APIs and require independent Finance actors; the UI must never claim to initiate an external transfer.


### Delivery-fee and courier-cost reconciliation
- [ ] Build a read-only discovery report for paid delivery legs, delivery-fee journals, courier earning accrual/settlement journals and unmapped order/shipment relationships.
- [ ] Add immutable delivery-leg-to-courier-earning allocation snapshots with transactional amount/currency caps, pending reservations, independent approval and append-only audit.
- [ ] Reconcile delivery-fee refunds/reversals, courier accrual versus settlement and all unmapped/over-allocated exceptions without double-counting.
- [ ] Add order/seller/shipment/courier Finance reporting and PostgreSQL concurrency, privacy, permission and no-double-counting tests.
- [ ] Rehearse migrations on a disposable restored database and pass exact-head CI before owner approval.

Design: `docs/ETG_DELIVERY_MARGIN_AND_COURIER_RECONCILIATION.md`. This design does not claim order-level delivery margin is implemented or that delivery-fee revenue is automatically payable to couriers.

## Automated disbursement completion gate

See `docs/ETG_PROVIDER_NEUTRAL_DISBURSEMENT_ENGINE.md` for the required shared disbursement lifecycle. Seller, courier and payroll payments must retain separate liabilities and journals while using a common provider transport layer. The engine must use immutable instructions/attempts/events, maker-checker release, verified opaque recipient references, strict idempotency, and a no-auto-retry rule for unknown provider outcomes. Authenticated status/callback evidence and exact amount/currency/recipient matching are required before source balances can be marked paid. MTN and Airtel Uganda sandbox contracts and credentials are prerequisites. No live transfer is permitted until tests, reconciliation, backups, compliance review and explicit Group Owner approval are complete.


## Research-informed commerce and adoption feature gate

Detailed scope, research sources, priorities and safeguards:
`docs/ETG_GLOBAL_COMMERCE_TRENDS_AND_FEATURE_ROADMAP.md`.

### Enock Shopping customer adoption
- [ ] Natural-language product search and useful filters/sorting; recommendations grounded in current product, price, stock and delivery data.
- [ ] AI product comparison with explanations, privacy controls and human support; cart can be drafted but customer confirms every order and payment.
- [ ] Verified-purchase reviews, customer product Q&A, seller storefront trust signals and moderation/appeal.
- [ ] Shoppable short-form product videos, captions and low-data media variants.
- [ ] Moderated live shopping with product cards and ordinary secure checkout.
- [ ] Creator/affiliate storefronts and transparent, auditable referral commission attribution.
- [ ] Unified stock/order source across approved online, seller, social and future POS channels.
- [ ] Pickup/collection choices, accurate delivery estimates, shipment tracking, exception handling and return pickup where supported.
- [ ] Second-hand/refurbished listings with condition grading; repair and buy-back/recycling only with verified operators.
- [ ] Customer-visible return/refund/dispute policies, support escalation and buyer protection.
- [ ] Mobile performance, accessibility and low-bandwidth tests on representative low-cost Android devices.

### Payments, regional and global commerce
- [ ] Uganda-first mobile-money/card provider integrations with authenticated confirmation, refunds, reconciliation and provider-specific compliance.
- [ ] Local currency/payment method display and accurate exchange-rate source/time for supported markets.
- [ ] Country-specific checkout, addresses, language, phone formats, support, taxes/duties and legal terms.
- [ ] Cross-border shipping quotes and customs guidance only from verified data/providers; seller export-readiness tools.
- [ ] Verified international sellers, trade and logistics partners with country-specific approval.
- [ ] No stored-value wallet, lending or BNPL until legal, regulatory, provider and risk approval.

### ETG ecosystem adoption
- [ ] ETG Business Manager starter workflow for small merchants: POS, stock, receipts, orders and sales summaries.
- [ ] ETG Academy practical seller, digital safety and business courses.
- [ ] ETG Careers/ETG Earn verified opportunities, transparent eligibility/fees and scam reporting.
- [ ] ETG Connect opt-in customer support/business messaging with consent, anti-spam and human escalation.
- [ ] ETG Media educational/product demonstrations with moderation, rights and commercial disclosure.
- [ ] Search/AI discoverability: structured product attributes, accurate stock freshness, canonical product pages and scoped merchant-approved feeds/APIs.
- [ ] Privacy-conscious product analytics and marketing attribution; no sale of personal data or fake engagement.

### Safety and release conditions
- [ ] AI must not independently purchase, spend, change payout destinations, approve refunds/sellers, or make credit/employment/account-ban decisions.
- [ ] Before checkout, show seller, product, quantity, delivery destination, delivery fee, full total, payment method and terms; require explicit customer confirmation.
- [ ] Payment success must use authenticated provider evidence; screenshots or customer prompts alone are not proof.
- [ ] Keep seller, courier and payroll liabilities separate and retain maker/checker Finance controls.
- [ ] Feature maturity, operating owner, support, market coverage, tests, migration/rollback and exact-commit CI are recorded before launch.
- [ ] Preserve current ETG and Enock Shopping login details and separate workspace flows.
- [ ] No production deployment/migration, real-money activation, public publishing or paid campaign without explicit approval.

All items above are research-informed requirements. They remain Planned until each implementation is tested and its market/provider dependencies are verified.
