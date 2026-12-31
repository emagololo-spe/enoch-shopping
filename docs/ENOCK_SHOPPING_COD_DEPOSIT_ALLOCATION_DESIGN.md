# Enock Shopping COD Deposit Allocation and Exception Design

**Owner:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Status:** Allocation foundation implemented on `solid-invention`; migration and exact-commit CI validation remain outstanding. No production migration or payment activation.  
**Scope:** Safely allocate one central cash deposit across multiple COD orders, and allow one COD order to be funded by multiple deposits without premature payment confirmation.

## 1. Current limitation

The current implementation now retains one reconciliation per declaration/order and uses child `CODDepositAllocation` records. The legacy direct deposit reference remains as the primary-deposit compatibility link; its relationship is now many-to-one. A data migration backfills each existing reconciliation into one allocation snapshot.

Earlier CI passed for an older source commit, but subsequent allocation hardening, currency regression coverage and the forward-only migration change have not yet received a completed CI result. Check the GitHub Actions runs for the current `solid-invention` head before treating this branch as verified.

## 2. Target financial model

Use an aggregate reconciliation per courier declaration/order and child deposit allocations:

- **CODCashDeclaration:** remains the immutable courier claim and order-total snapshot.
- **CODReconciliation:** remains one aggregate reconciliation per declaration/order. It records the expected total, currency, aggregate state, creator, independent final approver, decision evidence and the one resulting Payment. It must no longer represent only one deposit.
- **CODDeposit:** remains one immutable central deposit with a status and unique provider reference.
- **CODDepositAllocation:** a new immutable allocation record connecting one reconciliation to one deposit for a specific amount/currency. A reconciliation may have multiple allocations; a deposit may fund multiple reconciliations.
- **CODDepositAllocationEvent:** append-only events for allocation creation, approval, rejection, release and exception decisions.

Each allocation records its creator, independent approver, amount, currency, timestamps, evidence reference and state. Allocation evidence is a snapshot; do not rewrite it after approval.

## 3. Allocation rules

1. Lock the deposit and reconciliation rows in a consistent order inside a database transaction before calculating available balance.
2. The sum of all active reserved and approved allocations for a deposit must never exceed its recorded deposit amount. Pending allocations reserve funds; rejected/released allocations do not.
3. The sum of approved allocations for a reconciliation must never exceed its declaration's expected order total.
4. A partial allocation leaves the order unpaid and reconciliation open. Additional deposits may be allocated later.
5. An excess deposit may be split across multiple declarations/orders, but each allocation must be independently matched to a real declaration and exact currency.
6. No allocation may cross currencies. No foreign-exchange conversion or rounding assumption is permitted in this workflow.
7. Duplicate provider references remain prohibited. Duplicate allocation requests must be idempotent or return a conflict, never create a second reservation.
8. Allocation creator, deposit recorder, courier, delivery-proof recorder and final approver must obey separation-of-duties rules. No actor may approve their own allocation or the same cash evidence they recorded.
9. Only when the sum of independently approved allocations equals the full expected order total may the final reconciliation approver create the COD Payment and call the shared verified-payment confirmation service.
10. The payment creation and shared confirmation must be one atomic transaction. A failed posting rolls back the approval and payment state. Repeated approval must not duplicate stock, commissions, delivery income or notifications.
11. The courier earning remains held until the exact successful COD Payment is linked to the approved aggregate reconciliation. Seller settlement remains independently controlled.

## 4. Exception states

- **Partial deposit:** keep the allocation pending/open; do not mark the order paid. Finance may allocate another verified deposit later.
- **Excess deposit:** allocate only the amount supported by declarations. Keep the remainder unallocated for another valid order or an exception case.
- **Unmatched deposit:** leave it unallocated and visible in the Finance exception queue.
- **Short cash declaration:** record as an exception requiring supervisor investigation; it must not be silently edited to match the order total.
- **Wrong currency/order/destination:** reject the proposed allocation and preserve the evidence trail.
- **Duplicate provider reference:** reject at database uniqueness boundary and raise a Finance exception.
- **Reversed deposit:** cannot receive new allocations. Pending allocations must be formally rejected/released before reversal. A deposit with approved allocations or a paid order cannot be reversed through the simple unused-deposit endpoint; it requires a formal reversal/refund and accounting workflow.
- **Ambiguous bank statement or provider status:** quarantine the deposit; do not allocate until independently resolved.
- **Concurrent allocation:** database row locks and transactional balance checks must prevent two Finance users allocating the same remaining balance at once.

## 5. Model and migration transition

Before implementing, inspect all current references to `CODReconciliation.deposit`, `matched_amount`, admin registrations, serializers, Finance dashboard JavaScript, tests and migrations.

Use an expand-and-contract migration:
1. [x] Added allocation and allocation-event tables.
2. [x] Backfill every existing reconciliation into one allocation using its existing deposit and matched amount; preserve all IDs and evidence snapshots.
3. [x] Changed the legacy direct deposit relationship from one-to-one to many-to-one while retaining it as a primary-deposit compatibility reference.
4. [x] Updated services, Finance APIs, read-only admin and dashboard to calculate available balances and manage allocation decisions.
5. [x] Added baseline tests for multiple deposits per order, one deposit across multiple orders and partial funding blocked from payment.
6. [ ] Complete concurrency/duplicate/reversal edge tests and run a disposable migration/backfill rehearsal. Do not remove the compatibility field until a later verified release.

Migration must fail loudly if a legacy reconciliation cannot be mapped exactly. Do not invent a deposit, amount, currency, actor or evidence.

## 6. Required tests

- One deposit funds two or more COD orders without exceeding its balance.
- Two deposits jointly fund one COD order; it remains unpaid until fully funded and approved.
- Partial allocations reserve but do not confirm payment.
- Excess deposit remainder stays available and visible.
- Pending/rejected allocation accounting is correct.
- Same deposit cannot be over-allocated by concurrent requests (transaction row-locking implemented; stress test outstanding).
- Same allocation or approval cannot be applied twice.
- Wrong currency, wrong destination, wrong order, wrong declaration and reversed deposit are rejected.
- No self-approval or approval by courier, delivery actor, declaration submitter or deposit recorder.
- Final full funding creates exactly one COD Payment and invokes shared posting exactly once.
- Failed journal/posting rolls back final approval and Payment creation.
- Reversed/ambiguous deposit cannot fund an order.
- Seller commission, delivery-fee posting, payment events, courier hold release and notifications remain correct and idempotent.
- Legacy backfill preserves existing reconciliation/deposit relationships and evidence (data migration implemented; rehearsal outstanding).

## 7. Release gates

- Run exact branch-head CI and inspect the test job result, not merely the workflow status.
- Run migration consistency and a full forward migration on a disposable copy of the intended database.
- Restore that backup into a second disposable database and verify the rollback/recovery plan.
- Verify Finance queue permissions and masked data in browser-level tests.
- Configure central destination aliases only after Group Owner verification.
- No production migration, COD activation, bank integration, payout or real-money transfer without explicit Group Owner approval.


### Migration rollback safety
The allocation migration is intentionally forward-only: its backfill has no reverse operation because multiple reconciliations may share a deposit after the schema change, which cannot be represented by the former one-to-one relationship. Do not attempt a simple schema rollback. Before any production rollout, rehearse the migration on a restored database copy, verify every legacy reconciliation and evidence snapshot, take a tested backup, and prepare a forward repair/restore plan.


## Legacy-data preflight (2026-12-29)

Migration `payments.0005_cod_deposit_allocations` now validates every existing reconciliation and linked deposit before making schema changes. It fails with the affected reconciliation IDs if it finds a missing deposit, invalid or over-deposit amount, currency mismatch, missing provider/statement evidence, a non-recorded linked deposit, or inconsistent pending/approved/rejected decision fields. This is a fail-closed preflight, not a substitute for the required backup, restore test and representative migration rehearsal.
