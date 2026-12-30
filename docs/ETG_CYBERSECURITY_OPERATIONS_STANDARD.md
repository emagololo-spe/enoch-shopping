# ETG Cybersecurity and Digital Trust — Operations Baseline

**Scope:** ETG group platform and Enock Shopping product.  
**Implementation status:** control baseline and restricted access-governance dashboard added to `solid-invention`; independent security validation is not complete.  
**Reference:** OWASP Application Security Verification Standard (ASVS) 5.0.0, stable release.

## 1. Operating principles

1. **Least privilege:** grant only the minimum division role required; staff status alone is not permission.
2. **Separate identities and data scopes:** customers, sellers, couriers and ETG staff must not inherit one another's administrative access.
3. **Deny by default:** sensitive operations are enforced on the server, not by hiding buttons in the browser.
4. **Auditable administration:** staff invitations, access grants/revocations and incident transitions retain append-only event history.
5. **No secret exposure:** credentials, invitation bearer tokens, OTP values, payment secrets and provider payloads must not appear in dashboards, logs, exports or source control.
6. **Safe failure:** uncertain payment, identity or provider outcomes must not be interpreted as success; preserve evidence and require reconciliation.
7. **Recoverability:** maintain verified backups, rehearsed restore procedures and a documented rollback path before production changes.
8. **Human approval:** no automated agent may silently deploy, migrate production data, change owner access, publish external content or move real money.

## 2. Implemented application controls (code evidence; CI still required)

| Control area | Current code evidence | Remaining validation |
|---|---|---|
| Division-based authorization | `users/access_control.py` centralizes division groups and role hierarchy | Review every sensitive view/API for server-side enforcement |
| Staff invitation security | `ETGStaffInvitation` stores token hashes; one-time invitation workflow and expiry/revocation exist | Test email delivery, expiry, replay and recovery in staging |
| Access-change audit | `ETGAccessControlEvent` records grants/revocations and rejects update/delete | Confirm audit retention, restricted access and backup coverage |
| Staff offboarding | Removes ETG staff groups and staff flag while retaining the marketplace account/data | Exercise emergency offboarding and session invalidation |
| Customer security | Customer verification credentials support expiry/revocation; security centre is account-scoped | Verify OTP delivery provider, abuse throttling and recovery paths |
| Operational incident history | `ETGOperationalIncident` and append-only events support controlled infrastructure incident lifecycle | Add security-specific alert ingestion and runbook automation |
| Dependency/code scanning | CI includes dependency audit and CodeQL workflows | Confirm exact-head results and triage every finding |
| Cybersecurity oversight | `/business-os/cybersecurity/` shows aggregate access-governance metrics; supervisor/owner can review the latest 50 events | Run Django tests and review data minimisation before release |

## 3. Cybersecurity Operations Centre data rules

The centre is read-only and restricted to users with Cybersecurity division access.

- Viewer: aggregate staff, privileged-account, invitation and access-change metrics only.
- Supervisor/owner: may inspect the latest 50 access-control events, including actor/target usernames, division and role.
- Never display email addresses, invitation hashes/tokens, passwords, OTPs, API keys, payment credentials, raw provider payloads, session identifiers or private customer records.
- Metrics are descriptive indicators, not proof of compromise or proof of safety.
- No network scanning, internet-wide probing, exploit testing or arbitrary code execution is performed by this dashboard.

## 4. Required controls before public production launch

### Identity and access
- Enforce MFA for all privileged staff and owner accounts.
- Review superuser/global-admin membership and remove unused accounts.
- Test invitation single-use, expiry, revocation, enumeration resistance and rate limits.
- Verify session rotation after login/privilege changes and revoke sessions on offboarding.
- Test object-level authorization for orders, support tickets, refunds, seller records, uploads and exports.

### Application and API
- Validate CSRF protection, secure cookies, HTTPS/HSTS and trusted-host configuration.
- Test injection, XSS, CSRF, SSRF, insecure direct object references, mass assignment and file-upload abuse.
- Apply rate limits to login, OTP, password reset, invitation acceptance, payment initialization and public enquiry forms.
- Use strict upload size/type validation, malware scanning and private quarantine before publication.
- Keep security headers and error responses free of internal stack traces and secrets.

### Payments and financial integrity
- Verify provider signatures, replay handling, amount/currency/order matching and idempotency.
- Reconcile provider statements against the ETG ledger; keep unknown outcomes blocked from retry.
- Keep live money disabled until provider onboarding, sandbox tests and explicit release approval.
- Do not enable automatic seller/courier/payroll payouts until their controls and approval trail are independently tested.

### Infrastructure and recovery
- Keep production secrets in the hosting secret store, never in Git or chat.
- Restrict database, object storage, repository and deployment credentials to separate least-privilege identities.
- Enable hosting, repository, identity-provider and database audit logs with protected retention.
- Monitor worker freshness, database availability, integration health, storage capacity and failed deployments.
- Verify encrypted backups and complete a restore rehearsal into an isolated environment.
- Prepare incident contacts, evidence preservation, containment, customer notification and recovery procedures.

## 5. Incident response workflow

1. **Detect:** receive an alert from an approved monitoring/provider source; do not treat dashboard metrics as an intrusion alert.
2. **Record:** create a restricted incident record with UTC time, source, severity, affected service and a concise non-secret summary.
3. **Preserve:** retain relevant provider, hosting, identity, repository and application logs; do not overwrite evidence.
4. **Contain:** use approved credential/session revocation, service isolation or traffic controls. Production-impacting actions require the responsible owner.
5. **Assess:** identify affected accounts, data categories, transactions and integrations without collecting unnecessary personal data.
6. **Recover:** restore from verified clean backups or known-good releases; reconcile financial records before reopening payments.
7. **Communicate:** notify affected customers, partners and authorities when required by applicable law and contract, with owner/legal approval.
8. **Learn:** document root cause, impact, corrective actions, owners and follow-up verification.

## 6. Verification and release gates

- [ ] Django tests pass on the exact reviewed commit.
- [ ] CodeQL and dependency audit complete with no untriaged critical/high findings.
- [ ] Access-control regression tests cover every sensitive division and cross-customer boundary.
- [ ] MFA and account recovery are verified for privileged identities.
- [ ] Payment sandbox and webhook replay/duplicate/timeout cases pass.
- [ ] Backup restore and rollback rehearsals are evidenced.
- [ ] Independent security review / penetration test is completed before handling significant live customer or payment traffic.
- [ ] Production release, migration and live-money activation are separately approved.

## 7. Standard reference

OWASP lists ASVS 5.0.0 as its stable release and describes ASVS as a framework of testable requirements for designing, developing and verifying web applications and services: https://asvs.owasp.org/.

ETG uses this as a development checklist only. This document does not claim OWASP certification, legal compliance, a completed penetration test or immunity from cyberattacks.
