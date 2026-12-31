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


## Separate courier earnings and payout

The courier is a separate payee from the seller. Enock Shopping must maintain a distinct courier earnings ledger and payout destination profile; never reuse a seller payout record for courier compensation.

### Courier payment eligibility

1. A courier must be an active, approved delivery partner/driver (or an approved independent courier account) and the shipment must have an authenticated assignment to that courier.
2. The shipment must have a successful shipment-bound QR plus OTP delivery verification event, and the normal delivery-proof workflow must be completed.
3. The authoritative shipment status must be `DELIVERED`; a QR verification event by itself is insufficient.
4. The courier earnings amount must come from an owner/Logistics-approved rate or accepted dispatch-job offer, not from a number entered by the courier after scanning.
5. Finance validates exceptions, cancellations, returns, duplicate assignments, refunds and any carrier/partner share before approving release.
6. The courier submits their own mobile-money/bank details in a private courier profile. Finance independently verifies the recipient. Changes invalidate verification and hold future payouts until reverified.
7. Courier payout approval and execution are separate, audited actions. A courier cannot approve or settle their own earnings. The delivery person cannot edit seller payout details or choose a seller's destination.

### Accounting separation

- Seller proceeds: reduce the seller-payable liability against the seller's verified destination.
- Courier earnings: recognise a separate courier/carrier payable and reduce it only when a courier payout is confirmed and reconciled.
- Customer delivery fee: record as centrally collected delivery-fee income/clearing according to the configured ETG Finance map; do not assume the full customer delivery fee is the courier's earnings. The difference may cover platform operations, taxes, partner share or other approved costs.
- Multi-seller orders may have multiple seller settlement records and one or more courier legs. Allocate the carrier amount to the actual assigned shipment/leg and prevent duplicate payment.

### Courier payout data protection

- Keep mobile-money/bank destination details private from customers, sellers and other couriers.
- Prefer a provider-issued opaque recipient token and masked account display; never retain PINs, OTPs or passwords.
- Do not place payout details in QR codes, shipment labels, tracking URLs, delivery notes or client-side storage.
- Notify the courier of amount, currency, masked destination and payout status only after the appropriate workflow event.

### Courier implementation acceptance tests

- Unassigned or inactive courier cannot earn against a shipment.
- A courier cannot claim a shipment assigned to another courier/partner.
- QR verified without OTP, delivery proof or DELIVERED status does not release earnings.
- Duplicate QR scans or duplicate delivery events create one courier earning only.
- A changed or unverified courier destination blocks payout.
- Seller payout and courier payout have separate ledgers, references, permissions and journal postings.
- Courier cannot view or modify seller payout profile; seller cannot view or modify courier payout profile.
- Failed/ambiguous provider transfer is reconciled before retry; duplicate payout is prevented by idempotency.


## Implemented foundation — private payout destination profiles

The repository now contains private seller and courier payout destination registration and Finance verification foundations.

### Seller endpoints
- `GET/PUT /api/sellers/payout-destination/`
- Seller must own a verified seller profile.
- Seller submits method, provider name and a masked display value only.
- Full phone numbers, bank account numbers, PINs and OTPs are not accepted as destination values.
- Seller cannot submit verification status, provider recipient token or Finance evidence.

### Courier endpoints
- `GET/PUT /api/shipping/courier/payout-destination/`
- Requires an active approved independent delivery-partner application or an active fleet-driver account linked to the user.
- Courier can manage only their own masked payout destination.

### Finance verification endpoints
- `POST /api/admin/group-finance/payout-destinations/sellers/{seller_id}/verify/`
- `POST /api/admin/group-finance/payout-destinations/couriers/{user_id}/verify/`
- Requires ETG Finance supervisor access.
- Stores an opaque provider recipient reference and verification evidence reference; the API never returns the opaque token.
- Verification is separately audited in ETG Finance.
- Any change to method, provider or masked destination resets verification and clears the old provider reference and audit fields.

### Seller payout safeguards added
- New seller payout requests require a Finance-verified payout destination.
- Payout requests cannot override the verified method or destination.
- Only approved commission entries belonging to orders with authoritative `DELIVERED` status are included in the available seller balance.
- Finance rechecks that the destination remains verified and matches the payout snapshot before review and settlement.

### Important verification boundary
These endpoints record a Finance verification decision and provider-issued recipient reference. They do not yet call MTN, Airtel or bank account-validation APIs. Finance must complete its approved recipient check before entering the opaque reference and evidence record.

### Still not implemented
- Courier earnings calculation/rate approval and the separate courier payable ledger.
- Automatic creation of courier earnings from a delivered shipment and accepted courier assignment.
- Seller and courier provider disbursement APIs, callback authentication, status reconciliation and automated receipts.
- Automated refund/dispute holds beyond the existing seller commission/refund controls.
- Production migration, real transfers and deployment remain disabled pending owner approval.

## Courier earning ledger foundation — implemented, not a live payout

- Added owner-approved, effective-dated per-delivery rates by transport mode and currency. A rate cannot be active without a separate approver and approval timestamp; the creator cannot approve their own rate.
- Added one immutable courier earning snapshot per shipment, bound to the actual fleet assignment or accepted independent courier job and the immutable delivery-proof record.
- The authoritative shipment transition now attempts to create the earning after delivery proof and DELIVERED state are committed in the same transaction, before fleet assignments are released.
- The service requires an active assigned courier, matching active approved rate and exact successful order payment (amount, currency, customer and order). Missing payment reconciliation or rate places the earning on hold rather than paying or guessing.
- Added append-only earning events and read-only Django admin visibility.
- Added courier-only GET /api/shipping/courier/earnings/; each courier sees only their own earning records and a clear notice that an earning is not proof of payout.
- Duplicate delivery calls cannot create a second earning because the shipment relation is one-to-one and the service is idempotent.
- The earning service itself does not initiate transfers. Finance now has a supervisor-only review queue, independent approve/reject workflow, a separate courier expense/payable/clearing ledger map, accrual journal posting on approval, and evidenced external settlement with a distinct settlement actor. Settlement clears the courier payable only after provider, evidence and reconciliation references are recorded. No provider API is called and no bank/mobile-money transfer is initiated automatically.
- COD orders without a matching successful central Payment record remain on hold; no assumed cash collection is treated as ETG-reconciled money.
- Migration shipping.0024_courier_earning_ledger.py is not applied to any database. It follows the reconciled shipping migration chain; no production or Codespaces database migration has been run by this work.


## Courier payout destination regression coverage — added, CI pending

- Added API tests for an approved courier registering a masked mobile-money or bank destination.
- Tests reject full account numbers and any attempt by a courier to submit Finance-only verification fields.
- Tests verify that changing the destination resets prior Finance verification and clears the old opaque provider reference and evidence.
- Tests verify that unapproved users cannot register or read courier payout destinations and that the endpoint does not disclose another courier's destination.
- The new tests are committed on `solid-invention`; GitHub Actions must pass before this coverage is considered verified.


## Finance courier earning approval and evidenced settlement — implemented foundation, CI pending

- Finance supervisor endpoints:
  - `GET /api/admin/group-finance/courier-earnings/`
  - `POST /api/admin/group-finance/courier-earnings/{id}/review/`
  - `POST /api/admin/group-finance/courier-earnings/{id}/settle/`
- Finance queue exposes only operational fields and masked payout destination details; it never returns provider recipient tokens.
- Approval requires a pending-review earning, an independently verified courier destination, delivered shipment, delivery proof, successful payment snapshot, approved rate, and active courier ledger mapping.
- The delivery-recording actor, courier, courier-rate creator and courier-rate approver cannot approve the earning. Rejection requires a reason and is audited.
- Approval posts a balanced journal: debit courier delivery expense, credit courier payable. The separate map requires three distinct active accounts of the correct types.
- Settlement requires a different Finance supervisor from the approver, a still-verified unchanged payout destination (including the same verification timestamp), unique provider reference, settlement evidence and reconciliation reference. Re-verification invalidates the earlier approval.
- Settlement posts a second balanced journal: debit courier payable, credit clearing asset. The earning is marked paid only in the same transaction that posts the journal and append-only evidence events.
- Both journal references are idempotent per earning. No provider API is called; the endpoint records an externally completed transfer only. Automatic disbursement and provider callback/reconciliation adapters remain future work.
- Added migration `group_finance.0013_courier_payable_posting_map`; it is not applied to any database.
- Added service-level tests for destination gating, actor separation, separate accrual and settlement journals, evidence requirements, duplicate settlement prevention and destination-change invalidation. Exact-commit CI is pending.


## Courier earning hold resolution — limited and controlled

- Added Finance-supervisor-only `POST /api/admin/group-finance/courier-earnings/{id}/resolve-hold/`.
- This endpoint only moves an `ON_HOLD` earning to `PENDING_REVIEW`; it never approves or pays the earning.
- It requires a still-delivered shipment, delivery proof, an exact successful provider payment matching order/customer/provider/amount/currency/reference, and a currently effective independently approved rate for the recorded transport mode.
- The courier, delivery-recording actor, rate creator and rate approver cannot resolve the hold. A required Finance note is recorded in append-only earning and Finance audit events.
- COD is explicitly rejected by this endpoint. A courier statement or manually entered receipt is not proof of central collection. COD needs a separately designed cash-remittance, bank-deposit reconciliation and two-person Finance approval workflow before any Payment success or courier earning release.
- No new migration is required for this service/API change. No COD cash has been accepted, no provider transfer initiated and no production database changed.
## Cash-on-delivery exception

COD orders follow a separate central-remittance workflow; delivery QR/OTP proves delivery only. The courier submits an immutable cash declaration, Finance records the deposit against an owner-configured central-account alias, a different Finance user requests the exact match, and an independent Finance supervisor approves it against statement evidence. Only that approval creates the COD Payment and calls the shared payment-confirmation service. Partial or mismatched amounts remain in exception review.

COD courier earnings remain held until the successful Payment is linked to an approved COD reconciliation. Finance must then separately resolve the earning hold, review the earning and record the payout with evidence. Seller proceeds remain subject to the existing seller-specific Finance review and settlement controls.

Current COD APIs and models are a guarded foundation, not a bank integration. The destination allowlist is empty by default; no COD deposit can be recorded until ETG configures verified central-account aliases. The bank/provider statement is not automatically fetched, and no payout is sent by these workflows.


## COD deposit control follow-up

Unused central deposit records can now be reversed by an independent Finance supervisor with an audited reason. Reversal does not delete the deposit evidence and is blocked once a reconciliation record exists. This does not replace the payment reversal/refund process for an already approved COD payment. Partial/excess and multi-order deposit allocation remain unsupported and must stay in exception review.


## Seller payout recipient-verification snapshot safeguard (2026-12-29)

- Every new seller payout request now snapshots the exact Finance destination-verification timestamp, in addition to the masked method/destination.
- Finance review and settlement both require the destination to remain verified with that exact timestamp. If a recipient is re-verified—even when its masked display is unchanged—the existing payout request is blocked and must be cancelled/re-requested against the newly verified destination.
- Idempotent retries also compare the verification snapshot.
- Added migration `sellers.0009_seller_payout_verification_snapshot` and regression coverage for re-verification between request/review and review/settlement.
- Existing payout records receive a null snapshot and intentionally fail closed; Finance must cancel and have the seller submit a fresh request after confirming the currently verified destination. The migration does not guess historical verification state.
- This workflow still records evidence for externally completed payouts; no MTN/Airtel/bank disbursement API is called.


## Finance seller settlement readiness report (2026-12-29)

- Added read-only Finance-supervisor endpoint `GET /api/admin/group-finance/seller-settlement-readiness/` and linked it into the ETG Finance Operations workspace.
- Reports balances by seller and currency using approved commission entries for delivered orders, less confirmed seller-net refund reversals and pending/processing/paid payout reservations. Cancelled/failed requests do not reserve the balance.
- Shows masked payout destination state only; provider recipient tokens and full account details are never returned. Unverified/missing destination state remains visible so Finance can identify onboarding blockers.
- Negative computed balances are flagged as exceptions and display zero as available for payout review; they are not silently treated as payable.
- Supervisor-only permission, bounded result limit and regression tests added. This is a readiness report only; it does not approve payouts or transfer money.
- No production migration is required for this reporting endpoint.


## Finance courier earnings workspace (2026-12-29)

- Integrated the existing courier earning Finance queue into the ETG Finance Operations page.
- Finance supervisors can inspect courier, shipment, transport mode, rate snapshot, hold reason, masked payout destination and earning status.
- Existing guarded actions are surfaced: resolve a hold, approve/reject an earning, and record externally confirmed settlement evidence. Backend checks remain authoritative.
- Hold resolution still requires delivered shipment, delivery proof, matched verified payment (including approved COD reconciliation where applicable), and an independently approved effective courier rate.
- Approval requires a Finance-verified courier destination and recognises the courier payable through the separate courier expense/payable ledger mapping. Settlement requires a different Finance supervisor, unchanged destination verification snapshot, unique provider evidence and ledger posting.
- The interface explicitly states that it records Finance evidence and does not initiate a bank/mobile-money transfer. Seller proceeds, courier payable and ETG delivery-fee income remain separate.
- Added Finance supervisor queue permission tests. Front-end browser behaviour and latest full CI remain to be verified.
