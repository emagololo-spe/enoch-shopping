# ETG Business OS — Dashboard and Product Integration Implementation Blueprint

**Prepared:** 30 December 2026  
**Repository:** `emagololo-spe/enoch-shopping`  
**Branch:** `solid-invention`  
**Release target:** 30 December 2026 — owner-reviewed candidate, not an automatic production launch  
**Parent:** ELEVATE TECHNOLOGIES GROUP  
**Marketplace product:** Enock Shopping Center

> This blueprint is a work package for implementation and acceptance. Existing code is not assumed to satisfy a requirement until its route, permission check, tests and user-visible behavior are verified.

## 1. Engineering outcome

Deliver one coherent ETG Business OS dashboard that gives authorised staff a reliable operational overview and launches existing product workspaces. Keep Enock Shopping as a separate marketplace product with its own customer and seller experience. Avoid creating a second set of models or duplicating working business modules merely to make the dashboard look complete.

The initial deployment should be a controlled Uganda pilot. Regional/global expansion, live provider integrations and public media partnerships remain separately gated.

## 2. Navigation and dashboard information architecture

### A. Executive overview
- Group identity, slogan and compact navigation.
- Date/time and selected reporting period.
- Operational notices and unresolved critical alerts.
- KPI cards only from verified database queries: orders, merchants, products, support queue and approved finance-ledger totals.
- Every financial metric shows currency and accounting basis; never combine UGX, USD or other currencies into a misleading total.
- No invented figures or simulated live feeds.

### B. Product workspaces
- Enock Shopping Center — opens the existing marketplace route/workspace; customer and seller authentication stays separate.
- ETG Business Services — approved digital-services workspace.
- Education and Learning.
- Advertising and Media.
- AI Assistant.
- Integrations and Global Connect.
- Support and Customer Care.
- Group Finance.
- People, Tasks and Strategic Objectives.
- Cybersecurity Operations Centre.
- Shipping and Delivery Operations.

Each tile must use an existing named URL or a deliberately implemented route. A disabled/unavailable tile must say why; it must not link to a dead placeholder.

### C. Global media and communications
- Global TV & Radio directory with provider name, country, language, category, official link, verification state and last checked date.
- Only display playable streams where the publisher provides a lawful, stable public stream and its use is permitted.
- Do not scrape private feeds or bypass access controls.
- LinkedIn and other platform integrations use OAuth/approved APIs, scoped permissions, token encryption and revocation.
- Distinguish directory entries from connected accounts and connected accounts from recently verified operational connections.
- Public posting, broadcast distribution and paid promotion require owner approval.

### D. Finance and commission
- Currency-separated read-only finance summary.
- Approved commission entries, refund reversals, seller payable, payout status and reconciliation exceptions.
- Preserve agreement snapshots and the agreed rate for each order.
- Keep ETG operational income, seller funds, customer refunds, provider fees, taxes and liabilities distinct.
- No payment initiation or automatic payout from dashboard summaries.
- Export actions must be role-restricted, logged and minimise personal data.

### E. Operations and customer trust
- Order/fulfilment status, delivery exceptions, returns and support queues.
- QR/OTP delivery verification bound to one order, expiring and single-use.
- Customer support tools must enforce assigned-role and object-level permissions.
- Staff can see only the minimum customer data needed for their work.
- Incident and audit summaries link to restricted detail views.

### F. AI assistant
- Separate public shopping assistant from internal staff assistant.
- Internal assistant receives only the minimum records allowed by the signed-in user's role.
- Read-only by default. For consequential actions (refund, payout, account disablement, staff access change, publication, deployment), require a human confirmation and record an audit event.
- Never execute arbitrary code in the production web process or expose secrets to prompts/logs.
- Show when a response is generated from current application data versus general guidance.

## 3. Role-to-workspace access matrix

| Role | Default access | Explicitly excluded unless separately granted |
|---|---|---|
| Owner | Group overview, governance, approvals, audit and all authorised workspaces | Secret values, customer passwords, payment PINs |
| ETG administrator | Assigned group operations and staff administration | Owner-only approvals and unrestricted finance actions |
| Finance | Ledger, commission, reconciliation, approved exports | Customer authentication secrets, unrelated private messages |
| Support | Assigned support tickets and minimum order context | Payout controls, staff access administration |
| Seller | Own products, stock, orders and seller statements | Other sellers' records and ETG staff tools |
| Delivery worker | Assigned deliveries and verification workflow | Full customer profile, finance ledger, other workers' jobs |
| Customer | Own profile, cart, orders, returns and support | Any other account or internal ETG workspace |
| Media/advertising staff | Assigned campaigns, approved assets and moderation | Payment credentials, unrelated customer records |

Authorization is enforced server-side on every request and object query. Navigation visibility is convenience, not a security boundary.

## 4. Existing module inventory to integrate, not duplicate

Repository inspection found these existing Django areas and routes. The integration pass should verify each implementation and test before marking it ready:

| Area | Existing route / evidence | Integration work |
|---|---|---|
| Marketplace | `storefront.urls` at root; catalog/cart/orders APIs | Preserve independent buyer/seller journeys |
| Group finance | `/api/admin/group-finance/` | Add permission-aware read-only dashboard summaries and exception links |
| Staff access | `/business-os/access-control/` | Link role-aware staff governance |
| Staff people/tasks | `/business-os/people/`, `/business-os/tasks/` | Role-filter dashboard shortcuts |
| Objectives | `/business-os/objectives/` | Show progress only from persisted objective records |
| Cybersecurity | `/business-os/cybersecurity/` | Surface security posture as control status, not intrusion-detection claims |
| Health | `/business-os/health/`, `/health/` | Use protected operational detail and minimal public liveness |
| Advertising | `/business-os/advertising/moderation/`, `/business-os/advertising/billing/` | Separate advertiser and staff workflows |
| Media moderation | `/business-os/media-moderation/` | Link to moderated asset records |
| Support | `/support/` | Queue counts and assigned ticket shortcuts |
| Education | `/learn/` | Product workspace tile |
| AI | `/ai/` | Role-scoped assistant entry |
| Integrations | `/integrations/` | Provider registry and verified health states |
| Delivery | `/business-os/shipment-verification/`, `/driver/operations/` | Restricted operations and courier views |

The current project root URL configuration exposes these routes. There is no `dashboard/` Django app in the inspected branch tree; do not create a parallel dashboard app until the existing storefront/business-OS entry point and template inheritance have been fully reviewed.

## 5. API and data contracts

- Use versioned API namespaces for new shared contracts (for example `/api/v1/etg/overview/`).
- Return only fields required by the caller's role.
- Use pagination for lists and bounded date ranges for reports.
- Use Decimal for money; include ISO currency code on every amount.
- Use UTC timestamps in APIs and render the user's configured timezone in the UI.
- Return explicit states such as `connected`, `pending`, `disabled`, `degraded`, `unknown`; do not infer health from the presence of credentials.
- Keep external provider calls out of page rendering; use background jobs, timeouts and retries with idempotency where appropriate.
- Use consistent error envelopes without stack traces or secret/provider payload leakage.

Suggested overview response sections:
- `period`: start/end, timezone, generated_at.
- `commerce`: counts and status breakdowns.
- `finance_by_currency`: ledger basis and per-currency totals.
- `operations`: fulfilment/support/incident counts.
- `integrations`: provider display name, state, last verified observation.
- `permissions`: server-derived capability flags for the current user.

## 6. Dashboard UI acceptance

- Mobile-first layout that works at 360px wide and on desktop.
- ETG blue/purple brand palette, clear typography, accessible contrast and keyboard focus.
- Preserve requested sections: Global TV & Radio, commission overview, Global Connect, quick actions, AI Assistant, news/updates, worldwide vision, product tiles and footer.
- Keep navigation labels understandable and avoid dense admin tables on small screens.
- Every status has text as well as color; never rely on color alone.
- Loading, empty, error and permission-denied states are designed.
- Avoid displaying private customer names, phone numbers or addresses in group-wide overview cards.
- External news must show source and publication date; unverified headlines are not presented as ETG announcements.

## 7. Security and resilience implementation checklist

- [ ] Role-based view and API permissions reviewed for every workspace.
- [ ] Cross-customer and cross-seller object access tests pass.
- [ ] Staff invitation, recovery, MFA enrollment/recovery and offboarding tested.
- [ ] Sensitive actions have append-only audit evidence.
- [ ] Rate limits cover login, OTP, recovery, search and expensive APIs.
- [ ] CSRF, HTTPS, secure cookies, host validation and production DEBUG-off verified.
- [ ] File upload quarantine, type/size checks and malware scanning verified before enabling public uploads.
- [ ] Integration OAuth state, redirect allowlist, token encryption, scopes and revocation verified.
- [ ] Background jobs are idempotent, retry-bounded and observable.
- [ ] Database backup and isolated restore completed.
- [ ] Security/dependency scan findings triaged.
- [ ] Independent security review completed before significant live customer/payment traffic.

## 8. Test plan

Run against the exact reviewed commit in a clean Python 3.12 environment:

```bash
python -m pip install -r requirements.txt
python -m pip check
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 2
python manage.py collectstatic --no-input
```

Then stage and manually verify:
1. Anonymous visitor sees only public marketplace and public information.
2. Customer cannot access ETG staff routes or another customer's records.
3. Seller cannot access another seller's products, orders or statements.
4. Delivery worker sees only assigned jobs and cannot mark another order delivered.
5. Support and finance roles see only their permitted workspaces.
6. Owner/admin staff invitation and revocation paths work without exposing tokens.
7. Finance summaries reconcile with approved ledger records for each currency.
8. Marketplace checkout remains non-live until owner payment setup and approval.
9. Every dashboard tile resolves to a real route or an explicit unavailable state.
10. Mobile navigation, accessibility, error states and page performance are acceptable.

Record test output, environment, commit SHA and unresolved defects. CI passing is necessary but not sufficient for production readiness.

## 9. Release calendar and decision

**30 December 2026 — candidate preparation**
- Freeze the candidate scope and confirm branch/commit.
- Run clean-environment CI and review the full diff.
- Verify Render service settings, PostgreSQL, static/media persistence and secrets.
- Confirm backup/restore evidence and migration plan.
- Complete staging smoke tests and owner review.

**31 December 2026 to New Year pilot**
- Only enable workflows that passed their acceptance gates.
- Keep live MTN/Airtel/bank/card transactions, refunds and payouts disabled until owner-led provider setup, sandbox verification and explicit approval.
- Invite a small controlled set of pilot customers/merchants only after privacy, support and rollback readiness are confirmed.
- Monitor failures, support volume, checkout integrity and customer feedback before expanding.

A date is a target, not evidence of readiness. If critical security, data integrity, payment-state or restore checks fail, delay the affected workflow. Never trade customer safety for the calendar.

## 10. Owner handover

Owner-controlled tasks:
- MTN MoMo and Airtel Money provider onboarding, merchant credentials, callback URLs and production approvals.
- Bank/card arrangements, provider fees and settlement-account validation.
- Render billing/plan decisions and domain/DNS ownership.
- Legal, tax, privacy and consumer-protection review.
- Approval of public launch announcements, advertising spend and customer communications.

Engineering tasks:
- Implement the dashboard and API integrations against existing modules.
- Keep provider adapters disabled by default and document sandbox contracts.
- Add regression tests, update operating procedures and report exact evidence.
- Never perform live money movement or production deployment without explicit approval.

## 11. Work-item status vocabulary

- **Implemented:** code/configuration exists in the repository.
- **Tested:** exact command or scenario passed, with recorded evidence.
- **Blocked:** dependency or environment prevents completion.
- **Pending owner action:** provider, legal, billing, domain or approval task belongs to owner.
- **Not started:** no implementation evidence exists.

This blueprint is not a certification, penetration-test report, legal opinion or claim that all planned ETG divisions are operational.
