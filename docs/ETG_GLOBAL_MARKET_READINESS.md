# ETG Global Market Readiness Standard

## Purpose
ENOCK TECHNOLOGIES GROUP is designed for a Uganda-first launch with controlled expansion across Africa and other regions. This standard defines the minimum operational gates for enabling each country. A country appearing in a list, dashboard, or roadmap is not proof that ETG operates there.

## Market lifecycle
1. Planned — research and discovery only. No sales or service availability claims.
2. Pilot — restricted, approved pilot with named owners, limited users and documented risk acceptance.
3. Live — launch gates verified, local customer support available, and operational providers configured.
4. Suspended — new market activity paused while existing customer obligations, refunds, records and support are handled.

A market cannot be marked live unless legal, privacy, tax, payments and customer-support gates are verified, logistics is verified or explicitly not applicable, and public terms/privacy notices plus support contact details are configured.

## Country-by-country launch checklist

### Legal and company operations
- Confirm entity/branch/merchant-of-record structure and local right to trade.
- Identify licences, registrations, consumer-protection obligations and sector-specific rules.
- Review marketplace seller terms, buyer terms, returns, warranties, dispute handling and advertising rules.
- Confirm sanctions, restricted-party and prohibited-goods screening requirements.
- Obtain qualified local legal review; record reviewer, date, scope and evidence.

### Privacy and data governance
- Map personal data collected, purpose, lawful basis, retention and sharing.
- Publish local privacy notice and cookie/marketing preferences where applicable.
- Implement access, correction, export and deletion request workflows subject to lawful retention.
- Review cross-border transfers, processors, hosting region, data residency and breach notification.
- Minimise sensitive data; encrypt data in transit and at rest; apply least privilege and audit access.

### Tax, accounting and invoicing
- Confirm VAT/GST/sales tax, withholding, customs duties and invoice requirements with local experts.
- Store tax rules with effective dates and jurisdiction scope; never use one global tax percentage.
- Preserve order-time tax snapshots and the source of each calculation.
- Keep each currency ledger separate; never add different currencies as if they were one.
- Define exchange-rate source, timestamp, expiry, rounding and reconciliation policy.
- Confirm accounting standards, fiscal year, statutory books and record retention.

### Payments and financial risk
- Validate provider availability, merchant onboarding, settlement currencies, fees, chargebacks and refund support.
- Use signed webhooks, replay protection, idempotency and provider-side reconciliation.
- Separate authorisation, capture, settlement, refund, reversal and payout states.
- Do not hold customer funds, offer lending, issue stored value or execute cross-border remittances without required licences and provider approvals.
- Never advertise a payment method until credentials, sandbox tests, production approval and reconciliation have passed.

### Logistics, customs and returns
- Confirm carrier coverage, service levels, tracking events, delivery proof, insurance and lost parcel process.
- Configure country-specific address formats, postal codes, phone formats and delivery zones.
- Model customs declarations, HS codes, origin, duties and importer/exporter responsibilities.
- Publish delivery estimates, prohibited items, return addresses and cross-border return costs.
- Use fulfilment partners only after due diligence and written agreements.

### Product localisation and accessibility
- Configure country, currency, language, timezone, number/date formats and local address/phone rules.
- Support translated journeys, accessible UI, right-to-left layouts where needed, and local support hours.
- Use locale-aware search, product units, size conventions and content moderation.
- Do not infer a customer's legal country from language or IP alone; allow explicit address and account preferences.

### Security, reliability and operations
- MFA for privileged accounts, least-privilege roles, secure account recovery and session revocation.
- Central secrets management; no keys in Git, frontend bundles or logs.
- Backups with restore drills, monitoring, alerting, incident response and disaster recovery objectives.
- Rate limits, abuse/fraud monitoring, dependency scanning, vulnerability response and secure SDLC.
- Separate development, staging and production credentials and data.
- Test load, payment failures, provider outages, duplicate webhooks, refunds and rollback before launch.

### People, support and partner readiness
- Name accountable country owner, support escalation, finance reviewer and security contact.
- Verify provider/partner identity, licences, service levels, data-processing terms and termination clauses.
- Train support staff on local consumer rights, fraud, complaints and language needs.
- Record signed agreements and review dates; never imply a partnership before signature.

## Technical capabilities to implement
- Country market registry and launch gates (planned/pilot/live/suspended).
- ISO country/currency/language/timezone reference data with controlled administration.
- Currency rate provenance, validity windows and reconciliation; display rates as indicative unless contractually guaranteed.
- Jurisdiction-specific tax rules with effective dates and order-time snapshots.
- Provider adapters for payments and logistics, each independently enabled by country.
- Localised catalogue, checkout, addresses, notifications, invoices, returns and support.
- Consent and privacy request records, data retention and cross-border processing register.
- Partner due diligence, agreements, provider status and operational health.
- Country dashboards based on verified transactions, never sample or placeholder numbers.

## Current implementation status
- Existing Country and CurrencyRate records remain the initial reference models.
- Added CountryMarketProfile as a staff-only country readiness registry with launch gates.
- A profile defaults to Planned. It does not activate a country, payment rail or carrier.
- Currency conversion rejects malformed, zero, negative and non-finite amounts. Rates remain manually configured and are not a live FX feed.
- Country tax, legal, privacy, payments and logistics values require evidence and local review; the application does not provide legal or tax advice.
- Production providers, country-specific rules, real FX feeds, data residency and regulatory approvals remain unconnected until verified.

## Release rule
A country can be enabled only after the evidence-backed checklist is approved by ETG's authorised business, legal, finance, security and operations owners. Keep the launch limited to products and services actually approved in that country.