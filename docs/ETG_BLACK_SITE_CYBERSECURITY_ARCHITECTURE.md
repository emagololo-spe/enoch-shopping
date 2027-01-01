# ETG Black Site — Owner-Only Cybersecurity Architecture

**Status:** First read-only dashboard slice added on the feature branch; automated tests are authored but have not been executed in this environment. Full telemetry ingestion, incident/evidence workflows and production MFA integration remain pending.  
**Initial access:** Owner-only.  
**Parent platform:** ELEVATE TECHNOLOGIES GROUP (ETG).  
**Existing security workspace:** `/business-os/cybersecurity/` (access-governance oversight).  
**Implemented route (fail-closed):** `/business-os/black-site/` (disabled by default; owner ID and recent server-side MFA assertion required).

## 1. Purpose and security boundary

The ETG Black Site is a confidential, owner-only cybersecurity operations workspace. Its purpose is to consolidate defensive security posture, approved telemetry, incident coordination, access reviews and evidence records for ETG-owned systems.

It is **not** a hidden backdoor, covert surveillance facility, offensive cyber platform or unrestricted administrator console. It must not provide unauthorized access to third-party systems, private communications, personal devices or customer accounts. It must not run arbitrary commands, exploit code, internet-wide scans or destructive actions.

The Black Site must have a stricter access boundary than the ordinary ETG dashboard. Hiding a menu item is not access control: every page, API, download, export and action must enforce owner authorization on the server.

## 2. Initial functional scope

### 2.1 Owner security overview
- Summarise approved security events, unresolved incidents, privileged-account posture and service health.
- Show source, timestamp, severity, affected ETG asset and event status.
- Display data freshness and source-health indicators so missing telemetry is not mistaken for a clean bill of health.
- Distinguish observed facts, automated detections and owner-entered assessments.

### 2.2 Defensive monitoring and posture
- Ingest allowlisted events from ETG application security logs, authentication/access audit events, approved CI security checks and hosting/service health integrations.
- Track dependency and code-scanning findings as metadata and links to the originating report.
- Detect repeated failed logins, unusual privilege changes, revoked/invited staff activity, webhook verification failures, suspicious rate-limit patterns and service availability changes.
- Use conservative thresholds and deduplication; label heuristic alerts as requiring human review.
- Do not claim endpoint detection, network intrusion detection or vulnerability scanning unless a separately approved and tested provider is connected.

### 2.3 Incident management
- Create, assign (initially owner only), classify, update and close incident records.
- Preserve a timeline of status changes, decisions and evidence references.
- Support containment checklists and recovery notes.
- Require explicit confirmation for production-impacting actions. Initial release should be record-and-coordinate only, with no automatic account suspension, deployment, firewall changes or money movement.

### 2.4 Evidence vault
- Store references to approved logs, CI reports, backup verification results and incident attachments.
- Apply strict file type and size limits, malware scanning/quarantine where available, and access logging.
- Keep evidence immutable after finalisation; corrections should be appended as new events.
- Never store passwords, raw OTPs, session cookies, API keys, payment credentials or full sensitive provider payloads.

### 2.5 Owner access review
- Show owner and privileged account inventory, MFA/passkey enrolment status where the identity provider exposes it, recent access changes and pending staff invitations.
- Provide links to the existing Cybersecurity Operations Centre for division-based access-governance detail.
- Do not create an alternative login or bypass the existing ETG identity system.

## 3. Logical architecture

```text
ETG existing identity and access layer
  └── Owner authentication + MFA/passkey + recent re-authentication
        └── Server-side Black Site authorization gate
              └── /business-os/black-site/ UI
                    ├── Security posture summary
                    ├── Alert queue and event timeline
                    ├── Incident register
                    ├── Evidence references
                    └── Integration/source health

Approved defensive sources
  ├── Django authentication and access-control audit events
  ├── Sanitised application/security logs
  ├── CI dependency audit and CodeQL result metadata
  ├── Render service health/deployment metadata
  └── Payment/email/SMS provider security metadata (allowlisted fields only)
        └── Validated ingestion adapters
              └── Normalisation, redaction, deduplication and retention policy
                    └── Black Site event and incident services
                          └── Append-only audit history
```

This is a logical target architecture, not evidence that the route, adapters or data pipeline currently exist.

## 4. Integration with the existing ETG repository

### Existing components to reuse
- Reuse the existing Django user model and established ETG staff/owner identity.
- Reuse `users/access_control.py` and the existing server-side role hierarchy where appropriate; do not invent a client-only role check.
- Reuse append-only access-control event patterns and the existing operational incident lifecycle after reviewing their models and migrations.
- Reuse the current `/business-os/cybersecurity/` workspace for access-governance summaries; the Black Site should add security operations rather than duplicate it.
- Reuse existing CI CodeQL and dependency-audit workflows as telemetry sources. CI findings remain authoritative in their source reports.
- Follow the repository's existing logging, settings, test, migration and deployment conventions.

### Proposed application boundaries
- Add a dedicated Django app only after inspecting the current app registry and migration graph. Suggested app label: `blacksite`.
- Keep domain logic in service modules, for example `blacksite/services/ingest.py`, `alerts.py`, `incidents.py` and `redaction.py`; keep views thin.
- Use named permissions such as `blacksite.view_dashboard`, `blacksite.view_events`, `blacksite.manage_incidents` and `blacksite.manage_sources`. Initially grant them only to the verified owner identity.
- Enforce authorization on every view, API endpoint, queryset, attachment download and export. Return 403/404 safely without leaking record existence.
- Suggested route namespace: `business-os/black-site/`; suggested API namespace: `/api/black-site/v1/`. These are proposed paths and must be checked for collisions before implementation.
- Do not place security event payloads in browser local storage or expose them in client-side bundles.

### Suggested domain records
- `SecurityEvent`: source, source event ID, event type, severity, observed timestamp, received timestamp, asset reference, redacted summary, deduplication key and retention classification.
- `SecurityAlert`: rule ID/version, linked events, severity, state, first/last seen, acknowledgement and resolution metadata.
- `SecurityIncident`: title, category, severity, affected assets, status, owner, opened/closed timestamps and resolution summary.
- `IncidentEvent`: append-only timeline event with actor, action, timestamp and redacted details.
- `EvidenceReference`: private storage key or source URL, hash, media type, size, capture time, retention class and access history.
- `SecuritySource`: approved source name, enabled state, last successful ingestion, health state and configuration reference (never secret values).

Do not create these models until the existing incident and audit models have been inspected for reuse. Any schema change requires a reviewed migration and tests.

## 5. Owner-only access requirements

1. Require the existing ETG owner identity; no self-service registration for this workspace.
2. Require MFA or a passkey for the owner before access is enabled. If the current identity provider cannot prove MFA, block access rather than silently downgrade.
3. Require recent re-authentication for sensitive views, evidence exports and configuration changes.
4. Deny by default and verify permissions server-side on every request.
5. Apply CSRF protection, secure cookies, HTTPS, session rotation and short idle timeout.
6. Rate-limit login, re-authentication, exports and ingestion management.
7. Log successful and denied access, exports, source changes and incident actions without logging secrets.
8. Use a separately protected break-glass recovery procedure; never add a hidden account or hard-coded bypass.
9. Review owner recovery methods and revoke sessions after credential compromise.
10. Until a second authorised security officer is formally approved, keep all Black Site access owner-only. Do not infer access from staff or superuser status alone.

## 6. Data protection and retention

- Collect only security telemetry necessary to protect ETG-owned services.
- Redact personal data and secrets at ingestion, not merely in the UI.
- Use TLS in transit and encryption at rest through supported hosting/database/storage controls.
- Store evidence in private storage with short-lived, authorised download links; never use public object URLs.
- Separate evidence access from ordinary dashboard access and audit every read/export.
- Define retention periods by event type and legal/business need; document deletion and legal-hold rules before production.
- Restrict production database and storage credentials; keep secrets in the hosting secret store, never Git.
- Do not use customer content, private messages, device microphones/cameras or location data as covert monitoring sources.

## 7. Safe alerting and response

Initial alert categories:
- Authentication anomalies and repeated failed sign-in patterns.
- Owner/staff role grants, revocations and invitation changes.
- MFA/passkey enrolment or recovery changes when available.
- Unexpected application security exceptions and rate-limit spikes.
- CI security findings and dependency advisories.
- Hosting availability, failed deploy and backup/restore status.
- Payment webhook signature failures or suspicious duplicate/replay attempts (metadata only).

Every alert must show why it fired, source, confidence/limitations, time window and a link to evidence. Alerts are leads for review, not proof of compromise.

The first release must not automatically:
- disable accounts or change permissions;
- block traffic or modify infrastructure;
- deploy code or run database migrations;
- scan or probe external systems;
- initiate refunds, payouts or other financial transactions;
- send public or customer-facing messages.

## 8. Audit and operational controls

- Maintain append-only records for access, ingestion, alert acknowledgement, incident updates, evidence reads/exports and configuration changes.
- Protect audit records from update/delete through application permissions and database controls where supported.
- Use UTC timestamps and stable event identifiers.
- Record actor, action, target, result and correlation ID; exclude secrets and raw tokens.
- Monitor ingestion freshness and adapter failures. A source outage must show “unknown/stale”, never “no threats”.
- Back up security records and evidence references; test restoration in an isolated environment.
- Document incident contacts, evidence preservation, containment authority and communication approvals.

## 9. Implementation sequence and acceptance gates

### Stage A — Repository audit
- Inspect installed apps, owner identity semantics, access-control helpers, incident models, audit models, URL routing, settings, storage and migrations.
- Identify reusable models and confirm there is no route or app-label collision.
- Record exact branch and test baseline.

**Gate:** design review confirms the actual code integration points and owner identity source.

### Stage B — Owner-only shell
- Add app, route and navigation tile behind server-side owner permission.
- Add MFA/re-authentication gate and denied-access tests.
- Add no telemetry ingestion or disruptive controls yet.

**Gate:** anonymous, customer, seller, courier and ordinary staff accounts are denied; owner access is tested.

### Stage C — Read-only telemetry
- Add allowlisted ingestion adapters with schema validation, redaction, deduplication and source health.
- Start with existing Django access audit and CI security metadata.
- Add dashboard summaries and event filters.

**Gate:** tests prove secrets and prohibited personal data are redacted; stale sources are visibly marked.

### Stage D — Incident and evidence workflow
- Add incident records, append-only timeline and private evidence references.
- Test attachment validation, authorisation, retention and audit events.

**Gate:** no cross-user or unauthorised access; evidence export is owner-only and audited.

### Stage E — Staging security review
- Run Django checks, migration checks and tests on the exact branch head.
- Run CodeQL and dependency audit; triage all critical/high findings.
- Test MFA, session expiry, CSRF, IDOR, rate limits, logging redaction and backup restore.
- Conduct independent security review before production use.

**Gate:** written evidence, owner approval and a rollback plan. Production deployment and any production migration remain separate approval decisions.

## 10. Required test coverage

- Anonymous and non-owner access denied for HTML, API, downloads and exports.
- Owner access denied when MFA/re-authentication is missing or stale.
- No staff/superuser role automatically grants Black Site access unless owner permission is explicitly present.
- Event ingestion rejects malformed, oversized, duplicate and unapproved-source payloads.
- Redaction removes passwords, OTPs, cookies, bearer tokens, API keys and payment secrets.
- User-controlled event text is escaped in the UI and cannot inject HTML or scripts.
- Querysets enforce owner scope and pagination limits.
- Evidence links are private, expire and cannot be reused by unauthorised identities.
- Incident history is append-only and actor-attributed.
- Source outages and delayed ingestion are displayed as stale/unknown.
- Exports, configuration changes and denied access are audited.
- No endpoint performs arbitrary command execution or unauthorised network probing.

## 11. Deployment and configuration notes

Suggested configuration flags (names to be finalised during implementation):
- `ETG_BLACKSITE_ENABLED=false` by default.
- `ETG_BLACKSITE_OWNER_USER_ID` or an equivalent stable owner identity reference, not a username hard-coded in source.
- Approved source allowlist and retention settings.
- Private evidence storage configuration.
- MFA/re-authentication policy inherited from the identity provider.

Keep the feature disabled until the owner permission, MFA requirement, tests and private storage are verified. Never commit credentials or enable production access by changing a flag alone.

## 12. Current status statement

This document adds the architecture and implementation plan only. It does not mean the Black Site UI, models, APIs, telemetry ingestion, alerting, evidence vault, MFA enforcement or production integrations have been implemented. The existing Cybersecurity Operations Centre remains the current access-governance feature and has its own validation gaps documented in `docs/ETG_CYBERSECURITY_OPERATIONS_STANDARD.md`.

**Release principle:** build defensively, collect minimally, enforce owner-only access on the server, preserve audit evidence, and never confuse missing telemetry with security.


## 9. First implementation slice (feature branch)

The first code slice adds a read-only owner dashboard at `/business-os/black-site/` using the existing `users` app and `ETGAccessControlEvent` ledger. It shows 24-hour and 30-day access-change counts and the latest 20 access-governance events. It does not expose email addresses, credentials, tokens or raw provider payloads.

The route is fail-closed:
- `ETG_BLACKSITE_ENABLED` must be explicitly true (default false).
- `ETG_BLACKSITE_OWNER_USER_ID` must identify the single owner (default unset/zero).
- The request must be authenticated as that exact active user.
- The server session must contain `etg_mfa_verified_at` no more than ten minutes old.
- Superuser/staff status alone never grants access.

**Important integration gap:** the current repository does not yet provide a verified MFA flow that sets `etg_mfa_verified_at`. This module does not create that assertion. Therefore the dashboard remains inaccessible until an existing trusted MFA/passkey flow is integrated and reviewed. Do not manually set the session key or enable the feature in production. The flag remains false by default.

Tests were added for default-disabled behaviour, owner without MFA, non-owner superuser denial, recent-MFA owner access and stale-MFA denial. They still need to be run against the exact branch head, along with the full Django suite and security review.
