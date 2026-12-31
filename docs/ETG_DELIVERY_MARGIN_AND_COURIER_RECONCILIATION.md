# ETG delivery-fee and courier-cost reconciliation

Status: design and release requirements; no new accounting allocation is active from this document.

## 1. Why this is needed

Enock Shopping records customer delivery charges centrally as delivery-fee income and separately recognises courier expense and a courier payable when Finance approves a courier earning. Those entries are intentionally separate. They do not, by themselves, prove which courier cost belongs to which customer delivery leg or order.

A delivery fee is not automatically the courier's pay. ETG may retain a disclosed service margin and may have other approved delivery costs. The system must never allocate the entire customer fee to a courier merely because the courier completed the delivery.

## 2. Existing verified foundations

- An order can contain immutable delivery legs, normally one per seller, with a fee and currency snapshot.
- Delivery-fee posting uses the deterministic journal reference `AUTO-DELIVERY-FEE-ORDER-{order_id}`, debiting delivery clearing and crediting delivery income.
- A courier earning is a separate immutable snapshot tied to one shipment, assigned courier, delivery proof and approved rate.
- Courier earning approval posts a separate expense/payable journal using `AUTO-COURIER-EARNING-{earning_id}-ACCRUAL`.
- Courier settlement evidence posts a payable/clearing journal using `AUTO-COURIER-EARNING-{earning_id}-SETTLEMENT`.
- Courier payout evidence records a transfer completed externally; the application does not initiate the transfer.
- Seller commission, seller payout, courier payable and customer delivery-fee income are separate accounting flows.
- Delivery-fee and courier postings can be pending when required account mappings or evidence are missing. A missing journal must remain visible as an exception.

## 3. Required allocation bridge

Before claiming order-level delivery margin, introduce a controlled allocation record that links a customer-paid `OrderDeliveryLeg` to one or more delivered `CourierEarning` records.

The bridge must snapshot:
- source delivery-leg ID and order ID;
- courier earning ID, shipment ID and courier identity;
- currency and allocated amount;
- allocation rule/version and supporting Finance evidence;
- creator, independent approver, timestamps and immutable event history.

The relationship must support:
- one seller delivery leg served by multiple shipment legs/couriers;
- a courier earning that covers a delivery job with multiple seller delivery legs, where the operational dispatch evidence supports that relationship;
- partial allocation and a clearly visible unallocated balance;
- multiple sellers and currencies without cross-currency netting.

Do not infer a relationship solely from similar amounts, timestamps, seller names or courier identity. Where source records do not establish the delivery relationship, require an authorised Finance/Logistics exception decision with evidence.

## 4. Financial and validation rules

1. Only an authenticated, successfully paid order can contribute collected delivery-fee income. The delivery-fee journal must be posted and balanced.
2. A courier cost can be allocated only from an immutable earning with authoritative delivery proof, matched order payment and approved rate, and a posted courier accrual journal.
3. An allocation currency must equal both the source delivery leg and courier earning currency.
4. The sum of active allocations against a delivery leg must never exceed that leg's fee.
5. The sum allocated from a courier earning must never exceed that earning amount.
6. Pending allocations reserve capacity transactionally. Rejected allocations release capacity. Approved allocations cannot be silently edited or deleted.
7. Allocation creation and approval must lock the affected source rows and enforce limits in the database/service transaction to prevent concurrent over-allocation.
8. Creator, delivery recorder/courier and approver must be separated according to Finance policy. A person must not approve their own allocation.
9. A courier earning's payout settlement does not create a second delivery expense. Accrual and settlement are distinct sides of the same liability.
10. A delivery-fee refund/reversal must be separately evidenced and posted. It must not silently rewrite an immutable delivery leg or historical allocation.
11. Any mismatch, missing journal, duplicate source, reversed payment, refund, chargeback or uncertain delivery mapping must appear as an exception, not be guessed or auto-corrected.

## 5. Reporting definitions

Report by order, seller delivery leg, shipment, courier and currency:
- customer delivery fee charged;
- delivery fee confirmed paid;
- delivery-fee journal status and posted income;
- courier cost approved;
- courier cost allocated to this delivery leg;
- courier cost paid and outstanding;
- delivery-fee amount not yet allocated to courier cost;
- delivery cost exceeding the fee;
- unallocated courier costs;
- delivery-fee refunds/reversals;
- reconciliation status and evidence references.

A provisional delivery contribution may be shown only when the source mapping is approved and both sides are reconciled:

`delivery contribution = paid delivery-fee income - approved courier cost allocated to that delivery`

This is not company profit. It excludes overhead, taxes, payment-provider fees, other logistics costs and other adjustments unless those are separately recorded and reconciled. Label it as a provisional delivery contribution, not net profit.

Never sum UGX, USD or other currencies into one amount. Any converted management view must show the source currency, rate, rate timestamp and conversion policy separately.

## 6. Exception handling

Provide distinct queues for:
- paid delivery leg with missing/unposted delivery-fee journal;
- approved courier earning with missing/unposted accrual journal;
- courier settlement evidence awaiting independent reconciliation;
- paid delivery fee with no verified courier assignment;
- courier earning with no supported customer delivery-leg mapping;
- partial or excess allocation;
- reversed/refunded order or delivery fee;
- currency mismatch, duplicate reference or over-allocation attempt.

Only authorised Finance supervisors may resolve financial exceptions. Logistics may provide delivery evidence but must not alter financial values or approve its own evidence. All decisions need a reason, supporting reference and append-only audit event.

## 7. Delivery plan and release gates

1. Read-only discovery report: inspect current order delivery legs, shipments, courier earnings and posted journals; report unmapped relationships without creating allocations.
2. Allocation schema and migration: rehearse against a disposable restored database; preserve existing records and fail closed on ambiguous legacy relationships.
3. Allocation service: transactional locks, currency/amount limits, immutable snapshots, independent approvals and idempotency.
4. API and Finance workspace: exception queues and order-level reconciliation, with separate viewer/supervisor permissions.
5. Tests: one-to-many and many-to-one mappings, partial allocations, concurrency, duplicate attempts, currency mismatches, refunds, reversals, missing journals, actor separation, privacy and no double-counting of accrual versus settlement.
6. Exact branch-head CI, PostgreSQL concurrency tests, backup/restore and migration rehearsal.
7. Group Owner approval before production migration, deployment, payment activation or external provider integration.

## 8. Explicit non-goals

This design does not activate a routing provider, payment collection, wallet, courier disbursement API, automatic payout, tax calculation or production migration. It does not change QR/OTP delivery verification. A delivery QR proves the authorised delivery workflow, not that ETG received money or that a courier was paid.


## Read-only discovery endpoint
- `GET /api/admin/group-finance/delivery-cost-discovery/?limit=100` provides a Finance-protected, bounded read-only source inventory for delivery legs and courier earning snapshots, including source journal status and discrepancy flags.
- It deliberately does not infer allocations or calculate delivery margin. Review the report and investigate discrepancies before designing any allocation bridge.
- Automated tests cover access denial, empty read-only behaviour and maximum limit validation; verify exact branch-head CI before treating this feature as release-ready.


### Multi-seller journal check clarification
The discovery report checks the order-level delivery-fee journal once against the order's total shipping fee, and separately verifies that the sum of immutable delivery legs equals that order total. It does not compare each seller leg individually against the full order journal. The currency-level difference between delivery-fee source totals and approved courier source totals is labelled as a source-total difference only, never as margin or profit.

## 9. Implemented allocation foundation (not yet release-approved)

The branch now contains:
- `DeliveryCostAllocation`: immutable source pair, currency and amount; pending/approved/rejected state; independent reviewer and timestamp.
- `DeliveryCostAllocationEvent`: append-only creation and decision evidence.
- Finance-supervisor APIs:
  - `GET/POST /api/admin/group-finance/delivery-cost-allocations/`
  - `POST /api/admin/group-finance/delivery-cost-allocations/{id}/approve/`
  - `POST /api/admin/group-finance/delivery-cost-allocations/{id}/reject/`
- Transactional services lock both source rows, reserve pending plus approved amounts on both sides, prevent over-allocation, require same-order/same-currency sources, confirmed customer payment, and posted delivery-fee/courier-accrual journals. Creator cannot review their own allocation.
- Rejected allocations release their reservations. Approved/rejected records and their events cannot be edited or deleted.

This is a foundation, not a completed release. It does not execute money transfers, settle courier earnings, create delivery contribution journal entries or prove bank settlement. Required next checks: realistic end-to-end fixtures for multi-seller/multi-courier mappings, partial and over-allocation, concurrent requests on both source sides, actor separation, migration consistency on a disposable database, PostgreSQL CI, and backup/restore rehearsal.

## 10. Finance Operations dashboard integration

The staff Finance Operations page now exposes a supervisor-only delivery-cost allocation workspace. It loads the read-only discovery report and allocation queue, filters source choices to eligible paid/delivered records, and constrains the selector to matching order and currency. Supervisors can create pending allocations and independently approve/reject them with a required review note.

Eligibility is not trusted from the browser: the service rechecks payment, delivered proof, journal posting/reconciliation, source relationship, currency and remaining balances under database locks. Duplicate source pairs are rejected. Pending and approved allocations reserve both source balances. This workflow records cost attribution only; it does not pay the courier or create a profit figure.
