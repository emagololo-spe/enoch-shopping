# ETG Security Policies

Status: baseline policy draft; not a certification or compliance claim.

## Minimum engineering rules

- Store secrets in approved environment/secret stores, never in Git.
- Use HTTPS and secure session settings in production.
- Require authentication and least-privilege authorization for private data and
  administrative actions.
- Validate input and protect state-changing requests with CSRF protections.
- Do not trust browser redirects as payment proof; verify provider callbacks.
- Do not log passwords, payment credentials, tokens or unnecessary personal
  data.
- Review dependencies, migrations and infrastructure changes before release.
- Back up production data and test restoration before risky changes.
- Keep audit records for privileged and financial operations.
- Require human review for high-impact financial, legal, employment or
  account-security decisions made with AI.

## Current implementation gaps

MFA, WebAuthn, rate limiting, signed payment webhooks, centralized audit,
incident alerting and verified production backup restoration are not confirmed
as implemented. Treat them as required work, not existing controls.

Review this policy against applicable law and NIST CSF 2.0, ISO/IEC 27001:2022
and OWASP ASVS before operational adoption.
