# ETG Application Health & Quality Centre

## Purpose

The staff-only Application Health & Quality Centre is available at `/business-os/health/`. It provides a read-only snapshot for authorised ETG staff.

## Current checks

- Database connectivity: a read-only `SELECT 1` query.
- Migration state: Django's migration graph is inspected; no migration is executed.
- Email backend: configuration presence is shown without exposing credentials; console-only email is marked for attention.
- Private media: the feature flag is reported, but bucket access and malware scanning are not represented as verified.
- Cache: configured backend is identified as configured only; no connectivity claim is made.
- Background workers: unknown until an authenticated heartbeat mechanism exists.
- External integrations: unknown until provider-specific authenticated health checks exist.

The public `/health/` endpoint remains a minimal liveness response and exposes no diagnostic detail.

## Security and safety

- Dashboard requires an active account with one of these scopes: ETG superuser, infrastructure supervisor/owner, or Business OS owner. Other staff and customers are denied; unauthorised visitors are redirected to the dedicated ETG staff login.
- The ETG dashboard only displays the monitoring link to users with those same scopes.
- Responses are not cached.
- No secrets, connection strings, hostnames, raw exception messages, customer data or financial data are displayed.
- The page does not write to the database, run migrations, trigger jobs, change settings or deploy services.
- A configured integration is not the same as a tested, operational integration.

## Staff operations directory

The owner-only Division Access Control page includes a read-only directory of active ETG staff accounts, optional ETG profile job title/division, ETG division group names, account creation date and last sign-in. It does not expose passwords, verification tokens, customer orders or seller financial data. Account suspension, staff offboarding, profile editing and access revocation remain separate audited workflows.

## Not yet implemented

- Authenticated worker heartbeat and stale-heartbeat detection.
- Provider-specific integration probes with strict timeouts.
- Build/deployment status ingestion from GitHub Actions.
- Backup inventory, last-success timestamps and restore-test evidence.
- Incident acknowledgement, escalation and audit workflow.
- Historical health snapshots and alert delivery.

These items must be implemented with least-privilege credentials, bounded timeouts, rate limits and audit records. Do not expose health details on the public endpoint.

## Validation

Run:

```bash
python manage.py check
python manage.py test config.test_health
```

Then verify staff and customer access in a development environment. Do not run production migrations or trigger deployment as part of this validation.


## Operational readiness summaries — 2026-12-30

- [x] Health Centre reads worker heartbeat records and flags stale running instances without exposing instance IDs or host details.
- [x] Integration readiness uses recent recorded health observations, not a provider connected/configured badge; no network probes are initiated.
- [x] Active incident counts and critical severity are summarised without exposing incident descriptions.
- [x] Health Centre remains read-only and protected by Infrastructure supervisor / Business OS owner access.
- [ ] A deployed worker must still be configured to emit heartbeats; provider adapters and scheduled probes are not installed by this dashboard change.
- [ ] Automated tests added; full CI on the resulting branch head remains required before release.