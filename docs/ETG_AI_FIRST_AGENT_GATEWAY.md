# ETG AI-first platform and Agent Gateway

**Status: first read-only gateway slice implemented; provider-backed orchestration and write actions are not enabled.**

## Objective

Prepare ETG and Enock Shopping for a future in which customers use AI assistants to discover products and services, while the underlying ETG products remain independently usable through their existing workspaces and login arrangements.

The architecture is API-first and AI-compatible, not AI-only. Ordinary websites, Android devices, low-bandwidth access and human support remain first-class channels.

## First implementation slice

The ai_assistant.agent_gateway module exposes a deliberately small capability registry:

- marketplace.catalogue.search — searches active public catalogue entries from ETG-owned listings and verified sellers.
- GET /ai/api/agent/capabilities/ — authenticated capability discovery.
- POST /ai/api/agent/invoke/ — authenticated invocation of the allowlisted read-only catalogue search.

The first gateway returns public product name, description, category, price, currency, seller display name and an in-stock boolean. Requests now receive an `X-ETG-Request-ID` correlation header and create a minimal audit record containing actor, action, outcome, HTTP status, result count and timestamp. Search text is not copied into the audit record. The audit model rejects normal application-level updates and deletes, and Django admin exposes it read-only; privileged database access or bulk SQL can still bypass model guards. The ETG Service Hub now exposes the limited AI Assistant workspace at `/ai/` without changing existing login arrangements. It does not expose customer records, seller-private records, contact details, exact inventory counts, payment credentials or internal finance information.

## Explicitly not enabled

- Creating or submitting orders.
- Charging customers or moving money.
- Changing payout destinations or account details.
- Approving refunds, seller applications, staff decisions, loans or other high-impact decisions.
- Sending conversation data to an external AI provider through this gateway.
- Arbitrary URL fetching, arbitrary function execution, user-supplied code or unrestricted tool selection.

The AI assistant's external provider still requires a separately configured HTTPS host allowlist, environment-held credentials and each user's explicit, revocable consent. No provider credential is stored in source code.

## Architecture direction

1. **Experience layer:** ETG website, Enock Shopping, Android/PWA, text, voice and future device interfaces.
2. **AI layer:** ETG AI Assistant for intent understanding, response generation, tool selection and human handoff.
3. **Agent Gateway:** authenticated capability discovery, strict schemas, allowlists, per-user authorization, rate limits, audit, idempotency and confirmation gates.
4. **Product APIs:** Enock Shopping, Finance, Logistics, Business OS, Academy, Careers, Connect and future services. Each product remains authoritative for its own business rules and permissions.
5. **Shared platform:** identity, consent, audit, privacy, observability, localization, support and integration contracts.

## Required next stages

- Add shared-cache per-user and per-capability rate limits with concurrency-safe enforcement; the first audit/correlation foundation is now implemented.
- Add service-level authorization checks and object-level ownership checks to every capability.
- Add structured catalogue filters, pagination and product-detail links.
- Add cart drafting as a non-purchasing action; customer must review and confirm all order details.
- Add delivery estimate capabilities only when routing provider and quote freshness are verified.
- Add order status and customer-owned support lookup with strict ownership checks.
- Add staff-only Business OS capabilities using existing ETG division permissions and data minimisation.
- Add external AI provider adapters only after provider selection, secret configuration, consent UX and security review.
- Add human approval workflows for all consequential finance, account, employment, seller and refund actions.
- Add contract tests, abuse tests, concurrency tests, accessibility and low-end Android/network testing.

## Release gates

- Automated tests pass on the exact commit.
- API schemas and permissions are documented.
- Rate limiting, audit, monitoring and abuse controls are verified.
- Privacy and threat review completed.
- Customer confirmation and human approval gates tested.
- No production deployment, production migration, provider activation or real-money action without explicit Group Owner approval.

## Operating principle

AI may explain, search, compare, summarise and prepare drafts. It must not claim to have performed an action unless the underlying product API confirms success. It must never independently spend money, release funds, change security settings or make high-impact decisions.
