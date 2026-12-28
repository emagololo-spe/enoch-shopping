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
