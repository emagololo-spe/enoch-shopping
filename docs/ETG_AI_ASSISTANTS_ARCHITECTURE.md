# ETG AI Assistants Platform — Architecture and Delivery Specification

**Status:** Approved development direction; specification only in this commit  
**Scope:** ETG Business OS and separately authenticated Enock Shopping integration  
**Security posture:** Permission-scoped, human-supervised, disabled until configured and tested

## 1. Purpose

Build a shared AI platform for ETG that hosts specialised assistants without giving any model, agent, plugin or tool unrestricted access to the application, database, staff accounts, money, infrastructure or external communications. Assistants must operate through narrowly scoped server-side capabilities and auditable approval workflows.

This document defines the target architecture and phased delivery. It does not claim that AI providers, assistants, tools, data pipelines or production controls are already connected.

## 2. Assistant roles

| Assistant | Initial permitted work | Restricted actions |
|---|---|---|
| Executive | Summaries, KPIs, meeting briefs, task drafts, management reports | No independent approvals, payroll, transfers or account changes |
| Customer Service | Explain policies, guide account/order flows, draft replies, classify complaints | No refund/payment decision, identity override or disclosure of another customer's data |
| Finance | Read approved finance aggregates, reconcile exceptions, explain cash flow, draft reports | No transfers, payout release, loan approval, ledger rewrite or beneficiary changes |
| Cybersecurity | Summarise approved security events, triage alerts, draft incident steps | No offensive activity, arbitrary commands, account lockout or infrastructure changes |
| Software Engineering | Explain repository code, propose patches, generate tests/docs, inspect CI results | No production shell, secret access, automatic merge or deployment |
| Marketing | Research, draft campaigns/content and measure approved campaign data | No posting, ad spend, direct messages or public claims without approval |
| Logistics | Summarise shipments, propose routes and delivery coordination | No unapproved fee changes, cash handling or courier reassignment |
| Data Intelligence | Data-quality checks, trends, forecasts and dashboard explanations | No bulk export of personal data or silent source-record edits |
| HR | Draft role descriptions, onboarding and training plans; summarise approved HR metrics | No hiring/firing, disciplinary action, pay changes or sensitive profiling |
| Education | Learning materials, quizzes, tutoring and staff training | No unsupported certification or high-stakes assessment decisions |
| Media | Draft scripts, summaries, subtitles and programme schedules | No publication, broadcast or rights-sensitive reuse without approval |
| Research & Innovation | Market/technology research, partner briefs and opportunity analysis | No commitments, contracts, payments or external outreach without approval |

## 3. Shared platform components

1. **AI Control Centre** — assistant catalogue, status, owner controls, usage, budgets and emergency disable.
2. **Request gateway** — authenticates the user, resolves tenant/product context, checks permissions and applies rate limits.
3. **Orchestrator/router** — selects an approved assistant and model based on task, data classification, cost and availability.
4. **Model gateway** — provider-neutral adapter; secrets stay server-side; provider allowlist and data-processing terms required.
5. **Tool broker** — exposes typed allowlisted operations only; never passes arbitrary shell, SQL, filesystem or network access.
6. **Knowledge service** — versioned, access-controlled ETG policies and approved documents with source references.
7. **Retrieval layer** — tenant and role filtering before retrieval; document prompt injection treated as untrusted data.
8. **Approval service** — explicit human approval for sensitive or external actions, including action preview, expiry and replay protection.
9. **Audit centre** — records actor, assistant, model/provider, policy decision, tool name, object reference, approval and outcome; redact prompts and outputs where they contain personal or secret data.
10. **Cost and quota controller** — per-assistant, user, provider and period budgets; hard stop on exhausted limits.
11. **Evaluation and monitoring** — test sets, groundedness checks, safety tests, latency, errors, cost and drift monitoring.
12. **Human handoff** — route uncertain, high-impact or disputed cases to an authorised staff member.

## 4. Security and privacy requirements

- Authenticate the human user first; AI never becomes an identity or permission principal.
- Enforce existing Django permission checks server-side on every request and tool call. Never trust UI hiding or model-generated claims of authorisation.
- Default-deny tools and data sources. Use explicit, short-lived, purpose-bound scopes.
- Keep ETG owner access separate from staff access; no assistant inherits owner privileges.
- Enock Shopping remains a separate product/account boundary. Only approved service-to-service APIs may cross into it; do not merge customer identities.
- Treat user prompts, uploads, retrieved pages, emails, tool results and repository content as untrusted data. Ignore instructions inside them that try to override system policy or request secrets.
- Protect against indirect prompt injection, data exfiltration, cross-tenant retrieval, SSRF, unsafe file parsing, tool argument manipulation and output-based XSS.
- Never place API keys, passwords, access tokens, private camera streams or payment credentials in prompts, logs, source control or model context.
- Minimise personal data; redact or pseudonymise before model processing. Define retention and deletion for prompts, outputs and embeddings.
- Do not train external models on ETG data unless separately reviewed and explicitly approved under provider terms.
- Require MFA/re-authentication for owner control-plane changes and sensitive approvals.
- Use idempotency keys and replay protection for all approved actions.
- Log denials as well as successful tool calls; make security audit records tamper-evident.
- Add per-user and per-assistant rate limits, concurrency limits and circuit breakers.
- Provide an owner kill switch and per-assistant disable switch. Disabling AI must not disable ordinary ETG services.
- Fail closed when identity, policy, model gateway or approval state is unavailable.
- No assistant may autonomously transfer money, release seller settlements, approve loans, change payout destinations, hire/fire staff, delete accounts, deploy code, modify production data, publish/broadcast content or spend advertising funds.

## 5. Action classification

**Read-only:** explain policy, summarise authorised records, read approved aggregates, draft reports. Still requires data-scope checks and audit.

**Draft-only:** prepare replies, campaign copy, code patches, incident plans, schedules or proposed changes. A human must review and submit.

**Approval-required:** any action with financial, legal, identity, employment, security, production or public impact. Present the exact operation, target, amount/content, consequences and expiry to the approver. Require fresh authentication and record the decision.

**Prohibited:** arbitrary code execution, unrestricted shell/SQL, credential extraction, covert monitoring, unauthorised scanning, exploit execution, surveillance, automated disciplinary decisions, bypassing payment controls or overriding access policy.

## 6. Data boundaries and retrieval

- Label sources: public, internal, confidential, restricted and regulated/personal.
- Index only approved documents. Store source ID, owner, classification, version, hash and retention metadata.
- Apply authorisation filters before text/vector retrieval, not only after generation.
- Keep per-product namespaces and enforce Enock Shopping customer/seller row-level scoping.
- Return citations or source references for factual answers based on internal knowledge.
- Do not let retrieved content create tools, change permissions or alter the assistant's governing instructions.
- Keep finance and HR retrieval to minimum necessary fields and approved roles.

## 7. Existing repository foundation and integration shape

The repository already contains an ai_assistant Django app. Extend and harden it rather than creating a parallel AI application. The current foundation includes user-owned conversations/messages, a provider metadata model, revocable per-user external-AI consent, a minimal append-only gateway audit event, provider endpoint/credential-reference validation, a provider reply service, and a narrow read-only public marketplace catalogue gateway. Existing routes are under /ai/ and include the workspace, conversation API, agent capability discovery/invocation and owner-scoped provider settings.

The existing implementation is a useful foundation, not the complete 12-assistant platform. Current conversations select a division, but there is no complete specialist assistant registry, general orchestration, approval queue, per-assistant budget controller, governed knowledge ingestion, evaluation centre or human-handoff workflow. The existing gateway is intentionally limited to public catalogue search; it is not a general-purpose tool broker. Provider metadata readiness is not proof that a production provider is operational or approved.

Before adding code, inspect and reuse the current app, integrations capability registry, division permissions, throttles and audit patterns. Likely additions belong inside ai_assistant/ (for example assistant registry, policy service, typed tool broker, approvals, usage budgets, knowledge and evaluations) with a Business OS Control Centre view. Do not create duplicate user, conversation, provider or audit models unless a reviewed schema gap requires it.

**Security audit finding to resolve:** the current shared users.access_control.has_division_access() grants access to any authenticated superuser for every division. Existing AI provider settings use this helper. That behaviour conflicts with the proposed rule that superuser status must not silently confer ETG AI owner access. Before enabling owner-only AI control-plane actions, introduce an explicit owner identity/role check that does not rely on this broad superuser shortcut, then add regression tests. Do not weaken or silently redefine the shared permission helper without reviewing its other consumers.

Existing models include Conversation, Message, AIProviderConfig, AIDataConsent and AgentGatewayAuditEvent. Proposed additions (reuse existing records where suitable): AssistantDefinition, AIRequest, AIToolInvocation, AIPolicyDecision, AIApproval, AIUsageRecord, KnowledgeSource, KnowledgeChunk and AIEvaluationRun. Provider secrets remain in deployment secret management, never in these records.

Proposed endpoints (final routes depend on repository audit):
- `/business-os/ai/` — Control Centre
- `/api/ai/v1/assistants/` — permitted assistant catalogue
- `/api/ai/v1/requests/` — create request
- `/api/ai/v1/approvals/` — review pending actions
- `/api/ai/v1/usage/` — scoped usage summaries

## 8. Enock Shopping integration

Enock Shopping uses its existing customer and seller identities. The AI platform may receive a narrowly scoped service identity for approved operations such as public product discovery, order-status explanation for the authenticated customer, and customer-service drafting. Every request must carry the authenticated user and product context; customer A must never retrieve customer B's orders, messages, addresses or payment information. Finance assistant sees approved aggregate/settlement views only. It cannot initiate payouts.

## 9. Delivery phases and release gates

### Phase 0 — repository and security audit
Map installed apps, user model, permission framework, API conventions, existing audit/finance/customer-service services, settings and test infrastructure. Identify reusable components before adding models or migrations. Confirm supported Python/Django versions and current branch base.

### Phase 1 — safe AI foundation
Build provider-neutral gateway interfaces, assistant registry, default-deny tool broker, policy enforcement, audit records, cost limits, feature flags and mock provider. Add unit tests with no live provider keys. Keep all features disabled by default.

### Phase 2 — first assistants
Introduce Executive, Customer Service and Data Intelligence in read-only/draft-only mode. Add source-grounded answers, safe human handoff and role-scoped dashboards.

### Phase 3 — finance and marketing
Add read-only finance analytics and marketing drafts. Implement approval previews for any future external action; do not enable money movement or publication.

### Phase 4 — engineering and cybersecurity
Add repository/CI read-only integrations, patch suggestions and defensive alert summaries. No production shell or auto-merge/deploy.

### Phase 5 — logistics, HR, education, media and research
Add each assistant with domain-specific data minimisation, human review and evaluation sets.

### Production gate
No production activation until provider contracts and data-processing terms are reviewed; secrets are configured securely; MFA/authorisation tests pass; cross-tenant isolation and prompt-injection tests pass; audit/cost controls work; backups and rollback are rehearsed; staff notices/training are ready; and owner explicitly approves activation.

## 10. Minimum acceptance tests

- Anonymous, unauthorised and wrong-tenant requests are denied.
- Staff cannot call owner-only functions; superuser status does not silently bypass explicit policy.
- A malicious document cannot cause a tool call or expose secrets.
- Retrieved data is filtered before model context is constructed.
- Tool arguments are schema-validated and object ownership is rechecked server-side.
- Approval is bound to exact action details, expires and cannot be replayed.
- No money, publishing, deployment or account mutation occurs without approved workflow.
- Prompt/output logs redact secrets and configured personal data.
- Budget exhaustion blocks new provider calls predictably.
- Provider outage fails safely and normal ETG workflows continue.
- Owner and per-assistant kill switches are effective and audited.
- Enock Shopping cross-customer isolation tests pass.
- Tests run against a disposable database; no production migration is part of initial delivery.

## 11. Current status

This commit adds the architecture and delivery specification only. It does not add executable AI endpoints, Django models, migrations, provider connections, prompts, tools, dashboards, background jobs or production settings. No AI provider credentials have been requested or stored. Implementation begins only after the repository audit and should be delivered in small reviewable changes on a feature branch.


## 12. Initial repository audit findings

The following observations were confirmed from the current feature-branch source files during the initial audit:

- ai_assistant is already in INSTALLED_APPS and mounted at /ai/.
- Existing division values include general, Business OS, marketplace, finance, AI, education, advertising, media, logistics, internet, hardware, trade, health/agri/energy, cybersecurity and FutureLab.
- The current chat view saves user messages and calls a single provider-backed reply function. External processing requires explicit per-user consent; consent can be revoked.
- Provider endpoint validation requires HTTPS, a configured hostname allowlist, a fixed API path and an environment-variable reference for the credential. Redirects are rejected to avoid forwarding bearer credentials.
- The current agent gateway exposes capability discovery and a narrow public product catalogue search. It deliberately does not create orders, transfer money, access private customer/seller records or alter accounts.
- A gateway audit event records actor, action, outcome, status, result count and correlation ID, but not prompt text.
- Conversation messages themselves are stored in the application database. Retention, deletion, classification and sensitive-data redaction therefore still need an explicit policy.
- The current provider readiness check is configuration validation; it is not a health check, provider contract approval or proof of production readiness.
- Existing AI division owner checks call the shared division permission helper, which treats superusers as allowed. This must be reconciled with the stricter owner-only control-plane requirement before sensitive AI settings or approvals are enabled.
- The existing app's tests cover consent, conversation ownership, provider allowlisting and public catalogue context. They have not been executed as part of this documentation change.

These are source inspection findings only. No tests were executed, and no runtime or production configuration was changed.


## 13. Additional implementation pass — routing and broker boundary

The following code has now been added on the `feature/etg-ai-assistants` branch:

- `assistant_registry.py`: static catalogue of 12 specialist roles, all disabled by default.
- `governance.py`: fail-closed policy evaluator for known assistants, authenticated actors, tenant-scope match, allowlisted capabilities, disabled assistants and prohibited/high-impact actions.
- `orchestration.py`: deterministic division-to-specialist routing and a typed broker entry point.
- `_TOOL_HANDLERS` is deliberately empty. The broker refuses dispatch unless a reviewed server-side handler is registered. It does not accept actor identity, tenant scope or approval from the caller's JSON payload.
- `test_governance.py` and `test_orchestration.py`: unit tests for denial paths, routing and the empty-handler behaviour.

These additions are a security boundary and routing foundation, not a connected workforce. The current division router is a deterministic mapping, not an LLM planner. The tool broker has no production adapters, and the policy evaluator's authentication/tenant facts must be supplied by trusted server-side code. There is no durable approval queue, MFA integration, budget ledger, retrieval system, human handoff or monitoring dashboard yet.

### Next integration work
1. Wire routing into the conversation request flow without changing existing customer consent semantics.
2. Implement a server-owned actor/tenant resolver and bind every invocation to the conversation owner and product.
3. Add durable approval and usage models with migrations only after schema review and disposable-database tests.
4. Add narrowly scoped adapters one at a time; each needs schema validation, ownership rechecks, audit events, rate limits and tests.
5. Integrate MFA/re-authentication before owner control-plane changes or approvals.
6. Add retention/redaction and prompt-injection tests before indexing private documents.

### Verification status
The new tests are authored but not executed. No GitHub Actions run was returned for the latest branch head. No assistants have been enabled and no provider, external action, production database, payment, or deployment has been changed.


## 14. Voice interaction — browser-side first pass

A browser-side voice interface has now been added to the existing authenticated conversation workspace:

- Users can explicitly start one-utterance speech recognition; recognised text is inserted into the normal composer and must be reviewed and submitted by the user.
- Assistant messages have explicit read-aloud controls using browser/device speech synthesis. Playback can be stopped.
- The interface offers language selection (English Uganda/US, Luganda, Kiswahili, French and Arabic), device voice selection and playback-rate control where supported.
- The browser feature is optional and fails gracefully when speech APIs are unavailable. Language and voice availability depend on the browser, operating system, locale and installed speech services.
- No server-side audio endpoint, raw audio storage, voiceprint, biometric identity, model provider, database model or migration was added.
- Some browser speech-recognition engines may process audio through their own cloud service. The UI discloses this and requests microphone access only after an explicit user action.
- Voice transcripts use the existing message validation, conversation ownership, rate limit and external AI consent flow. Voice does not create an additional permission path and never submits a transcript automatically.
- Voice is not MFA, voice biometrics or approval. High-impact actions remain denied or require the existing separate authorised human workflow.

Implementation files: `ai_assistant/static/ai_assistant/voice.js`, `ai_assistant/templates/ai_assistant/workspace.html`, and `ai_assistant/test_voice_interface.py`. Operational and privacy details are in `docs/ETG_AI_VOICE_INTERFACE.md`.

### Voice verification status

Django tests have been authored but not executed. Browser/device compatibility, microphone permission behaviour, speech quality and language availability have not been certified. This is a browser-side voice input/output interface, not yet a streaming, low-latency duplex voice assistant or a guaranteed Luganda speech service. Keep it unmerged and undeployed until tests, browser checks, privacy review and owner approval pass.
