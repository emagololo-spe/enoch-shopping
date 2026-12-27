# ETG Implementation Roadmap

This roadmap distinguishes verified work from planned work. It is not a claim
that future ETG divisions are deployed.

**Official corporate identity:** ELEVATE TECHNOLOGIES GROUP (ETG). Official
slogan: “Building Technology. Connecting Africa. Empowering the World.”
Enock Shopping remains a distinct marketplace product under ETG.

## Phase 1 — Foundation and protection

**In progress**

- Current installed-app initial migrations generated.
- Fresh disposable SQLite migration and FK checks passed.
- Legacy `shop_*` schema inventoried; transfer is not implemented.
- Production PostgreSQL remains uninspected.
- Build-time migration execution is gated behind `ETG_RUN_MIGRATIONS=true`;
  Render leaves it disabled by default.

**Next**

1. Review generated migration files and commit them as code.
2. Secure owner-approved restorable backups for source databases.
3. Resolve duplicate identity and account-role mapping conflicts.
4. Rehearse schema and data recovery on restored SQLite/PostgreSQL copies.
5. Decide production deployment strategy after rehearsal.

## Phase 2 — Core platform

- Shared identity hardening and role permissions.
- Central audit trail and operational administration.
- Notification and secure file-storage services.
- Health, backup, logging and deployment automation.

## Phase 3 — Marketplace and commerce

- Complete buyer and seller flows.
- Verify payment callbacks and reconcile payment/order state.
- Connect negotiated commission agreements to eligible settled transactions.
- Implement refund/reversal and payout ledger controls.
- Commission ledger requires an explicit rate; implicit default 5% is removed.
  Agreement storage/approval, eligible settled-order linkage and refunds are
  still outstanding.

## Phase 4 — Business operations

- Inventory, purchasing, supplier and customer management.
- Branches, reports, invoices and approval workflows.
- POS only after inventory and payment idempotency design is validated.

## Phase 5 — Intelligence and content

- AI APIs with least-privilege data access and human approval for high-impact
  actions.
- Advertising, education, media and creator services after licensing and
  commercial review.

## Phase 6 — Infrastructure and international growth

- Logistics, international partnerships, trade and hardware pilots.
- Country/currency configuration, local payment and shipping partners.
- FreeNet infrastructure only with real connectivity deployment/partners.

Security, privacy, migration safety and testing continue in every phase.
