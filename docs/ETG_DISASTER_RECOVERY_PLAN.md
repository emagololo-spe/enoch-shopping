# ETG Disaster Recovery Plan

Status: recovery design draft. Backup automation, recovery objectives and
restore testing are not verified as operational.

## Required preparation

- Assign service and data owners.
- Define approved recovery time and recovery point objectives per service.
- Maintain encrypted, access-controlled database and media backups.
- Keep independent backup copies and document retention.
- Store recovery credentials separately from application deployments.
- Capture application versions, migration state and deployment configuration.

## Recovery sequence

1. Declare incident, assign response lead and preserve available evidence.
2. Identify the last known-good database and media snapshot.
3. Restore into an isolated environment; verify checksums, integrity and
   foreign keys.
4. Apply only reviewed migrations to the restored target in an approved order.
5. Run application, authentication, commerce and data-integrity checks.
6. Obtain owner approval before routing user traffic or accepting writes.
7. Monitor service recovery and reconcile writes made during the outage.
8. Record the timeline, data-loss window and corrective actions.

## ETG legacy migration safeguards

The tracked `db.sqlite3` is the legacy source and must be preserved. Current
migrations passed on a fresh disposable SQLite database, but an upgrade attempt
on a disposable legacy copy was blocked by inconsistent applied admin/user
migration order. Use a new target database and a separately rehearsed data
transfer; do not repair by faking migration records.

## Validation

Perform scheduled restore drills and record measured recovery time, recovered
row counts, FK checks, media checks and gaps. No recovery objectives or
successful production restore are claimed yet.
