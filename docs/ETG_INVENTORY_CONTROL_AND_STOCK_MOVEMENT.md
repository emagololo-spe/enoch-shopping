# ETG Inventory Control and Stock Movement

Date: 2026-12-30
Status: implemented foundation with automated coverage added; full release verification remains pending.

## 1. Quantity semantics

The current `Product.stock_quantity` field is the **available-to-sell balance**. Checkout locks product rows, validates availability, creates an order item and active `StockReservation`, then decreases this balance. Reserved units are therefore not included in the current available balance. Do not subtract active reservations a second time when calculating availability.

This is not yet a separate physical on-hand ledger. A seller's count submission currently captures available-to-sell stock only; it does not claim to count units already reserved for orders, goods in transit, or goods awaiting return inspection.

## 2. Append-only movement ledger

`catalog.StockMovement` records balance changes with:
- product and actor;
- signed quantity delta and before/after available balance;
- bounded reason, movement type, source reference and idempotency UUID;
- creation timestamp.

Movement types now include seller adjustment, approved count reconciliation, order stock reserved, and reservation released. Checkout writes a negative movement when it reserves stock. Safe cancellation and eligible expired unpaid online reservations write positive release movements. Payment consumption changes reservation state but does not change available stock again, so it does not create a second quantity movement.

Seller adjustments and approved inventory count corrections also write ledger movements. Stock movement records are protected against normal model update/delete and are read-only in Django admin. This is application-level protection, not database-level tamper-proof storage; privileged direct SQL or bulk operations require separate database controls.

## 3. Reservation and payment safety

- Checkout is the only authority that reserves stock for an order.
- Customer cancellation is limited to eligible pending orders before fulfilment.
- Expiry release is limited to eligible unpaid online orders where payment is absent or provider-confirmed failed. Ambiguous, created, pending, successful or refunded payment states are not automatically released.
- Reservation state and movement writes occur in the same transaction as the stock balance change.
- Consuming a reservation after verified payment does not reduce stock again.
- Sellers cannot manually release order reservations.

## 4. Seller adjustment and count review

- Only verified sellers can adjust or submit counts for their own products.
- Seller adjustments require a positive/negative whole-number delta, reason and idempotency key; negative available balances are blocked.
- Large adjustments are routed to Shopping supervisor approval.
- Physical count submissions capture system available stock, seller count, variance and reason without changing stock.
- A different Shopping supervisor must review; self-review is blocked.
- Approval locks the product and compares current available stock with the captured snapshot. If stock changed, the submission becomes stale and cannot overwrite newer changes.
- Approved non-zero variances create a count-reconciliation movement; zero variance can be approved without a zero-delta movement.

## 5. Returns and damaged goods

A return request, collection or delivery OTP does not increase available stock. The current return workflow tracks customer request, approval, collection and received/inspection states. A complete, explicit resalable-restock decision workflow tied to inventory movement is still outstanding. Its safety and implementation contract is recorded in `docs/ETG_RETURN_STOCK_DISPOSITION_SPEC.md`; that document is a specification, not an enabled feature. Until that exists, returned goods must not be added back to sellable stock through an automatic return or delivery event.

Damaged/write-off and supplier-receipt movement types are also future work; use the governed adjustment workflow until dedicated workflows are implemented.

## 6. Interfaces and reporting

- Seller dashboard provides own-product stock visibility, low-stock threshold controls, adjustment controls and physical count submission.
- Shopping supervisor approval centre provides adjustment and count review queues and reviewed history.
- Seller inventory API returns the latest movement history.
- CSV inventory snapshots show system-recorded available stock and thresholds. They are not a physical stocktake, inventory valuation, or complete warehouse reconciliation report.

## 7. Release gates and remaining work

Added tests cover seller adjustment permissions, idempotency, low-stock alerts, count review, checkout reservation ledger movements and reservation-release ledger movements. The GitHub Actions suite and migration consistency checks must pass before release.

Remaining work:
1. Add full movement history and source links to seller and supervisor UI.
2. Add approved return inspection and resalable-restock workflow with independent review.
3. Add damaged/write-off and supplier-receipt workflows with reason codes and approval thresholds.
4. Reconcile legacy stock and reservation data on a verified restored database copy.
5. Test PostgreSQL row-lock concurrency and browser workflows.
6. Add database-level audit protections and operational monitoring.

## 8. Safety boundaries

No production migration, production stock adjustment, payment action, seller payout, supplier order, or deployment is authorised by this implementation. The new migration must be rehearsed on a disposable/restored database and reviewed before any production use.

## Return inspection and stock disposition

The return backend now has a separate supervisor decision endpoint and immutable evidence record. A received return can be classified as resalable, damaged, or not restockable. Only an approved resalable disposition increases available stock and creates a linked `return_restock` movement. Damaged and non-restockable dispositions do not increase available stock. The API enforces inspector/reviewer separation, item-level linkage, cumulative return quantity limits, and idempotent retries. See `docs/ETG_RETURN_STOCK_DISPOSITION_SPEC.md`.

This backend slice still requires CI completion, PostgreSQL concurrency verification, and a supervisor browser interface before release. No production stock has been changed.
