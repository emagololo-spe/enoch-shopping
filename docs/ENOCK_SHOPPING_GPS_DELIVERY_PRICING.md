# Enock Shopping GPS Distance and Transport Pricing

**Status:** Foundation implemented; checkout integration is not yet enabled.  
**Owner:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Currency launch target:** UGX

## Customer and seller experience

1. A seller records a verified store/collection-point pin (latitude and longitude), with an address fallback.
2. At checkout, a customer can grant browser GPS permission or manually choose a delivery pin and enter an address.
3. The server obtains a road route from an explicitly configured HTTPS routing provider. Customer-supplied distance or fee values are never trusted.
4. The server applies ETG-approved pricing rules and returns a transparent quote before order confirmation.
5. The accepted quote is snapshotted on the order. Changes to a seller location or future pricing rules must not rewrite an existing order.
6. If the route cannot be verified, the system requests manual delivery review or an approved address-based quote. It must not silently charge using straight-line distance.

## Pricing policy

A future owner-controlled delivery policy must define currency, base fee, rate per road kilometre, minimum fee, supported delivery zones, maximum service distance, bulky/fragile/weight surcharges, rounding, quote expiry and manual-review thresholds. Do not hardcode a public rate or accept rate/minimum values from the customer.

The initial formula is: fee = max(minimum fee, base fee + road distance in kilometres multiplied by the approved rate per kilometre). The result rounds up to a whole currency unit. Rates are configuration inputs; illustrative rates are not approved tariffs.

## Multiple sellers

For an order with items from different sellers, create a seller-scoped fulfilment/delivery leg for each distinct collection point. Quote each leg independently, then sum the leg fees into the order shipping fee. Items sold directly by Enock Shopping use an ETG-controlled warehouse/collection point. A single customer destination is shared across legs. The customer sees the per-store breakdown and total before paying.

## Central payment and finance

- Order.total remains authoritative: merchandise subtotal + approved delivery fees + any assessed tax.
- Payment initialization already uses order.total; after checkout integration, this naturally includes delivery charges.
- Keep transport charges separate from merchandise and seller commission liabilities in the finance ledger.
- Record who provides/earns the delivery fee (ETG fleet, third-party carrier or seller-arranged delivery), carrier cost, customer charge, margin, currency, quote/provider reference and settlement evidence.
- Reconcile central collections and carrier payments independently. Never assume all transport revenue belongs to ETG where a carrier/seller is entitled to a share.
- No live collection or disbursement is authorized by this design.

## Privacy, fraud and safety

- Request GPS only after a clear user action and explain why it is needed. Allow manual pin/address entry.
- Use customer destination coordinates only for quoting and fulfilment, restrict access to authorised order participants, and apply retention/deletion rules.
- Validate coordinate ranges, route response shape, distance and duration. Enforce HTTPS and bounded request timeouts.
- Do not expose private routing credentials or provider responses to customers.
- Prevent client-side price tampering by calculating the quote on the server.
- Snapshot the approved quote on order creation; use quote expiry and re-quote confirmation when the destination or cart changes.
- Apply rate limits and anti-abuse controls to route requests.

## Foundation delivered

- shipping/distance.py validates coordinates, requests a road route from a configured HTTPS OSRM-compatible endpoint, rejects missing/invalid routes and calculates a deterministic transport fee.
- shipping/test_distance.py covers invalid coordinates, fail-closed provider configuration, HTTPS enforcement, route parsing, no-route behaviour, fee calculation, rounding and minimum fees.
- The routing service is not configured by default. No third-party endpoint, live customer location collection, seller coordinates, delivery tariff, checkout integration, ledger posting or payment activation has been added in this foundation increment.

## Remaining implementation gates

1. Seller store GPS/address profile and seller-controlled location update workflow with verification/audit.
2. Customer delivery pin/address consent and checkout UI/API.
3. Owner-managed delivery pricing policy and quote endpoint with expiry, distance/service-area limits and multiple seller legs.
4. Immutable order delivery quote snapshots and checkout total integration.
5. Finance ledger classification, carrier payable/cost reconciliation, refund/cancellation allocation and reporting.
6. Automated tests for permissions, spoofed client fees, multiple sellers, stale quotes, route failures, order totals and payment amount matching.
7. Configure and contract-test a routing provider; review availability, pricing, privacy terms and Uganda road coverage.
8. Complete staging/sandbox tests and obtain explicit owner approval before production migration, deployment or real-money collection.


## Seller collection-point location workflow (foundation)
- [x] Add seller store address, latitude and longitude fields to SellerProfile.
- [x] Allow the authenticated seller owner to submit/update their own collection-point address and GPS coordinates through the existing seller profile API.
- [x] Validate latitude/longitude ranges and require both coordinates together.
- [x] Keep verification status, verifier and timestamp read-only to sellers.
- [x] Add an audited verification endpoint for ETG Logistics or Shopping supervisors and Group Owner.
- [x] Invalidate prior verification automatically whenever seller address or coordinates change.
- [x] Add seller location API/security tests.
- [ ] Add an interactive browser GPS/map-pin capture experience and consent explanation in seller dashboard.
- [ ] Add equivalent manual pin/address entry for customers and consent-driven browser geolocation.
- [ ] Implement owner-controlled tariffs, route quote API, multiple seller delivery legs and order snapshots.


## Customer delivery-location and GPS-consent API (foundation)
- [x] Add authenticated customer-owned saved delivery locations with label and manual address.
- [x] Support optional GPS latitude/longitude only when the customer explicitly submits GPS consent.
- [x] Record consent timestamp server-side and keep the consent text version available for policy updates.
- [x] Validate coordinate ranges and paired coordinate submission.
- [x] Scope list/detail/update/delete operations to the authenticated customer; other customers cannot read or alter the location.
- [x] Add API tests for manual addresses, GPS consent, private ownership and invalid coordinates.
- [ ] Add customer checkout UI with a clear explanation, browser geolocation permission request, map pin and manual address fallback.
- [ ] Connect selected delivery location to a server-calculated route quote; do not trust browser distance or fee values.


### Seller location privacy controls
- Seller GPS coordinates and exact collection-point address are write-only in public seller profile representations.
- A dedicated `/api/sellers/{id}/store-location/` endpoint exposes exact location only to the seller owner and authorised ETG Shopping/Logistics supervisors.
- Location edits remain restricted to the seller owner or Shopping supervisor; verification is a separate audited supervisor action.
- Automated tests cover public response redaction and cross-customer denial.

## Owner-managed tariff configuration foundation (partial)
- Added `shipping.DeliveryTariff` and migration `shipping.0015_delivery_tariff`.
- Tariffs store a zone, three-letter currency, base fee, per-kilometre rate, minimum fee, maximum service distance and effective dates.
- New tariffs default to inactive; no tariff is silently activated and no public rates are hardcoded.
- Django admin tariff management is restricted to Group Owner/superuser. Admin changes are recorded through Django's admin log.
- Model validation and database constraints reject negative prices and non-positive distance limits.
- Automated model tests cover valid UGX configuration, negative values, invalid currency/date range and distance limits.
- This is configuration only: no quote endpoint, route-provider call, order delivery leg, accepted quote snapshot or checkout charge has been connected yet.

## Server-side customer delivery quote endpoint (new foundation)
- Added `POST /api/shipping/delivery-quotes/` for authenticated customers.
- Request accepts only `seller_id` and `delivery_location_id` as quote selectors. Any client-supplied distance or fee is ignored.
- The service loads seller coordinates from the verified seller profile and customer coordinates from that customer's own saved location. It requires explicit, timestamped GPS consent and a verified seller collection point.
- The service selects an active owner tariff matching seller currency and country zone, calls the configured HTTPS road-routing provider, enforces the tariff's maximum service distance and calculates the fee on the server.
- A successful request creates an immutable `DeliveryQuote` snapshot containing seller/customer/location/tariff references, road distance, duration, currency, fee, routing provider and 15-minute expiry.
- Quote responses do not expose exact seller/customer coordinates or addresses. Customers cannot quote against another customer's saved location.
- Added `shipping.0016_delivery_quote`, quote tests and a read-only Group Owner audit view for quote records.
- No live routing provider is configured by this code change. Without `ETG_ROUTING_API_BASE_URL`, quote creation fails closed. This endpoint does not yet attach a quote to an order, aggregate multi-seller legs, change checkout totals, or initiate/confirm payments.
- Follow-up hardening: each quote now snapshots the exact seller-origin and customer-destination coordinates used by the routing call, plus the tariff base fee, per-kilometre rate and minimum fee. This preserves the pricing inputs even if either saved location or the live tariff is later edited.
- Migration `shipping.0017_delivery_quote_snapshots` backfills these fields from the linked seller, customer location and tariff. It deliberately stops if an existing quote lacks the GPS inputs required to make a truthful historical snapshot; such records must be reviewed rather than assigned invented coordinates.

## Checkout and central payment total integration (new; automated verification pending)
- Seller-backed marketplace items now require one unexpired delivery quote for each distinct seller. The checkout request supplies `delivery_quote_references`; the server verifies customer ownership, quote expiry, currency, seller coverage, single destination, current seller verification and unchanged route coordinates.
- A quote cannot be reused for another order because `OrderDeliveryLeg` has a one-to-one relationship with the quote. Each order can have only one delivery leg per seller.
- Checkout sums the accepted seller delivery fees into `Order.shipping_fee` and `Order.total`. The existing payment initialization uses `Order.total`, so the centrally collected amount now includes those accepted delivery charges.
- The order response includes a customer-safe per-seller fee/distance breakdown. Exact GPS coordinates and private addresses are not included in the delivery-leg response.
- Platform-owned products can still be checked out without seller quotes; their fulfilment origin has not yet been configured as a verified ETG distribution point.
- Added `shipping.0018_order_delivery_leg` and checkout tests for quote-required seller orders and fee inclusion. The quote-to-checkout integration is committed but must pass exact-commit CI before it is treated as verified.
- Finance posting of delivery revenue and carrier payables, refund allocation for delivery charges, checkout UI for obtaining and selecting quotes, and real routing provider configuration remain outstanding.

## ETG Finance delivery-fee recognition (new foundation)
- Added `DeliveryFeePostingMap` with one active mapping from the central clearing asset account to a dedicated delivery-income account. Both accounts must be active, different and of the correct account types.
- After authenticated provider confirmation marks the payment successful, ETG Finance creates a balanced, idempotent journal for the order's delivery legs: debit central clearing and credit delivery income. This is separate from product sales, seller commission and seller payable recognition.
- If the Finance map is missing or the posting cannot be completed, the confirmed payment is not reversed. A Finance audit event records `delivery_fee_posting_pending`.
- Finance supervisors can retry posting through `POST /api/admin/group-finance/delivery-fees/orders/{order_id}/post/`. The endpoint requires a successful payment record and existing delivery legs; duplicate requests return the same posted journal.
- Added migration `group_finance.0012_delivery_fee_posting_map` and automated tests for balanced journal amounts, idempotency and missing-map behaviour.
- Carrier expenses/payables are not automatically created yet. They must be recorded from verified carrier invoices or settlement evidence using the existing Finance expense and ledger workflows; delivery fee income must not be treated as carrier profit until those costs are recorded.
- Shipment QR + OTP verification code was not replaced or repurposed by GPS or Finance changes. It remains a separate recipient-identity checkpoint; payment-receipt QR remains a separate future feature.

