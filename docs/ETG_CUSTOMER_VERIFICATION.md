# ETG Customer QR and OTP Verification

## Purpose and security boundary

This service proves control of an account contact channel and validates an active ETG customer-account credential. It is not government-issued identity verification, KYC, proof of payment, or proof that an order may be handed over.

QR payload format: `ETG-CUSTOMER-V1:<random-token>`. The QR contains no customer name, email, phone number, password, OTP, order details or financial data. The database stores a keyed SHA-256 hash, not the bearer token. The raw token is returned only when the QR is issued/refreshed.

QR credentials expire after one year. Refresh revokes all older active credentials. Customers can revoke their own QR. A contact change resets the corresponding verified flag and revokes active QR credentials.

OTP policy: six digits, five-minute expiry, one use, five attempts per code, and at most five code requests per user per hour. The code hash is stored, not the code. Confirmation is bound to the current email/phone value.

## API endpoints

All paths are under `/api/users/`. OTP request/confirmation and QR refresh/revoke require an authenticated session.

### Request email OTP

`POST /api/users/verification/request-otp/`

```json
{"channel":"email"}
```

### Request SMS OTP

`POST /api/users/verification/request-otp/`

```json
{"channel":"sms"}
```

SMS intentionally returns unavailable until `ETG_SMS_BACKEND` is configured. The setting must be a dotted Python import path to a callable accepting `(destination, message)`. The callable must use an approved SMS provider, handle provider errors, and never log OTP message bodies.

### Confirm OTP and issue QR

`POST /api/users/verification/confirm-otp/`

```json
{"purpose":"verify_email","code":"123456"}
```

Use `verify_phone` for an SMS code. Successful confirmation returns a QR PNG data URI, expiry and short hint. Treat the response as a bearer credential and do not expose it in public pages, analytics or logs.

### Refresh/revoke QR

- `POST /api/users/verification/qr/refresh/` — requires a verified email or phone; rotates credential.
- `POST /api/users/verification/qr/revoke/` — revokes the current user's active credentials.

### Verify a scanned QR

`POST /api/users/verification/qr/verify/`

```json
{"payload":"ETG-CUSTOMER-V1:<scanned-token>"}
```

Only staff or seller-role accounts may use the scanner API. The response intentionally returns only a pseudonymous customer reference and validity result, not PII. Seller-role access should be tightened to verified seller profiles before public rollout.

## Delivery configuration

Email uses Django's configured email backend. Production must set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` and `DEFAULT_FROM_EMAIL` as protected environment variables. Do not commit credentials.

SMS requires an approved provider integration and protected API credentials. It is not live in the repository until a real backend is installed, configured and end-to-end tested. Users can choose email when SMS is unavailable.

## Next required milestones

1. Security Centre UI now supports OTP request/confirmation, QR display, download/save, refresh and revoke.
2. Add camera-based QR scanner UI for authorised staff/sellers, with explicit permission prompts.
3. Tighten scanner permission to verified seller profiles or staff.
4. Create transaction-bound one-time QR/OTP challenges for order pickup and delivery. Bind challenges to order/shipment, customer, authorised staff, purpose, expiry and one-time consumption.
5. Add login/device-risk MFA and recovery controls.
6. Configure real email and SMS providers, verify delivery, monitor abuse, and complete security review before production activation.


## Shipment-bound QR + OTP challenge (implementation milestone)

Staff-only API endpoints:
- `POST /api/shipping/shipments/{id}/verification/request/` with `{"purpose":"collection"}` or `{"purpose":"delivery"}`.
- `POST /api/shipping/shipments/{id}/verification/confirm/` with `{"challenge_id":123,"code":"123456","qr_token":"..."}`.

A challenge is bound to one shipment, its order's customer and a purpose. It expires after five minutes, allows at most five OTP attempts, and issuance is limited per shipment/purpose. The OTP is delivered only to the customer's verified email; SMS is not used for this workflow. Confirmation requires both the active customer QR credential and the matching OTP. Raw OTP and QR tokens are never stored in the challenge or audit event. Staff identity and verification outcomes are recorded in append-only events. Replays, expired challenges, cross-shipment challenge IDs and non-staff access are rejected.

Important: this verifies identity for the selected shipment but does not itself change shipment/order status or create delivery proof. Staff must still use the existing authorised fulfilment transition and delivery-proof workflow. Collection and delivery verification are separate purposes. The customer must have a verified email and an active account. Camera scanner UI and real-world staff device rollout remain pending.


## Staff scanner console

Staff access: `/business-os/shipment-verification/`. The console supports shipment ID selection, collection/delivery purpose selection, email OTP issuance, challenge ID display, QR scanning with the browser BarcodeDetector API when available, manual QR payload entry as a fallback, and OTP + QR confirmation. It calls the staff-only shipment verification API. The scanner requires camera permission and a browser that supports BarcodeDetector; camera access is normally restricted to secure contexts (HTTPS). After successful delivery-purpose verification, the console unlocks a separate recipient/method delivery-proof form and can call the existing staff transition endpoint to mark that same shipment delivered. The backend independently enforces the verified delivery checkpoint and proof; collection-purpose verification cannot unlock delivery. Non-staff users are redirected away from the console.


## Verification audit history

Staff can read the latest 20 shipment verification events through `GET /api/shipping/shipments/{id}/verification/history/` or the scanner console. The response contains purpose, result, event detail, staff username and timestamp; it excludes customer contact information and QR/OTP secrets. Access is staff-only.


## Enock Shopping Center customer order integration

The authenticated marketplace order detail page loads the order through the existing owner-scoped GET /api/orders/{id}/ endpoint. The response includes a shipment_summary when a shipment exists: tracking number, status, estimated/actual delivery dates and the latest event title/time. The customer sees this information inside Enock Shopping Center's order progress panel.

The summary deliberately excludes courier GPS coordinates, destination coordinates, internal event descriptions, private location notes and verification secrets. Order ownership remains enforced by the order API queryset; another customer's order returns not found. The shipment-bound QR + OTP scanner remains a staff-only ETG Business OS operation.

## Delivery completion security gate

The staff shipment transition endpoint refuses the `delivered` transition unless the same shipment has a consumed, successful verification challenge whose purpose is `delivery`. The evidence is written only by the staff-only QR + OTP confirmation endpoint, after the customer's active QR credential matches the order owner and the shipment-bound email OTP succeeds. The successful verification event must be no more than 15 minutes old when staff completes delivery; older checks must be repeated. A delivery-proof record (recipient and method) remains separately mandatory. The successful checkpoint does not itself mark the order delivered; staff must complete the normal transition with delivery proof. Collection-purpose verification cannot unlock delivery. This is enforced in the fulfilment service as well as the API layer, so other callers cannot bypass the rule.

The staff console now supports the final delivery step after verification: it captures recipient name, delivery method and an optional handover note, then submits the Delivered transition. The button is bound to the shipment ID that passed verification and is reset if the shipment or purpose changes. The transition endpoint remains the authority and rejects completion without a successful delivery-purpose checkpoint and valid proof.
