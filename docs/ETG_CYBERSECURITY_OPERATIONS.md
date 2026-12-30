# ETG Cybersecurity Operations and Customer Protection

**Status:** implementation baseline and operating standard. This is not a claim of certification, continuous security monitoring, or a completed penetration test.

## Mission

Protect ETG, Enock Shopping, customers, sellers, staff, partners, payment records and business continuity against account takeover, data exposure, fraud, malicious uploads, software supply-chain compromise and service disruption.

Threats are global. Controls must be based on attacker behaviour and evidence, not assumptions about a person's nationality or country.

## Security priorities

| Priority | Threat scenario | Required control and evidence |
|---|---|---|
| Critical | A customer or staff account is taken over | MFA for privileged accounts, secure recovery, login throttling, session revocation and alertable authentication events |
| Critical | One customer accesses another customer's order, address, ticket or payout data | Object-level authorization on every read/write endpoint; two-account negative tests |
| Critical | A forged or replayed payment callback marks an unpaid order paid | Provider signature verification, timestamp/replay window, idempotency, amount/currency/reference matching and reconciliation |
| Critical | A privileged user changes seller/payroll/bank destination details and approves payment | Maker-checker separation, destination re-verification, immutable event history and out-of-band verification |
| High | A dependency or CI workflow is compromised | Dependency vulnerability audit, source analysis, least-privilege CI tokens, reviewed workflow changes and secret scanning |
| High | Malicious files or unsafe AI instructions reach staff or systems | Quarantine, type/size validation, malware scanning, isolated processing, AI tool allowlists and human approval for consequential actions |
| High | Database, media or secrets are lost or exposed | Encrypted backups, restricted access, restore drills, secret rotation and retention controls |
| High | Automated abuse exhausts login, search, checkout or messaging | Per-route throttling, request/body limits, abuse monitoring and graceful service limits |

## Security gates for every release

1. **Identity:** authentication is not authorization. Enforce role, division, ownership and object-level permissions at the server.
2. **Customer privacy:** return only the fields required for the task. Do not trust user-supplied owner IDs, role flags, prices, balances or payment state.
3. **Financial integrity:** never treat a browser redirect, QR scan, screenshot or client assertion as proof of payment. Verify provider-originated evidence and reconcile independently.
4. **Input and uploads:** validate type, size, structure and ownership; escape output; keep uploaded content private until approved scanning has completed.
5. **Secrets:** keep credentials out of source, fixtures, logs and screenshots. Use host-managed secrets or workload identities, least privilege and rotation after exposure.
6. **Dependencies and CI:** review dependency updates; run automated vulnerability and source analysis; keep workflow permissions read-only unless a job needs more.
7. **Logging:** record security-relevant outcomes and actor/resource identifiers where appropriate, but never passwords, session tokens, full payment credentials or unnecessary personal data.
8. **Recovery:** backups are not proven until a restore has been rehearsed and integrity checked.

## Incident response runbook

### 1. Detect and triage
- Capture UTC time, affected service, event type, severity and a correlation/reference ID.
- Preserve relevant logs and provider references without copying secrets or unnecessary customer data.
- Identify whether the event affects confidentiality, integrity, availability or financial balances.

### 2. Contain
- Revoke affected sessions and credentials; disable compromised staff access.
- Pause the affected integration or workflow if it can cause further harm.
- Put suspicious payments/payouts on hold; do not manually alter ledger history.
- Preserve evidence before cleanup where safe.

### 3. Eradicate and recover
- Patch the root cause, rotate exposed credentials and review privileged access.
- Restore from a known-good backup only after integrity and scope checks.
- Reconcile orders, provider transactions and ledger entries before reopening financial processing.

### 4. Notify and learn
- Escalate to the ETG owner/security lead and relevant service/provider contacts.
- Assess applicable customer, regulator and partner notification duties with qualified local counsel.
- Document timeline, impact, root cause, corrective actions and follow-up tests.

## Global security intelligence sources

Use these primary sources for defensive updates and advisory triage:
- CISA Known Exploited Vulnerabilities (KEV) Catalog: https://www.cisa.gov/known-exploited-vulnerabilities-catalog
- CISA Secure by Design: https://www.cisa.gov/securebydesign
- OWASP Application Security Verification Standard: https://owasp.org/www-project-application-security-verification-standard/
- OWASP API Security Top 10: https://owasp.org/www-project-api-security/
- OWASP Secure Application Development: https://cheatsheetseries.owasp.org/cheatsheets/Secure_Application_Development_Cheat_Sheet.html
- GitHub Actions secure use: https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions
- NIST Cybersecurity Framework: https://www.nist.gov/cyberframework

An advisory is not proof that ETG is affected. Match each alert to the actual package, version, exposed service and deployment configuration before taking action. Do not run tests against third-party systems without written authorization.

## Current implementation status

- This repository now has a dedicated GitHub Actions security workflow for Python dependency auditing and CodeQL source analysis.
- Authentication endpoints now apply endpoint-specific throttles: anonymous login attempts are limited to 5 per minute per client IP; authenticated OTP requests are limited to 3 per hour per account; OTP confirmation attempts are limited to 10 per hour per account. Automated tests cover the login lockout response.
- The existing Django CI workflow remains separate.
- The security workflow does not deploy, access production data or transfer money.
- Workflow results must be reviewed after GitHub executes them; adding a workflow is not evidence that a scan passed.
- Throttles use Django REST Framework's cache backend. Before operating multiple web workers/instances, configure and verify a shared Redis/Valkey cache; per-process local memory does not provide a fleet-wide limit. Proxy/IP forwarding must also be configured so client IPs cannot be spoofed.
- No always-on threat-intelligence feed, SOC, 24/7 monitoring, MFA/WebAuthn rollout, provider-signed webhook verification or independent penetration test is claimed by this document.

## Release checklist

- [ ] Review and resolve dependency audit findings.
- [ ] Review CodeQL alerts and document accepted false positives.
- [ ] Verify permissions on all customer, seller, finance and staff endpoints.
- [ ] Verify payment-provider signatures and replay protection before enabling live callbacks.
- [ ] Confirm rate limits for login, password reset, search, checkout and messaging.
- [ ] Confirm secrets are stored outside Git and rotate any exposed credentials.
- [ ] Complete backup restore rehearsal and record evidence.
- [ ] Complete an authorized security assessment before public production launch.


## Browser security defaults — 2026-12-30

- Session cookies are HttpOnly, SameSite=Lax and Secure whenever DEBUG is off.
- CSRF cookies are SameSite=Lax and Secure whenever DEBUG is off; they remain readable by same-origin application JavaScript where the checkout requires the CSRF header.
- Referrer policy is strict-origin-when-cross-origin; content-type sniffing is disabled and framing is denied.
- HTTPS redirect and HSTS remain production-only. Local HTTP development remains usable.
- These response headers reduce common browser-side exposure but do not replace CSP design, dependency review, object-level authorization, MFA or penetration testing.


## Dependency advisory tracking — 2026-12-30

- The application dependency constraint currently allows Pillow 13.x because the configured package index exposes 13.0.0 but does not expose 13.1.0. A requirement for 13.1.0 made both dependency installation and the Django test job fail before tests could start.
- Pillow 13.0.0 remains subject to the ImageMath overflow advisory tracked as CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9. This is an acknowledged unresolved dependency risk, not a security fix.
- Keep the dependency audit enabled and failing closed while the package source has no installable fixed release. Recheck the official package index and advisory before widening or raising the pin. Do not suppress the advisory merely to obtain a green CI badge.
