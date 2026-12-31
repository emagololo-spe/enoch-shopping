# ETG Global Product Vision and Roadmap

**Company:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Official slogan:** Building Technology. Connecting Africa. Empowering the World.  
**Product principle:** One connected ecosystem; independently usable products.  
**Initial market:** Uganda, followed by East Africa, the rest of Africa and international markets.  
**Status:** Approved direction for planning; features remain planned until implemented and verified.

## 1. Product vision

ETG is a connected technology ecosystem that helps individuals, families, entrepreneurs, merchants, organisations and developers buy, sell, earn, learn, work, communicate and operate businesses.

ETG must not become a collection of unfinished features. Every product must solve a defined user problem, have a responsible division, a sustainable operating model, clear privacy/security boundaries, support arrangements and measurable acceptance tests.

## 2. Experience and product architecture

### Connected ecosystem
- Provide a common ETG entry point and service directory, with clear links into individual products.
- Use consistent design, accessibility, language, support and security standards.
- Provide single sign-on only after its threat model, account recovery, session isolation and product-specific authorization have been verified.
- Do not assume that a shared login means shared permissions. Each product must enforce its own roles and object-level access.
- Users must be able to use an independently hosted product directly without first navigating through a super-app.
- Product-specific profiles, data boundaries, terms, privacy notices and support ownership remain explicit.
- Do not introduce a cross-product data lake or share personal data between products without a lawful purpose, clear notice and appropriate consent.

### Access for everyone
- Mobile-first, responsive interfaces, including low-cost Android devices.
- Low-bandwidth pages, compressed media, graceful error handling and accessible forms.
- Offline access limited to safe public app-shell content and clearly labelled local drafts. Financial, account, order, approval and private actions require online server confirmation.
- Progressive localisation: English first, then validated regional languages and local formats.
- Accessibility: keyboard and screen-reader support, contrast, scalable text, captions and voice alternatives.
- Human support and accessible complaint/escalation routes for important services.

## 3. Product portfolio register

All items below begin as **Planned** unless a separate progress record proves a working implementation. Existing foundations must be audited before adding duplicate modules.

| Product / capability | User value | Initial scope | Status |
|---|---|---|---|
| ETG One / Ecosystem Hub | Find and enter ETG services easily | Service directory, product links, shared help, preferences; later secure SSO | Planned |
| ETG AI Assistant | Get help using natural language | Text help, grounded answers, user consent, human handoff, usage controls | Planned |
| Enock Shopping | Buy and sell goods/services | Seller onboarding, catalogue, checkout, buyer protection, returns and delivery | Partial; verify each workflow |
| ETG Wallet & Payments | Pay and track transactions | Provider-backed checkout, receipts, refunds and reconciliation; stored-value wallet only after legal/provider approval | Partial / externally dependent |
| ETG Business Manager | Run a small business | POS, stock, sales, expenses, invoices, customers, branches and reports | Planned |
| ETG Academy | Learn practical skills | Courses, lessons, assessments, progress and appropriately labelled certificates | Planned |
| ETG Careers | Find legitimate work | Verified employers, vacancies, CV tools, applications and scam reporting | Planned |
| ETG Logistics | Fulfil orders reliably | Carrier onboarding, dispatch, tracking, delivery evidence and returns | Planned |
| ETG Agriculture | Connect farmers and buyers | Produce/livestock listings, farm records and market information | Planned |
| ETG Trust & Protection | Use services safely | Verification, reporting, dispute handling, account recovery, MFA and fraud controls | Partial foundation; verify |
| ETG Global Trade | Reach regional/global markets | Trade partner checks, export information, documents and logistics integrations | Planned |
| ETG Connect | Communicate and collaborate | Customer support conversations, business messaging and team collaboration | Planned |
| ETG Energy & Connectivity | Access energy and connectivity solutions | Solar/equipment commerce, partner connectivity and safe pilots | Planned / external dependencies |
| ETG Developer Platform | Build integrations and extensions | API catalogue, keys, scopes, webhooks, documentation and developer support | Planned |

## 4. Differentiating capabilities

### One-Click Business Creation
A guided setup flow should help an entrepreneur create a business profile, shop, catalogue, stock register, invoices and customer contact channel. The user reviews and confirms every generated detail. Never publish listings, contact customers or charge money without explicit user action.

### ETG Earn
A verified opportunity directory for marketplace selling, freelance services, delivery work, legitimate vacancies and approved agent programmes. Clearly disclose eligibility, fees, commissions and risks. Never promise guaranteed earnings or require deceptive upfront payments.

### Universal Support
Allow users to submit text, voice notes or screenshots. AI may classify and draft responses using approved knowledge sources; uncertain, sensitive, financial or disputed cases must be escalated to a human. Users must be told when they are interacting with AI.

### Fair Marketplace
Transparent prices, commissions and delivery charges; authentic reviews; seller verification; clear refund/return rules; dispute resolution; and no fake reviews, fake scarcity or deceptive discounts.

### Digital Access
Optimise for low-cost devices, slow networks, accessible layouts, local languages and assisted support. Measure actual performance on representative devices and networks.

## 5. Trust, privacy and safety requirements

- Data minimisation and purpose limitation across every product.
- Product-specific authorization and tenant/object-level access checks.
- Strong password storage, MFA/passkeys where supported, secure recovery, session controls and suspicious-activity monitoring.
- Encryption in transit and appropriate protection at rest; secrets only in managed environment configuration.
- Audit high-risk actions without exposing passwords, OTPs, payment credentials or unnecessary personal data.
- Transparent fees, terms, consent, privacy notices, data export/correction/deletion processes and retention schedules.
- Human review for consequential decisions involving employment, credit, identity, account suspension or financial disputes.
- AI must disclose uncertainty, protect user data, resist prompt injection and never independently approve payouts, loans, employment decisions or other high-impact actions.
- Fraud reporting, abuse moderation, appeal routes and incident response.
- Country-by-country legal, tax, consumer-protection, data-protection and payment-provider review before market launch.

## 6. Revenue principles

Potential revenue sources include disclosed marketplace commissions, optional business subscriptions, clearly labelled advertising, enterprise software, logistics coordination, premium AI usage and metered developer/API services.

Free entry-level access should remain useful. Pricing must be understandable before a user commits. Do not sell personal data, hide fees, make essential account recovery conditional on payment or use manipulative engagement patterns.

## 7. Phased delivery plan

### Phase 0 — Foundation and proof (current priority)
- Stabilise the existing Django platform, database/migration safety, CI and Codespaces workflow.
- Complete identity, invitation, account recovery, role boundaries, audit, accessibility and support foundations.
- Build a product/division registry and service navigation only after auditing existing routes and dashboard requirements.
- Establish product status, owner, risk, dependencies and measurable acceptance criteria.
- No production migrations, live payments or deployment without explicit owner approval.

### Phase 1 — Useful Uganda launch
- Complete Enock Shopping core customer and seller journeys.
- Complete buyer protection, refunds/disputes, delivery and transparent seller settlement controls.
- Build ETG Business Manager's smallest useful slice: products/stock, sales, receipts and daily reports.
- Validate with a small group of real users and merchants before broad launch.

### Phase 2 — Everyday utility
- ETG One service hub and safe cross-product navigation.
- ETG AI Assistant for support and business workflows, with human handoff.
- ETG Careers and Academy initial services.
- Low-data and accessibility improvements based on device/network testing.

### Phase 3 — Regional services
- Logistics and agriculture integrations.
- Local language and currency support.
- Regional payment, delivery and trade partnerships after due diligence and sandbox testing.

### Phase 4 — Global ecosystem
- International trade, developer APIs, enterprise integrations and additional regions.
- Energy/connectivity pilots and hardware partnerships only with operational, safety and regulatory readiness.

Phases may overlap only where dependencies and team capacity permit. Do not start broad expansion while core trust, support, finance or reliability gates are failing.

## 8. Success measures

Track cohorts and outcomes, not vanity downloads alone:
- Weekly/monthly active users and meaningful repeat use.
- Successful user tasks and completed orders.
- Customer satisfaction, complaint rate and resolution time.
- Seller retention, net seller earnings and payout timeliness.
- Business retention and time saved on routine operations.
- Payment reconciliation accuracy, refund time and fraud losses.
- Crash-free sessions, page performance on low-end devices and low-bandwidth completion.
- Accessibility defects, language coverage and support availability.
- Privacy/security incidents and time to contain them.

Define baselines and targets only after collecting reliable pilot data. Do not invent performance claims.

## 9. Delivery governance

Every product increment must include:
1. A named user problem and target users.
2. Product owner/division and operating support owner.
3. Data classification, privacy impact and threat review.
4. UI states for success, empty, loading, error, offline and accessibility.
5. Server-side authorization and abuse/rate controls.
6. Tests for normal, negative, boundary and concurrency cases as appropriate.
7. Documentation, migration/rollback plan and dependency list.
8. CI verification on the exact commit.
9. Status recorded as Planned, In development, Implemented, Tested, Live or External dependency.

A page or model alone is not a completed product. Live status requires operational readiness and explicit launch approval.

## 10. Immediate next implementation slices

1. Audit the current dashboard and URL structure; map existing modules to this portfolio without duplicating features.
2. Add a product/division catalogue with owner, status, audience, access policy and launch dependencies.
3. Build the ETG service hub using that catalogue, with links to independently usable product workspaces.
4. Add product status and service-health visibility without exposing secrets or allowing arbitrary self-deployment.
5. Select the first customer-facing workflow from Enock Shopping and Business Manager using pilot evidence.

## 11. Explicit non-goals until separately approved

- No automatic money transfers, stored-value wallet or lending without provider onboarding, legal review, security testing and explicit owner approval.
- No sale of personal information.
- No AI-only decisions for employment, credit, account bans or financial approvals.
- No public staff self-registration or privilege escalation.
- No production migration, deployment, external message sending or payment activation as a side effect of feature development.


## 12. Research-informed global commerce capabilities

The detailed requirements and source register are maintained in
`docs/ETG_GLOBAL_COMMERCE_TRENDS_AND_FEATURE_ROADMAP.md`. Use it as part of
this roadmap when planning Enock Shopping and the wider ETG portfolio.

The roadmap now explicitly includes:
- AI-assisted product discovery and comparison using accurate catalogue, price,
  stock and delivery data; every purchase still requires customer confirmation.
- Shoppable short video, moderated live commerce, creator/affiliate storefronts
  and transparent referral attribution.
- Verified-purchase reviews, seller trust signals, buyer protection, returns,
  refunds, dispute handling and human support.
- Unified inventory/order management across approved web, seller, social and
  future POS channels.
- Transparent delivery choices, collection/pickup, tracking and separate
  delivery-fee/courier-cost accounting.
- Uganda-first local payments, then localised multi-currency and cross-border
  trade after provider, logistics and legal readiness.
- Second-hand/refurbished goods, repair and buy-back/recycling with condition
  disclosures and verified partners.
- Search-engine and AI-agent discoverability through accurate structured
  product data, permissioned feeds/APIs and merchant controls.
- Merchant tools, digital-commerce education, verified opportunities and
  privacy-conscious customer support.

Delivery priority is: (0) trust, core commerce, finance, delivery and low-data
readiness; (1) Uganda search, reviews, merchant tools, video, referrals and
safe AI discovery; (2) regional payments, live commerce and trade; (3) advanced
shopping-agent APIs, international merchant networks and selective AR/3D.

These are approved planning requirements, not evidence of implementation or
availability. Preserve separate ETG and Enock Shopping login arrangements.
Do not enable AI autonomous purchases, real-money provider actions, stored-value
wallets, lending, external publishing or production changes without their
existing approval gates.
