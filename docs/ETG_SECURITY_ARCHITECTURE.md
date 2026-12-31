# ETG Security Architecture

Status: design baseline and known controls only. This document does not claim
certification, a SOC, or complete regulatory compliance.

## Existing controls

- Django security middleware, CSRF middleware and clickjacking protection.
- Production settings enable secure session/CSRF cookies, HTTPS redirect, HSTS
  and content-type protection when `DEBUG=False`.
- Production `SECRET_KEY` is required from the environment.
- Session authentication is configured for the REST API.
- Payment and shipping credentials are read from environment variables.

## Priority gaps

- MFA/WebAuthn and privileged administrator protections are not implemented.
- Default API permission is `AllowAny`; every endpoint needs an authorization
  review.
- Payment webhooks currently lack verified provider signatures and replay
  protection.
- No confirmed rate limiting, centralized audit trail, alerting, security
  monitoring, incident-response process or tested backup restoration.
- No confirmed production secret manager or persistent object-storage setup.
- No production database configuration or security assessment was available
  during migration recovery.

## Migration and data safeguards

- Migrations are generated and validated against a disposable fresh SQLite
  database only.
- The tracked legacy database was not altered; production PostgreSQL was not
  contacted.
- Require least-privilege, read-only inspection before production planning.
- Require encrypted, restorable backups and checksum/restore evidence before
  any existing database migration or import.
- Keep raw identity conflicts and unmapped data out of automatic decisions.
- Never place production credentials or personal data in migration fixtures,
  reports or Git.

## Security implementation sequence

1. Protect the migration/data recovery process and define ownership.
2. Add endpoint permissions, rate limits, MFA and privileged access review.
3. Verify payment callbacks and add replay-safe financial event handling.
4. Centralize security/audit events and define incident escalation.
5. Establish encrypted backups and tested recovery objectives.
6. Assess country-specific data protection and payment requirements before
   launch.

Use NIST CSF 2.0, ISO/IEC 27001:2022 and OWASP ASVS as references during
implementation and verification. Do not claim conformance without evidence.
