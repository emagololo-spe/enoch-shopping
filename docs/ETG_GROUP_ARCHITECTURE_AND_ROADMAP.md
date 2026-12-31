# ENOCK TECHNOLOGIES GROUP — Group Architecture and Delivery Roadmap

## 1. Company model

ENOCK TECHNOLOGIES GROUP (ETG) is the parent technology company. It owns and governs a portfolio of independently deliverable products and business divisions. Enock Shopping Center is the first operating product and initial route to customers and revenue; it is not the definition or limit of ETG.

**Long-term vision:** a global technology group spanning software, artificial intelligence, hardware, connectivity, digital services, media technology and infrastructure.

**Expansion principle:** prove useful products in Uganda, expand across African markets where local regulation and partnerships permit, then enter wider international markets.

## 2. Product and division portfolio

| Division | Product direction | Initial boundary |
|---|---|---|
| Commerce and financial technology | Enock Shopping Center, seller marketplace, agent-marketer commissions, Smart POS, wallets and payment integrations | Marketplace checkout, seller controls and auditable payment/commission foundations first. Lending, stored-value wallets and payouts require separate legal, risk and provider readiness. |
| AI and software | AI assistants, business automation, SaaS tools, OCR, voice/image interfaces and developer products | Build modular services and APIs; do not couple AI providers to core order/account records. |
| Connectivity and infrastructure | Enock FreeNet, network management, cloud services and future connectivity infrastructure | Begin with a documented technical prototype and lawful network operations; do not represent a prototype as an ISP. |
| Hardware and IoT | Smart POS devices, device integrations, sensors and future hardware products | Reuse supported commodity hardware before custom manufacturing. |
| Media and communications technology | Tools and integrations for broadcasters, publishers, creators and communications platforms | Build opt-in publishing, syndication and analytics integrations; partnerships and platform APIs are required. |
| Global partnerships and distribution | LinkedIn and other professional networks, payment/logistics providers, business associations, universities, media partners and technology vendors | Use official APIs, permissioned integrations and written agreements; no assumption of automatic access to third-party platforms. |
| Digital services and growth | Enock Digital & Marketing Agency and other customer-facing services | Use service revenue and customer feedback to validate demand and fund product development. |

## 3. Shared group platform

Products should remain independently deployable while reusing a small set of shared capabilities through versioned APIs and explicit ownership boundaries:

- **Identity and access:** central account identity where appropriate, product-scoped roles, MFA, session security, audit trails and account recovery controls.
- **Organization and partner registry:** sellers, merchants, agents, suppliers, media partners and service providers with verification and agreement status.
- **Payments and financial records:** provider adapters, payment intents, immutable transaction references, reconciliation and append-only financial events. A payment status alone is not proof of settlement.
- **Messaging and notifications:** user preferences, transactional notifications, delivery status and consent.
- **Catalog and content:** product/content metadata with product-specific ownership and moderation.
- **Integration gateway:** versioned APIs, webhooks with signature verification, rate limits, retries, idempotency keys and integration health monitoring.
- **Analytics:** privacy-aware, role-scoped reporting based on verified events rather than client-submitted totals.
- **Operations and security:** secrets management, backups, monitoring, incident response, dependency updates and disaster recovery.

Do not force every future product into one database or one Django app. Start with a modular monolith where domain boundaries are clear; extract independently scaled services only when traffic, team ownership, security or deployment needs justify it.

## 4. Marketplace financial rules

- Platform-owned products (Product.seller is null) do not generate seller commissions.
- Third-party seller commissions must use an explicitly approved agreement rate, captured as a sale-time snapshot. A mutable profile or product setting must not silently rewrite historical transactions.
- Commission bases must be order-item line totals (unit_price × quantity) and identify seller, buyer, order and currency.
- Separate gross merchandise value, platform commission, seller payable, refunds, reversals and actual cash settlement.
- Create commissions only at a defined eligible business event. For prepaid orders this requires verified provider settlement; COD requires a separately recorded collection/delivery event. Refunds and partial refunds require linked reversal entries.
- Never mark a seller payout paid without provider settlement evidence and reconciliation. Staff approval is not settlement.
- Use database constraints and idempotency keys to prevent duplicate commission, payment and payout events.

## 5. Security and governance

- Least-privilege access for customers, sellers, agents, staff, finance operators and administrators.
- Sensitive changes require audit records; no client can set roles, seller verification, commission agreements, payment status or payout status.
- Verify external webhook signatures and replay protection before accepting provider state changes.
- Encrypt secrets and sensitive data in transit and at rest; keep credentials out of source control and logs.
- Establish privacy notices, retention schedules, consent, data export/deletion procedures and jurisdiction-specific compliance before market expansion.
- Keep backups restorable and rehearse recovery. Database migrations and production releases require reviewed plans and explicit approval.

## 6. Delivery sequence

### Phase 1 — Reliable foundation (current)
Django domain boundaries, identity and role protections, marketplace catalog/cart/checkout, migration safety, CI, order/payment ownership, provider fail-closed behavior and accurate seller reporting.

### Phase 2 — Marketplace financial integrity
Order-item commission snapshots, seller statements, refund/reversal ledger, COD collection confirmation, payout requests and approvals, provider settlement reconciliation, and finance audit reports. No live payout until provider and legal readiness is demonstrated.

### Phase 3 — Uganda operations
Mobile-first seller/buyer experience, verified MTN/Airtel/card integrations, delivery operations, customer support, tax/shipping rules, fraud monitoring, merchant onboarding and operational dashboards.

### Phase 4 — Connected products
Smart POS offline-first sync, agent/marketing workflows, partner APIs, notifications, and selected AI assistance. Each integration must have a clear consent, security and support model.

### Phase 5 — Regional scale
Country-specific currencies, payment rails, logistics, language, tax, data-protection and partner configuration. Expand country by country after operational validation.

### Phase 6 — Global group portfolio
Independent product teams and deployment lifecycles, shared group governance, international partnerships, AI/software products, hardware/IoT and connectivity infrastructure where financially and legally viable.

## 7. Engineering operating rules

1. Develop on solid-invention; protect main.
2. Make small, reviewable commits with tests and update docs/ETG_MASTER_PROGRESS.md.
3. Keep secrets, customer data and production database snapshots out of Git.
4. Do not run migrations against an existing database until backups, data mapping and a restore rehearsal are approved.
5. Do not deploy or merge to production without explicit owner approval.
6. Report honestly which checks used SQLite/mocks and which integrations were verified against real providers.
7. Prioritize a working, secure Uganda launch over speculative breadth, while preserving the group architecture above.
