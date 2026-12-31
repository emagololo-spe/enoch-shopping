# Delivery checkout implementation status

Last reviewed: 2026-12-28
Branch: `solid-invention`

## Verified server-side foundations

- Customer delivery locations are authenticated and scoped to the current user at `/api/shipping/delivery-locations/`.
- GPS coordinates require explicit consent; coordinates are validated and consent metadata is recorded.
- Delivery quotes are created at `/api/shipping/delivery-quotes/` from server-owned seller pickup coordinates, customer-owned saved locations, active owner-managed tariffs, and a road-route provider.
- Quote creation rejects unverified seller locations, missing consent, missing/inactive tariffs, and routes beyond the configured service distance.
- Quotes are short-lived immutable snapshots. A quote can be attached to only one order through the one-to-one `OrderDeliveryLeg.quote` relationship.
- Marketplace checkout requires exactly one current quote per seller, verifies the common destination and unchanged coordinates/address, and calculates shipping from quote snapshots. Client-supplied prices and distances are not trusted.
- Order total is calculated as subtotal + shipping fee + tax. Delivery legs preserve each seller's fee and distance.
- Payment initiation uses the persisted order total. Delivery-fee finance posting is handled through the ETG Finance posting map; provider confirmation and reconciliation remain separately controlled.

## Current customer-interface status

The storefront checkout template is still a preview. Its order button is disabled and explicitly tells customers that orders cannot yet be placed or payments collected. The server-side checkout API is not evidence that the customer-facing checkout flow is production-ready.

## Next implementation acceptance criteria

1. Require authentication before displaying or saving private delivery locations.
2. Let the customer choose a saved location or enter a manual address. Never request browser geolocation until the customer explicitly opts in.
3. Explain why GPS is requested, what coordinates are stored, and how to proceed without GPS. Manual-address-only checkout must not silently invent a road distance or fee.
4. Display one route quote per marketplace seller, with seller/store identity, road distance, tariff-derived fee, currency, expiry, and a clear unavailable/out-of-area state.
5. Refresh expired quotes and invalidate quotes when the destination, seller pickup location, cart seller set, or currency changes.
6. Show subtotal, per-seller delivery fees, tax status, discounts only when actually applied, and final payable total from server-calculated values.
7. Submit only quote references to checkout; never submit client-calculated delivery prices or distances as authoritative values.
8. Keep the place-order action disabled until payment-provider readiness, stock reservation, refund handling, and finance reconciliation are verified end to end.
9. Add automated tests for multiple sellers, reused/expired quotes, changed destination, changed seller origin, mixed currencies, quote/checkout total equality, and payment amount equality.
10. Keep external routing, mobile-money, card, and courier integrations labelled as unavailable or pending until credentials, provider approval, and live end-to-end verification exist.

## Safety and deployment boundary

Do not enable public order placement, collect real payments, run production migrations, or deploy solely because the API tests pass. The customer interface and the full order/payment/finance workflow must pass acceptance tests first.

## Verified API contract and manual-address gap (28 Dec 2026)

### Existing API contract

- Save/list customer locations: `/api/shipping/delivery-locations/` (authenticated; customer-scoped).
- Create one seller quote: `POST /api/shipping/delivery-quotes/` with `seller_id` and `delivery_location_id`.
- Quote response includes `quote_reference`, `seller_id`, `distance_km`, `duration_seconds`, `currency`, `delivery_fee`, and `expires_at`.
- Quote creation currently requires a saved location with both coordinates, recorded GPS consent, and a verified seller pickup pin.
- Checkout accepts `delivery_quote_references`: exactly one valid, unexpired, customer-owned quote for each marketplace seller. The server verifies the seller set and shared destination.
- Product API exposes the seller relationship as the product `seller` field; the UI must derive seller IDs from refreshed server catalogue data, never from editable local cart prices.

### Manual-address fallback is not yet a priced delivery path

A customer may save an address without GPS, but the automatic road-distance quote service intentionally rejects that location. There is currently no verified manual-distance/manual-fee approval endpoint. Therefore:
- Never fabricate a distance or delivery fee from an address string.
- Never submit a marketplace order without the required valid quote for every seller.
- The customer UI must clearly say that a manual-only address requires an ETG logistics review before a fee can be confirmed.
- Next backend milestone: introduce an auditable manual delivery assessment workflow with staff permission, configured fee controls, expiry, customer-visible approval, immutable quote snapshots, and seller/order binding. Do not bypass the existing quote ownership, expiry, or checkout checks.

### UI implementation sequence

1. Render saved addresses from the authenticated locations endpoint.
2. Add manual address creation without requesting geolocation.
3. Add a separate, explicit GPS-consent action; call browser geolocation only after the customer activates it.
4. Save the consented pin, then request one quote per distinct seller represented in the refreshed cart catalogue.
5. Display per-seller quote fee, route distance, currency, expiry, and errors.
6. For manual-only addresses, show “fee pending logistics review” and keep order placement unavailable until the manual assessment is approved and bound to the order.
7. Keep the place-order action disabled until full server-side order, stock, payment, refund, and finance tests pass.

## Manual delivery assessment design gate (28 Dec 2026)

The current `DeliveryQuote` schema requires origin and destination coordinates and records a measured road distance. A manual-address workflow must not create a synthetic coordinate, zero distance, or guessed route merely to satisfy that schema.

Implement the fallback in two deliberately separated records/stages:

1. **Manual assessment request** — customer-owned delivery location, selected verified seller, address snapshot, request timestamp, and status (pending, approved, rejected, cancelled). A request must be tied to the current customer and must not accept a fee, tariff, distance, reviewer, or status from the client.
2. **Assessment decision** — Logistics supervisor (or higher) records a reasoned decision using a current owner-managed tariff and an approved fee within that tariff's configured policy. The decision records reviewer, timestamp, currency, tariff and fee snapshots, expiry, and any route-distance provenance. A manual address without a verified route must explicitly have no road-distance value; it is a fee assessment, not a measured-distance quote.
3. **Customer acceptance** — customer must explicitly accept the approved amount before it can be converted into a checkout quote. Rejection, expiry, address edits, seller-origin changes, tariff-policy changes, or seller changes invalidate the assessment.
4. **Checkout quote binding** — extend the immutable quote model to distinguish automatic road-route quotes from approved manual assessments. Manual quotes must preserve nullable route coordinates/distance and reference the immutable assessment decision. Checkout must continue requiring exactly one unexpired customer-owned quote per seller, one shared destination, matching address snapshot, matching currency, and unused quote reference. The order delivery leg must retain the assessment reference for audit.
5. **Finance and customer display** — show the manual assessment label, seller, address, amount, currency, expiry and customer acceptance. Finance must post the same persisted order delivery amount; never accept a client-supplied amount at checkout.

### Permission and validation requirements

- Customer create/read/cancel operations are scoped to their own request and location.
- Assessment decisions require `has_division_access(user, "logistics", "supervisor")`; staff status alone is insufficient. Group Owner/superuser access remains governed by the central ETG access policy.
- Tariff configuration remains Group Owner-only, consistent with the current `DeliveryTariffAdmin` policy.
- Enforce legal state transitions under database transactions/row locks. Decision and acceptance events are append-only; no silent edits to approved fee snapshots.
- Reject negative fees, currency mismatch, inactive/out-of-date tariffs, expired assessments, unverified sellers, and requests for another customer's location.
- Add API, permission, immutability, concurrency, multi-seller checkout, changed-address, expiry, quote-use, order-total, and finance-posting regression tests before exposing the feature in the storefront.

### Implementation order

1. Add assessment and append-only event models plus migrations.
2. Add customer request/list/detail/cancel endpoints and Logistics supervisor decision endpoints.
3. Add customer acceptance and immutable conversion to a manual-mode `DeliveryQuote`.
4. Update checkout validation and `OrderDeliveryLeg` audit binding without weakening existing GPS quote validation.
5. Add storefront states and tests; keep the place-order control disabled until the full acceptance suite passes.

This design is a development specification, not a claim that manual assessment is already implemented or that manual-address orders can currently be placed.

