# ETG and Enock Shopping — Global Commerce Trends Integration Plan

**Company:** ELEVATE TECHNOLOGIES GROUP (ETG)  
**Product:** Enock Shopping (independent marketplace under ETG)  
**Development branch:** `solid-invention`  
**Status:** Research-informed requirements and roadmap; these additions are not claims that the features are implemented or live.  
**Market sequence:** Uganda → East Africa → Africa → international markets.

## 1. Purpose

Use current, reputable commerce research to improve customer usefulness, merchant success, trust, repeat use and international readiness. ETG should not copy every trend or add features simply because they are fashionable. Each feature must solve a real user problem, be affordable to operate, protect customers and merchants, and pass its acceptance tests.

## 2. Research signals

The following 2026 sources informed this plan:

- DHL's 2026 E-Commerce Trends Report, based on 29,000 shoppers and 5,800 businesses across 29 countries, highlights AI-assisted commerce, payment and delivery convenience, returns, sustainable logistics and second-hand marketplaces: https://group.dhl.com/en/media-relations/press-releases/2026/dhl-ecommerce-trends-report-2026-old-rules-do-not-apply-in-the-age-of-ai.html
- NIQ's 2026 Commerce Revolution research describes agentic commerce, where AI systems discover and compare products using structured product data, current prices, stock and reviews: https://nielseniq.com/global/en/insights/report/2026/commerce-trends-intelligence/
- Worldpay / Global Payments' 2026 report identifies digital wallets, local payment preferences and cross-border payment localisation: https://www.globalpayments.com/en-gb/insights/gpr
- Worldpay's 2026 Agentic Commerce Report highlights the need for customer approval, human support and transaction reversal controls when AI agents participate in shopping: https://www.worldpay.com/en-GB/insights/articles/agentic-commerce-report-2026-out-now
- Shopify's 2026 social commerce analysis highlights short-form video, creator content, verified customer reviews, conversational commerce, privacy and returns: https://www.shopify.com/uk/enterprise/blog/social-commerce-trends
- Salesforce's 2026 commerce trends cover unified commerce, social shopping, live commerce and augmented product experiences: https://www.salesforce.com/commerce/ecommerce-trends/

Research findings are directional evidence, not a promise that every feature will succeed in Uganda or every market. Validate with ETG pilot users and merchants.

## 3. Enock Shopping customer and merchant feature set

### A. AI-assisted discovery and shopping
- Natural-language product search: shoppers describe their need, budget, location and constraints.
- AI product comparison using only current catalogue data, verified attributes, actual prices, stock and delivery quotes.
- Product recommendations explain why an item matches; sponsored placements must be labelled.
- Shopping assistant can build a cart draft, but the customer reviews the items, seller, quantity, delivery, total and terms before checkout.
- Explicit customer confirmation is mandatory for every purchase and payment. No autonomous spending, hidden subscriptions or unapproved reordering.
- Human support handoff for uncertain, disputed, safety-sensitive or financial questions.
- Merchant AI tools for product descriptions, translation and listing assistance; seller approves all published content.

### B. Social, video and live commerce
- Shoppable short videos and product demonstration galleries.
- Live product demonstrations with moderated chat, product cards and a clear route to the normal secure checkout.
- Creator/affiliate storefronts and referral links with transparent commission disclosure and attribution.
- Seller livestream scheduling and moderation controls.
- Captions, low-data video variants, report/block tools and clear recording/privacy notices.
- Never fake viewer counts, reviews, scarcity, endorsements or sales.

### C. Trust, reviews and buyer protection
- Verified-purchase reviews, photos/videos and structured product feedback.
- Seller verification badges tied to actual review status and renewal.
- Product authenticity, condition and warranty disclosures where applicable.
- Clear delivery, return, refund, cancellation and dispute terms before purchase.
- Customer-visible order timeline and evidence-based support escalation.
- Fraud reporting, moderation, appeal and account-security controls.
- Do not let sellers purchase or manipulate reviews; detect suspicious review patterns with human appeal.

### D. Unified shopping and fulfilment
- One accurate inventory and order source across website, seller tools, approved social channels and future POS.
- Real-time or clearly timestamped stock availability; reserve stock transactionally at checkout.
- Store pickup, collection points and delivery choices where operationally supported.
- Transparent per-seller delivery fees and delivery estimates before payment.
- Shipment tracking, courier identity/assignment, delivery proof, exception handling and return pickup.
- Delivery fee, courier payable, seller proceeds, refunds and ETG income must remain separately accounted for.
- Do not promise delivery coverage or speed without active partner/provider evidence.

### E. Flexible local and cross-border commerce
- Uganda-first mobile money and card options, then country-specific payment methods after provider onboarding.
- Clear currency display, exchange-rate source/time, conversion and final charged currency.
- Cross-border shipping quotes, duties/tax estimates and restrictions only where reliable provider or customs data is available.
- Localised addresses, phone formats, language, time zones, terms and customer support.
- Seller export readiness guidance, trade documentation checklist and verified logistics partners.
- No stored-value wallet, lending or BNPL until legal, regulatory, provider and risk approvals.

### F. Circular and sustainable commerce
- Second-hand and refurbished categories with mandatory condition grading and accurate photos.
- Repair/service listings and optional verified repair partners.
- Buy-back, trade-in, recycling and resale programmes only with approved operators and clear pricing.
- Track item condition and chain of custody where appropriate; never label a product sustainable without evidence.

## 4. ETG group capabilities that support adoption

- **ETG One / Service Hub:** coherent product discovery and direct access to independent workspaces; preserve separate Enock Shopping login and account arrangements.
- **ETG AI Assistant:** transparent assistant for support, learning and business tasks; product-aware only with authorised context and user consent.
- **ETG Business Manager:** lightweight POS, inventory, invoices, customer records, expenses, branch stock and analytics for small merchants.
- **ETG Connect:** opt-in customer support and business messaging with anti-spam, consent, reporting and human escalation.
- **ETG Academy:** practical digital commerce, seller, safety and business courses with honest certificate status.
- **ETG Careers / ETG Earn:** verified opportunities, clear fees/eligibility and scam reporting; no guaranteed income claims.
- **ETG Trust & Protection:** identity and seller verification, account protection, fraud reporting, dispute handling and transparent privacy controls.
- **ETG Global Trade and Logistics:** verified partner directories, country-specific shipping and trade workflows only after local compliance and service coverage are proven.
- **ETG Media:** editorial, educational and product demonstration content with moderation, rights management and clear commercial disclosures.

## 5. Product discovery and marketing readiness

- Search-engine-friendly product pages with structured, accurate product attributes, merchant details, stock freshness, shipping/return policy and canonical URLs.
- Machine-readable product feeds/APIs for approved discovery partners and future shopping agents; access scopes, rate limits, merchant opt-out and data freshness are required.
- Social sharing cards and trackable campaign/referral links that respect consent and privacy.
- Content studio for approved product videos, tutorials, live events and merchant education.
- Marketing analytics measure qualified visits, product views, add-to-cart, checkout completion, repeat purchases, refunds and customer satisfaction; avoid invasive tracking.
- Marketing must never advertise planned features as live. Every campaign requires product-owner evidence and Group Owner approval under the existing marketing strategy.

## 6. Priority and delivery sequence

### Priority 0 — Must work before public growth
1. Finish safe database/release foundations and exact-commit CI.
2. Complete product catalogue, stock correctness, checkout and order lifecycle.
3. Complete central payment verification, refunds, buyer protection, customer support and Finance reconciliation.
4. Complete seller onboarding, seller operations, transparent commissions and evidenced settlement.
5. Complete delivery quote UI and routing-provider configuration; test all delivery-fee and courier-cost accounting.
6. Verify low-cost Android, low-bandwidth, accessibility and mobile usability.

### Priority 1 — Uganda growth features
1. Better search, filters, sorting, product comparison and saved items.
2. Verified-purchase reviews, Q&A, seller storefronts and buyer protection visibility.
3. Seller Business Manager starter tools: stock, orders, receipts and sales summaries.
4. Social sharing, referral/affiliate attribution and product video demonstrations.
5. Customer support, order notifications, returns and delivery tracking.
6. AI-assisted discovery in read-only/recommendation mode, with explicit human-confirmed checkout.

### Priority 2 — Regional differentiation
1. Live shopping and creator storefronts after moderation and fulfilment are ready.
2. Multi-country payment methods, currency and localised checkout.
3. Cross-border shipping, customs guidance and seller export tools.
4. Pickup/collection networks and partner integrations.
5. Second-hand, refurbished, repair and buy-back categories with condition and partner controls.

### Priority 3 — Advanced/global capabilities
1. Shopping-agent APIs and interoperable product feeds.
2. Permissioned agent-assisted cart operations with customer confirmation at checkout.
3. Verified international merchant and logistics network.
4. Advanced personalisation with consent, privacy controls and measurable benefit.
5. AR/3D product previews only for categories where accurate assets and device performance justify the cost.

## 7. Required acceptance and safety gates

Every feature needs:
- A defined customer/merchant problem, owner, target market and measurable success criteria.
- Mobile-first UI, low-bandwidth behavior, accessibility, localisation and error/empty/offline states.
- Server-side authorization, rate limits, abuse prevention, audit and privacy/data-retention rules.
- Tests for normal, invalid, adversarial, cross-user, concurrency, refund and failure cases as relevant.
- Accurate source-of-truth data; no fake stock, prices, delivery times, ratings, AI claims or metrics.
- Clear human support, complaint and appeal path.
- Updated docs, migration/rollback plan and exact-commit CI.
- Status recorded as Planned, In development, Implemented, Tested, Live or External dependency.

## 8. Explicit safeguards

- Keep ETG and Enock Shopping login arrangements unchanged unless a separately approved identity project is undertaken.
- AI may explain, compare, draft and recommend; it cannot independently buy, pay, change payout destinations, approve refunds, approve sellers, make credit decisions or make other high-impact decisions.
- Customers must see and confirm seller, item, quantity, delivery address, fees, total, payment method and terms before order placement.
- Payment success requires authenticated provider evidence; a prompt or screenshot alone is not proof.
- Seller, courier and payroll liabilities remain separate; no automatic transfer without provider sandbox, callback verification, reconciliation and Group Owner approval.
- No sale of personal data, fake engagement, dark patterns, misleading advertising or hidden fees.
- No production deployment, database migration, payment activation, external publishing or paid marketing without explicit approval.

## 9. Success measures

Measure successful searches, product-detail engagement, add-to-cart, completed and repeat orders, checkout abandonment reasons, stock accuracy, delivery reliability, refund/dispute resolution time, verified-review quality, seller retention and net earnings, customer satisfaction, support response time, page speed on low-end Android, low-data completion, fraud losses and payment reconciliation accuracy. Establish numeric targets only after baseline pilot data exists.
