# Enock Shopping QR verification status

**Review date:** 2026-12-27  
**Branch reviewed:** `solid-invention`  
**Status:** Shipment QR + OTP verification is implemented in source with automated tests; payment-receipt QR verification is not established as implemented.

## Existing shipment QR workflow

- `users/verification.py` creates a customer QR credential using the `qrcode` library. The QR payload uses the `ETG-CUSTOMER-V1:` prefix and a random credential token.
- Customer QR credentials are rotated/revoked through the customer-verification credential model. The raw token is not intended to be stored as a reusable plaintext credential.
- `shipping/templates/shipping/verification_console.html` provides a staff-only shipment QR and OTP console.
- The browser scanner uses the native `BarcodeDetector` API when supported and provides a manual credential fallback when native camera scanning is unavailable.
- `shipping/views.py` verifies that the QR credential belongs to the customer attached to the selected shipment and that a shipment-bound six-digit OTP challenge is valid.
- Delivery completion is separately gated by successful delivery-purpose QR + OTP verification and a recorded delivery proof. QR verification alone does not mark a shipment delivered.
- `shipping/tests.py` includes tests for one-time use, wrong OTP attempts, expiry, binding the challenge to the correct shipment/customer, staff-only console access and delivery-proof gating.

## What this does not yet prove

- This shipment QR is not a payment receipt QR.
- It does not, by itself, prove that a payment reached ETG's central merchant account.
- A successful scan must not be treated as payment confirmation or seller-settlement authorization.
- The current repository review confirms source and test coverage, but runtime/CI success must be checked on the exact current commit before calling the workflow fully verified.

## Required payment-receipt QR design

A separate payment receipt QR should contain only a random, non-guessable receipt verification reference or signed opaque token—not customer phone numbers, account numbers, private addresses, payment credentials or raw provider secrets.

The public verification page/API should show only minimal safe information:
- ETG/Enock Shopping receipt authenticity.
- Order/receipt reference in masked or public-safe form.
- Currency and amount collected.
- Payment status based on authenticated provider confirmation.
- Payment date/time and method label.
- Whether the receipt was refunded, reversed or remains valid.

The verification endpoint must read the server-side payment and immutable payment events. It must never mark an order paid because a QR was scanned. Provider authentication, amount/currency/reference matching, idempotency and reconciliation remain mandatory.

## Integration gates

1. Keep shipment QR + OTP verification intact and regression-tested.
2. Add immutable payment receipt references only after payment records are confirmed.
3. Generate a separate receipt QR after authenticated payment success—not on provider prompt or pending status.
4. Add a public, rate-limited receipt verification endpoint that reveals no private customer data.
5. Test tampering, guessed references, duplicate scans, refunds, reversals and cross-order access.
6. Connect receipt generation to the central ETG payment record and reconciliation workflow.
7. Do not activate live payments or claim receipt QR verification is live until provider sandbox tests and the exact branch CI pass.
