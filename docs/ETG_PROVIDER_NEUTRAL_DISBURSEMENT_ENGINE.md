# ETG provider-neutral disbursement engine

Status: design and implementation gate — 2026-12-29

This document defines the shared control layer for seller, courier and staff payroll payouts. It does not activate a provider, send money, or authorise a production transfer. MTN and Airtel sandbox API access has not yet been obtained.

## Objective
ETG must use one controlled disbursement lifecycle while preserving separate financial liabilities for seller earnings/refunds, courier earnings/delivery-cost allocations, and employee payroll. A shared transport engine must never merge these source liabilities or let a delivery QR scan change a recipient or trigger payment.

## Provider capability gates
- MTN MoMo: implement only against the current official Uganda Disbursement product contract and sandbox credentials. Collection and disbursement subscriptions, credentials, base URLs and scopes remain separate.
- Airtel Money: keep disabled until the merchant's official Uganda API contract confirms authentication, disbursement request, status lookup, callback verification, idempotency and reversal behaviour.
- A merchant wallet/account is not proof that API disbursement access is enabled.
- No endpoint, signature, status mapping or retry behaviour may be guessed from a third-party example.

## Shared lifecycle
1. Source approved — seller payout is independently reviewed; courier earning is Finance-approved; payroll line belongs to an approved payroll run and has a Finance-verified employee recipient.
2. Instruction prepared — immutable amount, currency, source type/id, provider, opaque verified recipient reference, masked display value, source approval evidence and unique ETG idempotency key are snapshotted.
3. Independent release — maker-checker rules are satisfied; requester, approver and sender are distinct where applicable. Limits and available liability are rechecked under database locks.
4. Submitted — a provider request has been sent. Persist a sanitized attempt record and provider transaction identifier. Do not store raw phone/bank account, PIN, OTP, access token or full provider payload.
5. Unknown — timeout or ambiguous response. Freeze automatic retries. Query provider status or reconcile an authenticated statement before any further action.
6. Confirmed — authenticated provider status proves the exact amount, currency, recipient reference and transaction identity. Only then mark the source paid and post its settlement journal.
7. Definitively failed/reversed — preserve provider evidence and audit trail; release or restore liabilities only through an explicit, reviewed reconciliation workflow.
A successful HTTP response, customer prompt, QR scan, courier declaration or locally entered reference is not proof of a completed transfer.

## Data model to implement
### DisbursementInstruction
- UUID primary key and unique immutable ETG idempotency key.
- Source kind (seller_payout, courier_earning, payroll_line) plus protected source reference; validate the referenced source in a domain service.
- Provider and provider product (disbursement), currency, positive amount.
- Opaque provider recipient reference and masked destination snapshot only.
- Status (prepared, approved, submitted, unknown, confirmed, failed, reversed, cancelled).
- Maker, approver, sender, timestamps and required decision notes.
- Immutable source/recipient/amount snapshot; status changes only through transactional services.

### DisbursementAttempt
- Instruction FK, monotonically increasing attempt number, unique ETG request reference, provider transaction reference when returned.
- Request fingerprint (hash of canonical non-secret request data), start/completion times, sanitized outcome and provider status.
- No raw provider response, secret, phone number or account number.
- An ambiguous outcome cannot create another attempt until reconciled.

### DisbursementEvent
- Append-only event with actor, prior/new status, timestamp, concise note and allowlisted metadata.
- No update/delete path for events.

## Critical transaction rules
- Use database transactions and row locks when reserving a source liability and creating an instruction.
- Enforce one active instruction per source, unique idempotency keys and unique provider transaction references.
- Never allow the browser to submit amount, currency, destination verification state or provider reference as authoritative facts.
- Recheck destination verification and its verification-cycle timestamp immediately before release.
- Recheck seller available commission after refunds/reservations; courier payable after holds/allocations; payroll line against the approved run.
- Do not create a second instruction while a first instruction is submitted or unknown.
- Do not mark a source paid until authenticated provider confirmation and corresponding ledger settlement succeed atomically.
- Keep seller, courier and payroll settlement journals separate.
- If provider confirmation is received but ledger posting fails, retain a reconciliation exception and safely retry the internal ledger posting idempotently; do not resend the provider transfer.

## Provider callback and status verification
- Verify provider-specific authentication/signature using the official contract.
- Enforce timestamp/replay protection and unique provider event identifiers.
- Fetch authoritative provider transaction status where supported.
- Match instruction reference, provider reference, amount, currency and recipient.
- Treat duplicate callbacks as idempotent; reject mismatches into a Finance exception queue.
- Do not accept callbacks from an unverified source.

## Release and testing gates
1. All current CI tests green at the exact branch head.
2. Unit tests for state transitions, maker-checker separation, amount/currency/recipient mismatch, idempotency, replay, timeout/unknown, definitive failure, reversal and duplicate callback.
3. Concurrency tests proving two workers cannot submit the same instruction twice.
4. Provider sandbox tests for MTN and Airtel independently, including status lookup and disbursement.
5. Finance reconciliation and audit review; tested backup/restore and deployment plan.
6. Separate explicit Group Owner approval for each provider's production activation and live-money switch.

## Current state
- ETG has seller payout, courier earning and payroll approval foundations, but settlements currently record external evidence rather than calling a payout API.
- MTN and Airtel merchant accounts are reported by the owner; sandbox API access/credentials are not yet available.
- Airtel adapter remains disabled pending official Uganda contract verification.
- MTN collection adapter is separate from the still-unimplemented disbursement adapter; do not reuse collection credentials or endpoints for payouts without the provider contract.
- Production/live-money execution remains disabled. No real transfer has been made by this work.

## Implementation status update — 2026-12-29

Initial code is now present:
- `group_finance.models.DisbursementInstruction`,
  `DisbursementAttempt`, and `DisbursementEvent`.
- `group_finance.disbursements.prepare_disbursement_instruction()` and
  `approve_disbursement_instruction()`.
- Finance-supervisor queue and preparation API at
  `/api/admin/group-finance/disbursements/`; independent approval at
  `/api/admin/group-finance/disbursements/{id}/approve/`.
- Source snapshots are currently supported for existing seller payout,
  courier earning and payroll line records.
- Attempt and event records are sanitised; the opaque provider recipient token
  is stored only as a server-side reference and is never returned by the queue.

Not implemented yet: provider submission, provider status polling, authenticated
callbacks, refunds/reversals, automated source-ledger settlement, provider
sandbox adapters, or a Finance dashboard screen for these instructions.
The queue deliberately returns `provider_submission_enabled: false`.
The next stage is test-backed Finance UI and mock-provider state transitions;
only then should the official MTN Uganda and Airtel Uganda sandbox adapters be
added using the provider's exact issued documentation. Production secrets and
live-money switches remain off.
