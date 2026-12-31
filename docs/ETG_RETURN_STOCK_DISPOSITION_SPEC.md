# ETG Return Stock Disposition — Implementation Contract

Date: 2026-12-30
Status: backend workflow implemented on `solid-invention`; pending CI, PostgreSQL concurrency and browser verification before release.

## Purpose

A return being approved, collected, or received must never automatically increase sellable stock. The inventory balance changes only after an authorised inspection decision has been recorded against the exact returned order item.

## Required lifecycle

1. Customer submits a return for a delivered order and, where possible, identifies one order item.
2. Shopping supervisor reviews the request. Approval authorises the return process only; it does not approve a refund or stock increase.
3. An authorised logistics/returns operator records collection. This is custody evidence only.
4. An authorised receiving operator records physical receipt and inspection evidence. Receipt is not a restock decision.
5. A different authorised Shopping supervisor reviews the inspection evidence and records exactly one disposition:
   - **resalable** — a stated quantity may return to available-to-sell stock;
   - **damaged** — a stated quantity is quarantined/write-off evidence and must not increase available stock;
   - **not restockable** — no available-stock change, with a reason.
6. The system locks the return and product rows, validates that the quantity does not exceed the returned order-item quantity, applies the decision once, and writes the inventory movement in the same database transaction.
7. The customer receives a status notification. Refund handling remains a separate Finance/provider workflow.

## Required data and invariants

The implementation must persist immutable inspection evidence including return request, order item, product, quantity inspected, disposition, condition notes, inspecting actor, reviewer, review note, and timestamps. The approved disposition must be unique per return item/inspection cycle and have an idempotency key.

- No product stock change on customer request, return approval, courier collection, delivery OTP, or receipt.
- A resalable disposition increases available stock only after a different supervisor approves it.
- Damaged and not-restockable dispositions never increase available stock.
- A return without a specific order item cannot be restocked automatically; it requires item-level reconciliation before disposition.
- The quantity must be a positive integer and no greater than the order item quantity.
- The product must match the order item; client-supplied product IDs are not trusted.
- A disposition cannot be edited or deleted after approval. Corrections require a separately audited reversal.
- Concurrent retries with the same idempotency key and identical payload return the original result; reuse with different evidence conflicts.
- Product balance and StockMovement must commit or roll back together.
- Seller ownership and Shopping division permissions are checked server-side. Self-review is prohibited.
- QR/OTP delivery verification and Finance refunds remain independent from inventory disposition.
- A failed/ambiguous transaction must not invite blind retry; the client must query the original disposition by idempotency key.

## Ledger requirements

Extend StockMovement with explicit movement types for return restock and damaged/write-off only when a dedicated workflow exists. A resalable movement must contain before/after quantities and a stable source reference to the approved disposition. A damaged disposition should create a separate non-sellable/quarantine ledger only if that ledger is implemented; it must not be represented as a negative available-stock movement unless the damaged units were already included in available stock.

## Required automated tests

- request/approval/collection/receipt do not change available stock;
- resalable approval increases available stock exactly once;
- damaged and not-restockable decisions do not increase available stock;
- reviewer cannot be the inspector or original submitter where policy requires separation;
- order item/product mismatch and over-quantity are rejected;
- return without order item cannot be restocked;
- duplicate idempotency retry returns the original result;
- idempotency-key reuse with changed evidence conflicts;
- cumulative dispositions across multiple return requests cannot exceed the original order-item quantity;
- concurrent approvals cannot double-restock;
- transaction failure leaves both product balance and movement ledger unchanged;
- customer and seller cannot access another party's return evidence;
- non-supervisor and unscoped staff are denied;
- audit events and notifications are recorded without leaking private data.

## Implemented backend slice

The branch now includes:

- Immutable `ReturnStockDisposition` evidence, one disposition per return request, unique idempotency key, positive quantity constraint, recorded inspector and separate supervisor reviewer.
- Supervisor endpoint: `POST /api/shipping/returns/<return_id>/stock-disposition/`.
- Required `Idempotency-Key` UUID header and decision, quantity, condition notes and review note in the request.
- Server checks that the return is received, has a specific order item, has a recorded receiving inspector, is reviewed by someone other than the inspector and original request reviewer, and that cumulative dispositions across all returns do not exceed the ordered item quantity. The order-item row is locked while checking the cumulative quantity.
- Resalable decisions update product available stock and create a `return_restock` StockMovement in the same transaction.
- Damaged and not-restockable decisions create immutable disposition evidence but do not change available stock.
- Customer notification and append-only return event for the decision.
- Read-only Django admin view and a Shopping-supervisor section in the Inventory Approval Centre, with explicit condition/quantity selection and idempotent API submission.
- Automated tests for resalable/idempotent retry, damaged/non-restockable decisions, reviewer separation, itemless returns, over-quantity, cumulative quantity limits, conflicting idempotency reuse and supervisor queue visibility.

The supervisor browser workflow is now included in the Inventory Approval Centre. It has not been declared production-ready until the release gates below pass.

## Release gates

Do not enable this workflow until migrations are checked against the full shipping/catalog migration graph, the complete Django suite passes, PostgreSQL concurrency tests pass, browser flows are reviewed, and a restored disposable database rehearsal succeeds. No production stock changes or deployment are authorised by this specification.


## Customer visibility and privacy

The customer order-detail page now loads return history for the selected order, shows the lifecycle timeline and safe stock-disposition outcome, and clearly separates inspection from refund completion. The return API accepts an optional `order_id` query parameter so this page does not need to scan a customer's full paginated return history. Internal condition/reviewer notes and staff identities remain excluded from the customer response.

The authenticated customer return API exposes the stock-disposition outcome (decision, display label, quantity and creation time) only through the customer's own return records. It does not expose inspection condition notes, supervisor review notes, or staff identity fields. Customer return timelines expose status/action/timestamp metadata only; internal event notes and actor usernames remain available only to authorised Shopping division viewers. The return queryset prefetches event and disposition data to avoid per-return lookup queries.

Automated API coverage verifies customer visibility of the safe outcome, redaction of staff-only return fields and event notes, and isolation between different customers. CI on the latest branch commit is still required before treating these changes as verified.


## Return custody permission boundary

Return collection and receipt endpoints are restricted to authenticated staff with explicit ETG Shopping supervisor or ETG Logistics supervisor access. A generic Django staff or superuser flag is not sufficient. Return review and stock disposition remain restricted to ETG Shopping supervisors. Automated coverage includes an unscoped superuser denied collection and receipt while the scoped Shopping supervisor flow remains available.


## Finance refund visibility boundary

The Finance operations queue now exposes an explicit `settlement_stage` and `provider_refund_confirmed` flag for each refund request. A Finance-approved refund is labelled `awaiting_provider_refund`; it is not represented as paid or provider-confirmed. Only the explicit `refunded` state is reported as provider-confirmed. The queue is read-only and cannot initiate a refund or change a refund to completed. Provider refund adapters, authenticated callback/statement verification, evidence-backed refund completion, and the corresponding accounting settlement remain separate outstanding work; no live refund transfer is enabled by this change.


## Finance refund confirmation separation of duties

A customer refund request must first be approved through the refund review workflow. Recording provider-confirmed refund evidence is a separate Finance supervisor action and must be performed by a different staff member from the person who approved the customer refund. The evidence-recording operation requires a unique provider reference, evidence reference, idempotency key, matching approved amount and currency context, and creates the linked commission/seller-liability reversal and audit event transactionally. It records evidence of an externally completed refund; it does not initiate a refund or contact a payment provider. Provider credentials, authenticated callbacks, bank/mobile-money statement ingestion and independent provider verification remain integration work and are not implied by manual evidence entry.
