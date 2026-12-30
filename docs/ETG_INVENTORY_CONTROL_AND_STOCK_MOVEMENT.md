# ETG Inventory Control and Stock Movement Design

Date: 2026-12-30
Status: design and acceptance contract; not yet an implemented inventory adjustment feature.

## 1. Existing verified foundation

- Catalogue products currently hold `stock_quantity`.
- Checkout consolidates duplicate product IDs, locks selected product rows in ascending ID order inside the checkout transaction, validates requested quantity, creates order items and `StockReservation` records, then reduces `stock_quantity`.
- Reservation lifecycle events record consumption or release.
- Existing order cancellation and reservation-expiry rules must remain the authority for returning reserved quantities.
- A reservation event is not a complete stock movement ledger: it does not record seller restock, damage, count correction, supplier receipt or a reasoned manual adjustment.

## 2. Required inventory ledger

The next implementation should add an append-only stock movement record owned by the catalogue/inventory domain. Every movement must identify:
- product and seller owner (or ETG platform ownership);
- movement type: opening balance, supplier receipt, manual increase, manual decrease, damage/write-off, count correction, checkout reservation, reservation release, sale consumption, or approved return-to-stock;
- signed quantity delta and resulting on-hand quantity snapshot;
- reason code and bounded human-readable explanation;
- actor, timestamp, source reference and idempotency key where a source operation exists.

Do not duplicate reservation events as a second source of truth. Reservation lifecycle events should be linked to inventory movements where a stock quantity change occurs. Keep a clear distinction between physical on-hand, reserved quantity and sellable available quantity.

## 3. Safe adjustment workflow

- Seller may request a stock adjustment only for their own product and verified seller account.
- Seller cannot alter another seller's product, platform-owned product, price, seller identity, commission, approval state or order records through the inventory endpoint.
- A seller adjustment requires a reason and positive integer quantity; reject zero, negative, fractional, malformed and unreasonably large values.
- Decreases must not reduce available stock below already-reserved units.
- The service must lock the product row and calculate the resulting balance inside one database transaction.
- Movement record and product balance update must commit or roll back together.
- Use idempotency for retried adjustment requests. A repeated key with the same payload returns the original result; a repeated key with a different payload is rejected.
- Corrections are new compensating movements, never edits or deletions of historical movements.
- Higher-risk adjustments (large decreases, write-offs, repeated corrections) should be routed for independent Shopping supervisor review. Do not silently auto-approve these.

## 4. Reservation and return rules

- Checkout is the only authority that reserves stock for an order.
- A reservation release must be idempotent and tied to the existing cancellation/expiry decision; never let sellers release a reservation manually.
- Reservation consumption must be idempotent and tied to the existing paid/fulfilment transition rules.
- A return is not automatically sellable. Restock only after a return is received, inspected and explicitly approved as resalable by an authorised role.
- Damaged, incomplete or disputed returns must not increase sellable stock.
- QR/OTP delivery verification is not a stock adjustment or payment confirmation.

## 5. Seller and customer views

Seller workspace should show, per own product:
- on-hand quantity, reserved quantity and available-to-sell quantity;
- low-stock threshold and warning;
- recent stock movements with actor, reason, source and timestamp;
- pending adjustments requiring review.

Public catalogue may show only available-to-sell status, never internal movement history or other sellers' inventory details. Do not expose private supplier, staff or audit notes.

## 6. Tests and release gates

Required automated coverage:
1. Seller can adjust own verified product within policy.
2. Seller cannot adjust another seller's or ETG-owned product.
3. Unverified seller and generic staff without Shopping scope are denied.
4. Negative, zero, fractional, oversized and malformed adjustments are rejected.
5. Decrease cannot consume already-reserved stock.
6. Concurrent adjustments serialize correctly on PostgreSQL.
7. Repeated idempotency key does not double-apply a movement.
8. Same idempotency key with different payload is rejected.
9. Movement records cannot be updated or deleted through application services/admin.
10. Failed transaction leaves both product balance and movement history unchanged.
11. Cancellation/expiry release and sale consumption cannot double-adjust stock.
12. Return-to-stock requires received, inspected, resalable approval.

Before release, run the full Django suite, migration consistency checks, PostgreSQL concurrency tests and seller/customer browser QA. SQLite is not evidence of row-lock correctness.

## 7. Explicit non-goals until separately approved

- No production migration or deployment.
- No automatic supplier purchasing.
- No seller ability to override checkout reservations.
- No stock adjustment by AI agents.
- No automatic return-to-stock from QR scan or courier delivery.
- No change to payment, seller payout or customer authentication flows.

## 8. Current implementation status

This document is a design contract only. The seller stock-adjustment API, movement model, dashboard controls, low-stock alerts and approval workflow have not yet been implemented. Existing checkout stock reservations remain in place.
