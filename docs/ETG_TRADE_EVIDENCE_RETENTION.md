# ETG trade evidence retention and secure deletion

## Purpose and customer/owner protections

ETG keeps trade evidence only for a configured business retention period, preserves records under a legal hold, and records every authorised deletion attempt. Customers and counterparties benefit from predictable protection of their submitted documents; the ETG owner retains operational control and an audit trail.

## Retention policy

- `ETG_TRADE_EVIDENCE_RETENTION_DAYS` defaults to 3650 days (10 years) and is configurable through the hosting environment.
- New evidence records receive a calculated `retention_until` date when created.
- Existing records with no retention date are not eligible for automated deletion; assign and review their dates deliberately.
- The default is an internal business setting, not a statement of Ugandan or other legal requirements. Before production, confirm applicable laws, contracts, tax rules, dispute obligations and customer notices with qualified advisers.
- A legal hold requires a recorded reason, responsible staff account and timestamp. Evidence under legal hold is excluded from deletion regardless of age.
- Pending, rejected, replacement-requested, unscanned, infected, scanning or errored records are not eligible. Only clean-scanned, staff-accepted evidence in the private approved prefix is considered.

## Deletion controls

The management command is report-only by default:

```bash
python manage.py delete_expired_trade_evidence
```

Review the report, then authorise a deletion run only with an active superuser identity and a reason:

```bash
python manage.py delete_expired_trade_evidence --delete --approval-id <single-use-approval-id>
```

- A superuser first creates a single-use deletion approval for the exact evidence record in Django Admin, recording the reason. The command accepts that approval ID; it does not accept a typed username as proof of authorisation.
- The command rechecks eligibility under a database row lock before each deletion and consumes the approval exactly once.
- It records append-only REQUESTED, DELETED or FAILED events with the object key, checksum, approver, reason and timestamp.
- A successful object deletion marks the evidence storage state as deleted but retains the database record, checksum, retention date, access history, scan history and deletion audit.
- A failed deletion is marked for investigation/retry; it is not reported as successful.
- Deleted evidence cannot be retrieved through the staff download endpoint.
- The command does not delete database records or audit history.

## Storage-provider considerations

S3-compatible `delete_object` removes the current object key. If bucket versioning or provider backups are enabled, previous object versions or backup copies may remain until a separately approved lifecycle/purge policy removes them. Do not describe this operation as cryptographic erasure or guaranteed removal from all backups. Configure and test versioning, backup retention, lifecycle and recovery policies with the storage provider before enabling production uploads.

## Operational safeguards

- Private storage must be enabled, configured and pass the existing bucket security verification.
- Do not enable uploads, scanning or deletion in production until the bucket, malware scanner, worker, backups, legal policy and access permissions have been reviewed.
- Start with dry-run reports and retain the output for approval.
- No scheduled deletion job is installed; operators initiate each run.
