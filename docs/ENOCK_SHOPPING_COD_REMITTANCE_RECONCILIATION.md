# Enock Shopping Cash-on-Delivery Remittance Reconciliation

**Owner:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Status:** Design specification; COD remains excluded from courier earning release  
**Scope:** COD cash custody, bank deposit evidence, central collection reconciliation and downstream Finance posting.

## Non-negotiable rule

A courier's report that cash was collected is a claim, not proof of payment. A photograph, receipt number or delivery QR scan by itself must not mark an order paid. The system must not release seller proceeds or courier earnings until Finance independently reconciles the cash against a verified deposit into ETG's approved central account.

The existing shipment QR + shipment-bound OTP and delivery-proof workflow remains authoritative for delivery. It does not establish cash receipt or deposit.

## Required lifecycle

1. **COD order accepted:** Order is explicitly marked COD. The expected amount and currency are snapshotted from the order total, including accepted delivery fees and applicable taxes.
2. **Delivery confirmed:** The existing QR/OTP checkpoint and normal delivery-proof transition must succeed. The order may be delivered while its payment remains pending.
3. **Courier cash declaration:** The assigned courier submits amount received, currency, collection timestamp, shipment/order reference and a non-sensitive evidence reference. This is a declaration only; it creates no successful Payment and no journal posting.
4. **Cash custody handover (where applicable):** If cash is handed to a hub/agent, record the receiving staff member, handover time, amount, currency and dual acknowledgement. A courier cannot acknowledge receipt on behalf of the receiver.
5. **Central deposit record:** An authorised Finance cashier records the bank/mobile-money merchant deposit reference, approved ETG destination account identifier, deposit date, amount, currency and bank/provider evidence reference. Never store account PINs, OTPs or credentials.
6. **Independent reconciliation:** A different Finance approver compares the COD declaration, delivery record, deposit evidence and authoritative bank/provider statement. Exact order, amount, currency and deposit reference must match. Partial, excess, duplicate, reversed, stale or ambiguous deposits remain in exception review.
7. **Payment confirmation:** Only the reconciliation service may create/confirm the COD Payment as succeeded, with a unique internal reference linked to the verified deposit and order. The service must call the same central payment-success posting pathway used for provider-confirmed online payments.
8. **Downstream accounting:** Reuse existing verified payment effects: order paid transition, seller commission/liability posting, delivery-fee income posting, payment event/audit and reconciliation references. Do not duplicate or omit these postings.
9. **Courier earnings:** Only after authoritative payment confirmation may the held courier earning move to Finance review. Seller payout remains independently subject to seller-specific settlement controls.

## Separation of duties

- Courier may submit a cash declaration but cannot verify a deposit, approve reconciliation, change the central account destination or release their own earning.
- Deposit recorder cannot approve their own reconciliation.
- Delivery actor cannot approve the same order's cash reconciliation.
- Reconciliation approver cannot be the courier, delivery actor, declaration submitter or deposit recorder.
- Finance approval and actual payout execution remain separate roles.
- Group Owner retains authority over Finance roles and approved central deposit destinations.
- Every create, edit, reject, match, reverse and exception resolution is append-only audited. Evidence records are not silently overwritten or deleted.

## Data model proposal

- CODCashDeclaration: one per COD shipment/order; courier, declared amount/currency, collected_at, evidence reference, status and immutable order-total snapshot.
- CODCashHandover: optional custody transfer with sender/receiver, dual acknowledgement and amount/currency.
- CODDeposit: central destination reference, bank/provider deposit reference, deposit amount/currency/time, evidence reference, recorder and immutable status history.
- CODReconciliation: links declaration and deposit; exact matched amount/currency, independent submitter/approver, decision, reason, approval timestamp and unique deposit allocation.
- CODReconciliationEvent: append-only audit events.
- Enforce database uniqueness so a deposit cannot be allocated twice and a COD order cannot receive duplicate successful cash payments. Store masked account details and opaque provider references only.

## Matching and exception policy

- Automatic match is permitted only when the unique COD order reference, currency, exact expected amount and authoritative deposit evidence all agree.
- A bank statement import or verified provider API is preferred over manually typed receipt details.
- Manual statement evidence requires independent two-person verification and retained evidence reference.
- Partial deposits and multi-order central deposits are now handled by the allocation foundation with pending/approved balance reservations. Cash shortages, excess cash, reversed deposits, duplicate references and missing evidence remain exception cases; do not approximate or auto-clear them.
- Never treat a courier's cash declaration as a bank deposit.
- Never create Payment.Status.SUCCEEDED from a client request, courier endpoint, QR scan, uploaded image alone or admin status edit.

## Safe implementation sequence

1. **Foundation implemented, CI pending:** `payments/services.py` now contains a reusable transaction-safe confirmation service, and MTN MoMo status refresh calls it. The service retains stock, commission, delivery-fee and seller-notification effects. Full CI must pass before this foundation is accepted.
2. **Core workflow implemented; CI pending:** immutable COD declaration/deposit/reconciliation records, courier declaration API, Finance deposit and reconciliation APIs, strict amount/currency matching, two-person approval, approved destination allowlist, and shared verified-payment posting. Partial or mismatched amounts are held for exception review.
3. Add strict two-person approval, unique allocation, amount/currency/order matching, immutable evidence snapshots and idempotency.
4. Invoke the shared payment-success service only after independent reconciliation approval.
5. Add integration tests proving seller commission, delivery-fee journal, order state, payment events and courier hold resolution occur exactly once.
6. Test partial, excess, duplicate, reversed, wrong-currency, wrong-order, unauthorised, self-approval and concurrent reconciliation attempts.
7. Run full CI and migration checks on a disposable database, configure approved ETG central destination aliases, test with bank/provider evidence, then request explicit owner approval before any production migration or activation.

## Configuration and current limitations

- Configure `ETG_COD_APPROVED_DESTINATION_CODES` as a comma-separated allowlist of non-secret ETG central-account aliases before Finance can record a deposit. Do not put bank account numbers or credentials in this setting.
- The deposit API records the cashier's statement reference; it does not connect to a bank or independently verify the statement. Independent supervisor review remains mandatory.
- COD declaration endpoint: `POST /api/payments/cod/declarations/`.
- Finance endpoints: `POST /api/admin/group-finance/cod-deposits/`, `GET/POST /api/admin/group-finance/cod-reconciliations/`, and `POST /api/admin/group-finance/cod-reconciliations/{id}/approve/` or `/reject/`.

## Current limitations

- COD courier earnings remain on hold until the payment is linked to an approved COD reconciliation; only then may Finance separately resolve the earning hold.
- No bank-statement API/import integration exists. Finance must independently inspect the statement evidence reference; manually entered deposit records are not themselves proof until a different Finance supervisor approves the reconciliation.
- Shared verified-payment confirmation service has been extracted and regression tests added; latest full CI validation is still required before COD can reuse it.
- No real bank deposit, payment or payout is performed by this design.
- No production migration, deployment or payment activation is authorised by this document.

## Deposit reversal control added

- COD central deposits now have an explicit recorded/reversed state and an append-only deposit event trail.
- A Finance supervisor can reverse an unused deposit through `POST /api/admin/group-finance/cod-deposits/{id}/reverse/`, with a mandatory reason/evidence reference.
- The original deposit record and provider reference are retained; the reversal is audited in both the deposit event stream and Finance audit log.
- The deposit recorder cannot reverse their own record.
- A deposit already linked to a reconciliation cannot be reversed through this endpoint. Pending/rejected reconciliation records must be dealt with separately; an approved COD payment requires the formal payment reversal/refund workflow.
- Reversed deposits are excluded from the unallocated-deposit queue and cannot be allocated or approved.
- The courier declaration must still match the exact full order total/currency. Central deposits may be allocated partially or across orders, but only independently approved allocations whose aggregate equals the full order total can confirm payment.


## Migration preflight safeguard
The allocation migration now performs a read-only legacy reconciliation/deposit integrity pass before altering the schema. It stops on missing deposits, invalid/overfunded matches, currency mismatch, absent provider/statement evidence, unavailable deposits or inconsistent decision-state evidence. This prevents a questionable legacy record from being silently transformed; it does not replace a verified backup and disposable-database rehearsal.
