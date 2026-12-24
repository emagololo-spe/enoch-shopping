# ETG Incident Response Plan

Status: response procedure draft. No staffed Security Operations Centre or
continuous monitoring is claimed.

## Response stages

1. **Report and record:** capture time, reporter, affected service, indicators
   and immediate user impact. Do not include credentials in the incident log.
2. **Classify:** assess confidentiality, integrity, availability, financial
   impact, scope and regulatory/privacy implications.
3. **Contain:** authorized operators isolate affected credentials, accounts,
   integrations or systems while preserving evidence. Avoid destructive
   cleanup.
4. **Investigate:** preserve relevant logs and snapshots; determine affected
   records, attack path and persistence.
5. **Recover:** restore from verified sources, rotate affected credentials,
   validate integrity and monitor for recurrence.
6. **Notify:** escalate to leadership, providers, affected people and relevant
   authorities as required by law and contracts.
7. **Review:** document root cause, timeline, decisions, recovery evidence and
   tracked remediation.

## Roles and escalation

Assign an incident lead, technical responder, business/privacy decision-maker
and communications owner before production launch. Define on-call coverage,
provider contacts and legal notification deadlines. These roles and escalation
channels are not currently verified as operational.

## Exercise

Run tabletop exercises for account takeover, payment callback fraud, database
exposure and backup restoration. Record outcomes and remediation; do not claim
operational readiness before evidence exists.
