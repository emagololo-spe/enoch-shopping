# ETG Business Continuity and Disaster Recovery Runbook

**Organisation:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Repository:** `emagololo-spe/enoch-shopping`  
**Development branch:** `solid-invention`  
**Status:** Operational procedure draft — not evidence that backups or recovery automation are configured.

## 1. Purpose and scope

This runbook describes how authorised operators should prepare for, respond to and recover from an outage, data-loss event, compromised account, failed deployment or unavailable external provider affecting ETG or Enock Shopping.

ETG is the parent organisation. Enock Shopping remains a distinct product and customer experience. Recovery must preserve that separation and must not silently change customer identities, credentials, orders, seller records or financial history.

This document is a procedure, not a claim that ETG currently has high availability, point-in-time recovery, immutable backups, a tested restore, or a contractual recovery guarantee.

## 2. Recovery objectives must be approved

Do not invent recovery-time or recovery-point guarantees. Before launch, the system owner and business owner must approve objectives for each service:

| Service / data | Recovery time objective (RTO) | Recovery point objective (RPO) | Current status |
|---|---|---|---|
| Customer identity and access | To be approved | To be approved | Not measured |
| Orders, order items and stock | To be approved | To be approved | Not measured |
| Payments, refunds and ledger evidence | To be approved | To be approved | Not measured |
| Seller and commission records | To be approved | To be approved | Not measured |
| Delivery and customer support | To be approved | To be approved | Not measured |
| ETG Business OS and reporting | To be approved | To be approved | Not measured |
| Media and uploaded files | To be approved | To be approved | Not measured |

RTO is the target time to restore a service. RPO is the maximum tolerable data gap. These targets must reflect provider capabilities, backup frequency, business impact, staffing and cost. Do not publish them as commitments until tested.

## 3. Backup requirements

1. Identify every production data store, uploaded-media store, configuration source and external integration that is required to restore each service.
2. Use provider-supported database backups and, where available and appropriate, point-in-time recovery. Confirm retention, region, encryption, access control and restore procedure in the provider console.
3. Keep backups separate from the application runtime and production credentials. Restrict backup read, export and delete permissions to named authorised operators.
4. Encrypt backups in transit and at rest. Keep encryption-key recovery instructions separately from the backup files; never commit keys, passwords, tokens or connection strings to Git.
5. Back up uploaded files and record the relationship between file objects and database records. A database-only backup is not a complete restore if customer media is stored separately.
6. Record backup completion, age, size, retention expiry and failures in an access-controlled operational log. Alert on missed or stale backups.
7. Protect backup deletion with least privilege and, where supported, immutability or retention locks.
8. Before schema changes or planned maintenance, confirm a recent recoverable backup and document the rollback/forward-recovery decision.
9. Do not treat a successful backup job as proof of recoverability. Perform scheduled restore tests.

### Legacy SQLite protection

The legacy `db.sqlite3` is protected historical data. Do not overwrite it, run production migrations against it, or treat it as the active production database without a separately approved recovery plan. Preserve an untouched copy and checksum before any authorised inspection or migration exercise. Conduct experiments on a disposable copy only.

## 4. Incident classification and first response

Classify the event and record the incident start time, affected service, reporter, observed symptoms and evidence source.

- **Critical:** suspected customer-data exposure, account takeover with privileged access, unauthorised financial change, confirmed destructive data loss, or broad production outage.
- **High:** material checkout, order, delivery, authentication or support failure affecting many users.
- **Moderate:** limited feature degradation with a safe workaround.
- **Low:** isolated defect with no material customer or data impact.

For suspected compromise:
1. Preserve relevant logs and timestamps before routine log rotation where possible.
2. Notify the designated security and service owners through the approved private incident channel.
3. Contain the affected account, token, integration or service using the provider's supported controls. Avoid deleting evidence.
4. Revoke or rotate exposed credentials through the relevant provider. Never paste secrets into issue trackers, chat, commit messages or this runbook.
5. Assess whether customer notification, regulator notification or law-enforcement engagement is required; obtain qualified legal/privacy advice for applicable jurisdictions.
6. Do not publicly disclose technical details that would enable exploitation while containment is incomplete.

For a suspected data-integrity incident, pause affected writes or financial workflows only through an authorised, documented operational action. Do not improvise direct database edits.

## 5. Recovery decision and safe restore procedure

A restore is a controlled production-impacting operation. It requires explicit approval from the system owner and the authorised data/business owner.

1. **Declare:** open an incident record and identify the incident commander and technical recovery lead.
2. **Scope:** determine affected services, likely incident window, last known-good backup and whether the backup may contain compromised data.
3. **Preserve:** retain the current database and relevant logs as evidence. Do not overwrite the only copy.
4. **Choose:** select the restore point using the approved RPO and verified backup metadata. Record known data loss and reconciliation requirements.
5. **Isolate:** restore into a separate, access-restricted environment first. Do not point public traffic to it.
6. **Validate:** check schema/migration state, record counts, referential integrity, ownership boundaries, uploaded files, authentication, order totals, stock movements and payment/ledger evidence.
7. **Reconcile:** compare restored orders, payment events, refunds, commissions and disbursement records against provider statements and retained event evidence. Never infer that a payment succeeded merely because an order exists.
8. **Approve:** obtain documented sign-off from technical and business owners before cutover.
9. **Cut over:** use the hosting/database provider's supported procedure, monitor errors and keep a rollback path. Do not run destructive migrations or overwrite production data without explicit approval.
10. **Verify:** test customer login, seller access, checkout in safe mode, order history, staff permissions, support and operational dashboards.
11. **Communicate:** issue accurate internal and customer updates through approved channels. Do not claim full recovery until validation is complete.
12. **Close:** record the restored point, data gap, actions, approvals, validation evidence and follow-up work.

## 6. Financial and payment integrity safeguards

- Do not replay payment creation, refund, payout, payroll or transfer requests as a generic recovery step.
- Treat provider timeouts and unknown outcomes as unresolved until independently reconciled with the provider.
- Use provider transaction references, immutable payment events and statements to identify already-completed operations.
- Do not create duplicate collections or disbursements to make local records appear consistent.
- Keep customer funds, seller balances, commissions, refunds and ETG operating revenue separately identifiable.
- Require the normal approval controls for any financial adjustment after recovery.

## 7. Service restoration order

The incident commander may adjust this order based on dependencies and safety:

1. Secure administrative access, secrets and infrastructure control plane.
2. Restore the database and file/object storage in isolation.
3. Validate identity, permissions and core marketplace records.
4. Restore read-only customer and staff access where safe.
5. Restore catalogue, cart, order and fulfilment workflows.
6. Reconcile payment, refund, commission and ledger evidence before enabling financial actions.
7. Restore notifications and external integrations gradually, with rate limits and duplicate-delivery protection.
8. Restore media, AI and non-critical convenience features after core service stability.

## 8. Recovery tests and evidence

At least quarterly, and after material infrastructure changes, schedule a recovery exercise. The system owner must set the actual cadence if a stricter requirement applies.

Each exercise should record:
- date, environment and responsible operators;
- backup selected and backup age;
- whether database and uploaded files were both restored;
- elapsed restore time and measured data gap;
- schema, integrity and access-control checks;
- order/payment/ledger reconciliation results;
- defects, corrective owner and due date;
- approval to close the exercise.

Use synthetic or properly anonymised data in test environments. Never copy production personal data into a broadly accessible development environment.

## 9. Communications and ownership

Maintain a private, current contact register outside the source repository for:
- system owner and incident commander;
- hosting and database provider support;
- security and privacy contacts;
- payment-provider support and reconciliation owner;
- customer-support lead;
- legal/regulatory adviser where applicable.

This public repository document must not contain private phone numbers, personal addresses, passwords, API keys, recovery codes or customer information.

Customer-facing incident notices must be factual, approved and limited to information customers need to protect themselves or understand service availability.

## 10. Release and readiness gates

Before describing disaster recovery as operational, verify and record all of the following:

- [ ] Production database and storage inventory is complete.
- [ ] Automated backups are configured and monitored.
- [ ] Backup retention, encryption and access permissions are verified.
- [ ] Restore credentials and key-recovery procedures are available to authorised operators.
- [ ] A recent restore into an isolated environment completed successfully.
- [ ] Database and uploaded-file consistency checks passed.
- [ ] Orders, payments, refunds, commissions and ledger records were reconciled.
- [ ] RTO and RPO are approved and supported by measured exercises.
- [ ] Incident contacts and escalation channels are current.
- [ ] Recovery actions and production cutover approvals are documented.

A checked box must link to dated evidence. Do not mark a gate complete based only on this document.

## 11. Current limitations

This runbook does not itself configure Render backups, PostgreSQL point-in-time recovery, object-storage versioning, alerting, immutable retention, external monitoring or an incident paging system. Those capabilities must be configured and verified in the relevant provider accounts.

No production restore, migration, deployment, payment replay or customer communication is authorised by this document.
