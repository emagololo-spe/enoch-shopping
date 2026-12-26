# ETG Threat Model

Status: initial high-level model for current Django marketplace scope.

## Assets

- User credentials, identity, addresses and profile data.
- Products, seller records, orders, payment state and refunds.
- Commission and payout records.
- Uploaded media and private messages.
- Database backups, deployment secrets and administrator sessions.

## Trust boundaries

- Public storefront/browser to Django views and REST APIs.
- Authenticated buyer/seller to role-protected operations.
- Application to PostgreSQL/SQLite and media storage.
- Application to MTN, Airtel, Stripe-compatible and courier providers.
- Legacy database snapshot to migration/import tooling.

## Priority threats

| Threat | Impact | Required mitigation |
|---|---|---|
| Account takeover or weak admin protection | Identity and commerce abuse | MFA, secure recovery, session controls, login throttling and access review |
| Broken object/role authorization | Cross-user data exposure or modification | Per-object permission tests and least privilege |
| Forged/replayed payment callback | False paid orders or duplicate financial actions | Provider signature verification, idempotency and reconciliation |
| Legacy identity collision | Wrong account linkage or lost access | Explicit duplicate-email adjudication and stable source-ID map |
| Migration or import error | Data loss, orphaned references, service outage | Restorable backups, isolated rehearsal, count/FK manifests and rollback |
| Secrets or personal data in repository/logs | Account or privacy compromise | Secret scanning, minimised logs and controlled storage |
| Malicious uploads or AI prompt injection | Code/data exposure or unsafe actions | File validation/scanning, isolated processing and scoped AI permissions |
| Database/media loss | Service and record loss | Encrypted backups and tested recovery procedures |

## Review status

This is a planning artifact, not a penetration test or full threat assessment.
Map risks to implemented controls, owners and tests before production launch.
