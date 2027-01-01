# ELEVATE TECHNOLOGIES GROUP (ETG)
## Master Technology Vision and Development Roadmap

**Parent organisation:** ELEVATE TECHNOLOGIES GROUP  
**Existing product:** Enock Shopping Center (a distinct ETG product with its own customer/seller experience)  
**Repository:** https://github.com/emagololo-spe/enoch-shopping  
**Development branch:** solid-invention  
**Deployment target:** Render  
**Initial market:** Uganda, followed by Africa and global markets

## 1. Vision
Build a global technology group from Uganda: a parent organisation that develops, owns and operates interoperable products across commerce, software, artificial intelligence, digital media, connectivity, hardware and infrastructure. Grow through tested products, real customers, partnerships, sustainable revenue and responsible investment. Planned integrations must never be represented as operational before they are built and verified.

## 2. Group structure
ETG is the parent organisation. Products should be independently understandable and deployable while sharing approved identity, security, billing, analytics and integration services where appropriate.

1. **Commerce and marketplaces:** Enock Shopping Center, seller tools, agent commerce, inventory, orders, delivery and returns.
2. **Business software:** POS, stock management, invoicing and business administration tools.
3. **Artificial intelligence:** customer and business assistants, search, recommendations, automation and translation.
4. **Media and communications:** media discovery, broadcaster and publisher partnerships, creator tools, and integrations with social and professional platforms such as LinkedIn.
5. **Connectivity and infrastructure:** Enock FreeNet research, network-management tools, hosting and infrastructure partnerships.
6. **Hardware and devices:** device management, smart POS equipment and future locally relevant hardware.
7. **Digital services and marketing:** websites, software development, digital marketing, data services and customer support.

These are strategic product areas, not a claim that every division is already built or legally established.

## 3. Architecture principles
- Keep the existing Django marketplace stable; extend it in small, reviewable increments.
- Prefer a modular monolith initially. Introduce microservices only when measured scale or operational needs justify them.
- Use PostgreSQL in production and keep Django domain apps separated with clear model and migration ownership.
- Expose documented, versioned APIs for approved product-to-product communication.
- Use background jobs for slow or retryable tasks when supported by the deployment infrastructure.
- Store media in configured object storage rather than relying on ephemeral application disk.
- Keep secrets in environment variables or a secrets manager, never in Git.
- Add audit trails for sensitive administrative and financial actions.
- Design for mobile-first access, low bandwidth, accessibility and localisation.

## 4. Shared platform capabilities
Build shared capabilities when a real product needs them: account and identity strategy; role-based access; API authentication and rate limiting; notification adapters; payment adapters and verified webhooks; currency and country configuration; structured logs and error reporting; backups and restore procedures; privacy, consent and data-retention workflows.

Never store raw card details or expose payment credentials. Live transactions require provider onboarding, production credentials, testing, reconciliation and appropriate legal approval.

## 5. Development phases and acceptance gates
### Phase 0 — Repository baseline and recovery
- Inspect the current branch, project structure, settings, dependencies and deployment configuration.
- Identify migration conflicts, broken imports, failing tests and unfinished integrations.
- Record the known-good state before changing application code.
- Maintain a progress and handover log.
**Exit gate:** reproducible setup, documented known issues and a test baseline.

### Phase 1 — Stabilise Enock Shopping Center
- Resolve Django system-check and migration-loading issues.
- Validate user, seller, catalog, cart, order, review, messaging, localisation, payment and shipping flows.
- Verify permissions and prevent access to other users' records.
- Add tests for checkout, stock deduction, order totals and payment status transitions.
- Verify static files, production settings, database configuration and Render deployment.
**Exit gate:** critical marketplace workflows pass automated tests and a documented deployment smoke test.

### Phase 2 — Controlled Uganda pilot
- Complete seller onboarding and verification procedures.
- Test product publishing, stock, checkout, fulfilment and customer support.
- Use payment sandboxes before enabling live collection.
- Define refund, return, dispute and seller-payout controls.
- Pilot with a small group of real users and merchants.
**Exit gate:** documented pilot results, resolved critical defects and safe operating procedures.

### Phase 3 — Shared ETG platform services
- Establish common API conventions and service boundaries.
- Introduce shared audit, notification, identity and integration capabilities where justified.
- Add central operational reporting without exposing sensitive data.
- Document safe integration patterns for future products.
**Exit gate:** at least two products use documented shared capabilities without unsafe database coupling.

### Phase 4 — Expand the product portfolio
Prioritise by customer demand, cost, legal requirements and measurable revenue potential. Candidate sequence: Enock Smart POS and inventory synchronisation; seller and small-business tools; AI-assisted shopping and support; digital services and marketing; media and platform partnerships; Enock FreeNet and infrastructure research; additional hardware and regional services.
**Exit gate:** each product has an owner, user problem, scope, security review, test plan and measurable launch criteria.

### Phase 5 — Regional and global expansion
- Localise currencies, languages, taxes, consumer protections and seller rules.
- Review data-protection and cross-border transfer obligations in each market.
- Establish local payment, logistics, media and technology partnerships.
- Scale infrastructure in response to measured traffic and reliability needs.
**Exit gate:** each market passes legal, operational, payment, support and reliability readiness checks.

## 6. Security and quality requirements
- HTTPS, secure cookies and supported Django security settings.
- Least-privilege permissions and secure administrative accounts.
- CSRF protection, output escaping and server-side validation.
- Secure password hashing, sessions and account recovery.
- Secret scanning and dependency vulnerability review.
- Payment webhook signature verification and idempotency.
- Protection against duplicate orders, stock races and duplicate payment processing.
- Automated tests, migration checks and deployment smoke tests.
- Database backups and a tested restoration procedure.

Do not claim a feature is secure or production-ready without evidence and testing.

## 7. Operating model and sustainability
Start lean using the existing project and affordable cloud development tools. Prioritise customer-funded services and small pilots before expensive infrastructure. Potential revenue streams include marketplace commissions, merchant subscriptions, POS services, software development, business automation, advertising products with user controls, and approved integration fees. Keep operating costs, provider fees, taxes and customer funds clearly accounted for. Obtain qualified legal, accounting and regulatory advice before offering regulated services.

## 8. Measurement
Track active customers and merchants; product publication and conversion; successful and failed checkouts; fulfilment and refund rates; payment reconciliation exceptions; uptime and response time; critical security findings; support resolution times; revenue, operating costs and cash runway; and customer retention and satisfaction. Set numerical targets only after collecting a reliable baseline.

## 9. Repository working rules for AI agents and contributors
1. Read the current repository state before editing.
2. Work on the designated development branch unless instructed otherwise.
3. Do not overwrite user work or discard uncommitted changes.
4. Inspect existing models and migrations before changing database structure.
5. Make small, logically grouped commits with descriptive messages.
6. Add or update tests for meaningful behaviour changes.
7. Run available checks and report exact commands and results.
8. Never fabricate test success, integrations, credentials or deployment status.
9. Never commit secrets, customer data, production database files or generated environment files.
10. Update the roadmap or progress log when project status materially changes.

## 10. ETG Black Site cybersecurity workstream

An owner-only defensive cybersecurity workspace is specified in [`docs/ETG_BLACK_SITE_CYBERSECURITY_ARCHITECTURE.md`](ETG_BLACK_SITE_CYBERSECURITY_ARCHITECTURE.md). It is intended to extend—not bypass or replace—the existing Cybersecurity Operations Centre. The implementation sequence is repository audit, owner-only shell with MFA/re-authentication, read-only approved telemetry, incident/evidence workflow, then staging security review. Initial scope excludes arbitrary command execution, external probing, covert surveillance, automatic production changes and financial actions. This is a planned workstream; no Black Site UI, models, APIs or ingestion adapters are claimed as implemented.

## 11. Current delivery focus
The repository has progressed beyond the initial read-only audit. Development continues in bundled, reviewable passes on `solid-invention`, with automated checks and explicit release gates.

Current focus areas:
- Close privacy and ownership regression coverage across orders, payments, notifications, messaging, sellers and finance.
- Complete dashboard parity while preserving all requested ETG sections and the separate Enock Shopping product experience.
- Connect existing business workspaces through documented, permission-checked routes rather than placeholder integrations.
- Finish marketplace pilot acceptance: checkout, stock, delivery, returns, refund evidence, reconciliation and customer support.
- Validate settings, migrations, deployment configuration and restore procedures in an isolated environment.

For each pass, record exact commits, test evidence, external dependencies and remaining blockers. Do not mark a feature live until provider connectivity and end-to-end behaviour are verified. Production migration, live payments, deployment, external publication and irreversible changes require explicit approval.

---
**Project status discipline:** This document describes the intended group vision and roadmap. It does not certify that planned divisions, integrations, products or services are implemented, operational, legally approved or revenue-generating.