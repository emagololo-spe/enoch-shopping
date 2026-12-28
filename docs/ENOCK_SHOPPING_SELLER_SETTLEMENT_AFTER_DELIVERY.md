# Seller settlement after verified delivery

**Owner:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Status:** Design and implementation requirements; not a live payout feature  
**Scope:** Enock Shopping central collections, shipment QR/OTP verification, seller settlement and ETG Finance.

## Intended customer and seller outcome

A seller should become eligible for settlement only after all of the following are true:

1. The order's payment has been independently confirmed by the configured payment provider for the exact order amount, currency and reference.
2. The delivery person completes the existing shipment-specific customer QR and one-time-password (OTP) verification.
3. The shipment/order reaches the authoritative delivered state through the normal logistics transition and delivery-proof workflow.
4. Finance checks refunds, disputes, reversals, chargebacks, seller commission, fees and any other lawful hold.
5. A Finance-authorised settlement workflow creates a payout against the seller's pre-verified payout destination.

The QR scan is evidence of recipient/delivery verification. It is not payment confirmation, proof of funds in ETG's merchant account, or an instruction to change the payout destination.

## Payout destination ownership and verification

- The seller, while authenticated in their own seller account, submits a mobile-money or bank payout destination in a private seller payment profile.
- The seller may update their own destination, but every change immediately invalidates the previous verification and places the new destination in a pending-review state.
- Finance verifies the account holder and destination through the relevant bank/provider onboarding process. Only a provider-issued opaque recipient token/reference and a masked display value should be retained where supported.
- Never store mobile-money PINs, OTPs, passwords, card security codes or full bank/mobile-money credentials in ordinary application fields, logs, analytics, QR payloads or delivery-person devices.
- Delivery personnel cannot create, edit, verify or override seller payout details.
- The QR scan page must not display full payout information. It should only show whether delivery verification succeeded and whether the shipment is complete.

## Settlement controls

- A delivery event creates or updates settlement eligibility; it must not itself send money.
- Create an idempotent seller settlement liability/payout record only once per eligible order/seller/currency.
- For multi-seller orders, calculate each seller's payable amount from that seller's own paid items, approved commission agreement, refunds/reversals and other authorised adjustments. Delivery fees and carrier costs remain separate finance lines.
- Apply a configurable risk/returns hold before release. A delivery confirmation must not bypass an open refund, dispute, fraud review or unverified central collection.
- Separate payout preparation, approval and execution. The creator cannot approve their own payout; the approver cannot be the executor. Apply role-scoped Finance permissions and append-only audit events.
- Record provider request/reference, authenticated provider result, amount, currency, timestamp, idempotency key, destination reference (masked/opaque), settlement evidence and actor IDs.
- Mark a payout paid only after an authenticated provider success response or independently reconciled bank/mobile-money evidence. A submitted request or a manual status edit is not proof of settlement.
- Failed, timed-out or ambiguous provider calls must be reconciled by idempotency key and provider status before retrying; never create duplicate payouts.
- Reconcile the central merchant collection, seller liabilities, platform commission, delivery income, carrier payables and payout clearing entries in ETG Finance.

## Existing foundations to preserve

- Enock Shopping already uses central collection through ETG-configured merchant credentials; seller split-payment is not used at checkout.
- Seller payout records and seller payout audit events exist, and the existing payout model requires provider reference, settlement evidence, refund reconciliation and settlement actor/time before a payout can be marked paid.
- Seller commission snapshots and seller-liability accounting are already part of the payment/finance flow.
- Shipment QR plus shipment-bound six-digit OTP verification exists with expiry, attempt limits, single-use challenges and shipment matching.
- Shipment QR/OTP verification must remain separate from payment QR/receipt verification.
- The delivery QR/OTP flow must not be weakened or bypassed to trigger settlement.
- GPS delivery legs and delivery-fee finance posting are separate from seller merchandise proceeds.

## Implementation sequence

1. Inspect and test the complete shipment delivery transition and existing seller payout request/review/settle APIs.
2. Add private seller payout destination submission and Finance verification, with masked values and opaque provider references only.
3. Add an immutable, idempotent seller settlement eligibility record tied to paid order, delivered shipment and seller-specific order items.
4. Add Finance review/approval with refund/dispute and commission reconciliation.
5. Add provider-specific disbursement adapters only after current official API contracts, sandbox credentials, recipient validation, callback authentication, replay protection and idempotency behaviour are verified.
6. Add settlement status, receipts and notifications for the seller without exposing private destination data.
7. Add automated tests for QR verification without payment, payment without delivery, duplicate QR scans, multi-seller allocation, changed payout destination, unverified destination, open refund/dispute, duplicate payout request, provider timeout/retry, failed payout and unauthorised delivery-person access.
8. Run CI and migration checks. Rehearse migrations and payouts against isolated test data before requesting owner approval for production changes.

## Current limitations and no-go controls

- No live seller disbursement API is activated by this design. Existing seller payout records may capture manual/evidenced settlement; that is not automatic provider payout.
- Provider-specific payout contracts and credentials must not be guessed or hardcoded.
- No production migrations, live provider calls, real-money payouts, deployment or external notifications are authorised by this document.
- If the intended recipient is the delivery courier rather than the seller, use a separate courier earnings and carrier-settlement ledger. Do not route seller proceeds to a number typed by a courier after scanning the QR.
