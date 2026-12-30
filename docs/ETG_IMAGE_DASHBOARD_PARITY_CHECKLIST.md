# ETG Master Dashboard Image-to-Product Checklist

**Reference:** user-provided ETG Global Dashboard image shared 2026-12-25.  
**Rule:** This image is the visual and feature acceptance reference. Do not silently omit visible elements. Update this checklist as implementation changes.  
**Status meanings:** `Implemented` = working and verified in this repository; `Partial` = a related route/component exists but the pictured experience is incomplete; `Planned` = not yet implemented; `External dependency` = requires a provider, credentials, content rights, or live integration before it can honestly be marked live.

This checklist describes the target product, not a claim that every pictured capability is currently live.

## 1. Global shell and identity
| Customer identity verification | Automatic QR credential, email/SMS OTP, revocation, scanner permissions and audit trail | Partial (shared ETG/Enock Shopping customer account and QR, marketplace Security Centre links, QR download/revocation, shipment-bound collection/delivery OTP, staff scanner, audit history and delivery-purpose completion gate with separate delivery proof implemented; verified-seller access, provider readiness and CI confirmation remain pending) |


| Reference element | Required behaviour | Status |
|---|---|---|
| ETG globe/logo and wordmark | Consistent ETG identity in header and responsive navigation | Partial |
| Company name and tagline | “ELEVATE TECHNOLOGIES GROUP (ETG)” and “Building Technology. Connecting Africa. Empowering the World.” | Partial |
| Global search | Search across services/divisions, with useful results and permissions | Partial (active marketplace products, verified stores and active ETG divisions are searchable; private-workspace search and wider ETG service discovery pending) |
| Notification bell and unread badge | Authenticated notification centre and accurate unread count | Partial (authenticated unread count badge and accessible label; notification preferences and full centre workflow pending) |
| Messages icon and unread badge | Secure buyer/seller messaging workspace and unread count | Partial (user-scoped incoming unread count badge and accessible label; realtime delivery and broader platform inbox pending) |
| User avatar/profile menu | Account identity, profile, account actions and session-safe access | Partial |
| Premium Partner / membership label | Real membership tier and benefits, not a decorative claim | Planned |
| Responsive desktop/mobile shell | Usable navigation and content at phone, tablet and desktop sizes | Partial |

## 2. Sidebar navigation — every pictured entry

| Reference entry | Required destination/capability | Status |
|---|---|---|
| Dashboard | ETG global home | Implemented (base dashboard) |
| Marketplace | Buy, sell, discover products and verified sellers | Partial (marketplace core exists) |
| Business OS | Business operations, sellers, finance and administration | Partial (several staff/seller workspaces exist) |
| Global TV & Radio (LIVE) | Licensed/live channels, schedules, player and availability state | External dependency |
| Live Streaming | Creator broadcasts, stream scheduling, moderation and playback | Planned |
| Education | Courses, learning progress, certification and instructor tools | Planned |
| Services | Discover/book ETG and partner services | Planned |
| International Trade | Import/export discovery, compliance and trade workflows | Partial (public moderated opportunity directory, import/export/distribution/investment records, enquiry intake and staff review implemented; supplier/buyer verification, compliance, customs, contracts and logistics integrations pending) |
| ETG Global Connect | Integration directory, OAuth connections, connection health and permissions | Partial (directory concept; providers not all connected) |
| AI Assistant | Permission-aware assistant with useful actions and transparent availability | Partial (owner-scoped conversation workspace, 14 division scopes, rate limits, consent-gated external provider adapter and public catalogue retrieval; provider readiness now appears dynamically on dashboard; business actions and broader permission-aware private-data retrieval remain disabled) |
| Finance & Payments | Wallet, payments, commissions, payouts, reconciliation and statements | Partial (payment/commission/payout foundations exist) |
| Orders & Delivery | Customer orders, order status and tracking | Partial (orders and tracking foundations exist) |
| Messages | Buyer/seller and platform messaging, unread counts | Partial (messaging workspace exists) |
| Notifications | Notification centre, unread count and preferences | Partial |
| Settings | Profile, security, privacy, language, region and preferences | Partial |
| Help & Support | Help centre, contact, tickets and escalation | Partial (authenticated customer tickets, private ticket history, staff queue/replies, status workflow and audit log implemented; escalation/SLA and provider notifications pending) |
| Join ETG Premium | Membership plans, benefits, checkout and cancellation controls | Planned |

## 3. KPI cards at the top

| Reference card | Required behaviour | Status |
|---|---|---|
| Total Sales | Correct authorised sales aggregate, currency-aware and time-filtered | Partial (paid-order totals are currency-separated and shown only to finance-authorised staff; current-month growth vs previous month is calculated only when a prior baseline exists; date range selector still pending) |
| Total Customers | Distinct customer count with privacy-safe aggregation | Partial (distinct customers with paid orders; monthly customer-count change shown only with prior-month baseline) |
| Active Partners | Verified/active partner count with clear definition | Partial (counts active registered delivery organisations; broader ETG partner directory still pending) |
| Available Balance + Withdraw | Reconciled withdrawable balance; withdrawal eligibility, confirmation, audit and payout status | Partial (owning verified seller sees canonical currency-separated wallet available balance after confirmed refunds and payout reservations; link to Seller Centre; direct payout form on seller UI and full withdrawal confirmation experience pending) |
| Growth percentages | Computed against a disclosed comparison period; never invented/static | Partial (sales/customer monthly comparison vs previous calendar month; omitted where no prior baseline; broader dashboard time filters pending) |
| ETG Group Overview | Live active-product, paid-customer, total-order, paid-order and verified-seller totals | Partial (database counts are shown only to staff; public dashboard hides internal group KPIs; CI validation pending) |
| Confirmed Sales Revenue | Paid-order revenue grouped by currency; never mix currencies or imply profit/cash balance | Partial (finance-authorised staff only; currency-separated paid-order totals with explicit exclusions; CI validation pending) |
| Primary shortcut row | Direct access to Enock Shopping, Global TV & Radio, ETG Finance, Logistics, Customer Care and Global Connect | Partial (six responsive shortcuts added; TV & Radio remains a directory placeholder pending lawful station feeds; CI validation pending) |
| Date and local time | Accurate user/business timezone and accessible date display | Partial (dashboard shows application timezone's live local date/time; per-user timezone preference pending) |

**Important:** never insert sample monetary values, customer totals, partner counts, growth percentages or balances as if they were real account data. Show empty/loading states until authoritative data exists.

## 4. Hero banner and division tiles

| Reference element | Required behaviour | Status |
|---|---|---|
| “A Global Digital Ecosystem” hero | ETG mission, clear value proposition and accessible CTA | Partial |
| “Shop • Trade • Learn • Watch • Earn • Innovate” | Each promise resolves to a real destination or is labelled planned | Partial |
| Explore ETG Universe CTA | Opens division directory/experience | Partial |
| Global reach / smart solutions / real opportunities / together stronger | Brand statements, accessible layout | Partial |
| ETG Marketplace tile | Buy, sell and trade | Partial (marketplace core exists) |
| ETG Business OS tile | Manage, grow and scale | Partial |
| ETG Education tile | Learn, certify and advance | Planned |
| ETG Services tile | Hire and get services | Planned |
| ETG Media & Entertainment tile | Watch, listen and enjoy | Partial (division placeholder) |
| ETG Global TV & Radio tile | Broadcast and radio | External dependency |
| ETG Music & Video tile | Creator uploads, rights, playback and sharing | Planned |
| ETG Global Connect tile | Link, integrate and share | Partial |
| Partner Network tile | Partner onboarding, collaboration and earnings | Planned |
| ETG Global Trade tile | Import, export and expansion | Planned |
| ETG Logistics & Transport tile | Shipment operations, seller handovers, tracking and supply chain | Partial (dedicated dashboard destination, staff fulfilment/reporting workspace, seller handover and carrier-readiness metrics, customer verification backlog and staff delivery-exception review queue implemented; fleet, live GPS, carrier integrations and broader supply-chain functions remain outstanding) |

## 5. Right-side dashboard panels

| Reference panel | Required behaviour | Status |
|---|---|---|
| Global TV & Radio — LIVE | Channel guide, authorised stream player, live indicator only when actually live | External dependency |
| BBC/CNN/Al Jazeera/DW/France 24 and other station shortcuts | Only use lawful embeds/links and respect territory/content restrictions | External dependency |
| View All TV Stations | Channel directory | Planned |
| Commission Overview | Authenticated user's earned, pending, approved and paid commission, currency-aware | Partial (dashboard now shows only the signed-in verified seller's immutable commission snapshots and provider-confirmed refund reversals, grouped by currency; cash payout status remains in seller centre and is not inferred from ledger eligibility) |
| View Details | Opens commission statement/ledger | Partial |

## 6. Global Connect integration hub

| Reference provider/category | Required behaviour | Status |
|---|---|---|
| LinkedIn, Facebook, Instagram, YouTube, TikTok, X | Secure provider authorisation, scoped permissions, disconnect/revoke | External dependency |
| WhatsApp, Telegram | Supported business messaging integration with consent and provider rules | External dependency |
| Zoom, Microsoft Teams | Meeting authorisation and meeting actions | External dependency |
| Google, Microsoft | Identity/productivity integrations with minimum scopes | External dependency |
| Shopify, WooCommerce, Salesforce | Commerce/CRM sync with explicit field mapping and audit | External dependency |
| PayPal, Stripe | Payment provider setup, webhook/signature verification and reconciliation | Partial (payment foundations exist; provider-specific live status must be verified separately) |
| GitHub | Repository connection with scoped permissions | External dependency |
| More… | Extensible reviewed integration catalogue | Planned |
| Dashboard provider cards | Show listed integration names with coarse status; never expose secret references or claim connected without a healthy verification | Partial (up to 18 listed providers now appear on the dashboard with category and safe connection/health labels; no credentials or internal configuration notes are exposed; automated CI run still pending) |\n| All Connected / connection health | Must reflect actual provider connection state; never a hard-coded success badge | Partial (dashboard Global Connect cards now aggregate listed providers by category and show only service-verified connected counts, setup/disconnected counts and attention states; scheduled health probes and provider adapters remain pending) |
| Manage Your Connections | Consent, scopes, tokens, status, revoke and audit screen | Partial (staff configuration and audit logging exist; user consent/scope lifecycle, token vault and provider verification adapters remain pending) |

## 7. Quick Actions

| Reference action | Required behaviour | Status |
|---|---|---|
| Create Store | Verified seller onboarding/store creation | Partial |
| Post Content | Create/publish content with moderation and rights checks | Planned |
| Start Live | Stream setup and go-live only when streaming service is configured | Planned |
| Join Meeting | Join authorised meeting | External dependency |
| Check Orders | Open user's order list | Partial |
| View Reports | Role-scoped analytics/report centre | Partial (seller and logistics reports foundations exist) |

## 8. ETG AI Assistant panel

| Reference element | Required behaviour | Status |
|---|---|---|
| Online/offline indicator | Reflect actual assistant service health | Partial (dashboard reflects current provider configuration readiness and consent state; no live provider health probe or latency monitor yet) |
| Welcome greeting | Context-aware, safe welcome | Partial (division-aware workspace greeting and safety notice) |
| Find products | Search marketplace with user-authorised context | Partial (public active catalogue retrieval limited to platform-owned and verified-seller listings in General/Marketplace conversations) |
| Business advice | Explain capabilities; avoid fabricated financial/legal certainty | Partial (bounded provider system instructions; no private financial records or guaranteed professional advice) |
| Watch TV | Navigate to lawful TV directory | Planned |
| Learn skills | Navigate to education catalogue | Planned |
| Message input and send | Authenticated, rate-limited, abuse-protected assistant interaction | Partial (owner-scoped messages, 8,000-character cap, 30 user messages/hour; provider reply blocked without current explicit consent and ready configuration) |
| Assistant avatar | Accessible brand artwork | Planned |

## 9. News, vision and conversion panels

| Reference element | Required behaviour | Status |
|---|---|---|
| Latest News & Updates / View All | Editorial feed with dated, attributable content | Partial (staff-authored, dated, category-labelled announcements; dashboard latest-three panel and public feed exclude drafts/future items; scheduled workflow and media attachments pending) |
| ETG expands global partnerships | Only publish verified company announcements | Planned (no partnership announcement is published without verified evidence) |
| Learn with ETG Education | Link to learning catalogue | Partial (education catalogue link exists) |
| Grow Your Business | Link to business tools/onboarding | Partial (dashboard panel links to Seller Centre; broader business onboarding pending) |
| ETG Worldwide Vision | “A smarter, connected and prosperous world” brand panel | Implemented (vision panel now appears on dashboard with Uganda-to-global mission statement) |
| Join ETG Today | Registration/onboarding CTA | Partial (dashboard CTA links to the existing registration route; full guided ETG onboarding remains pending) |

## 10. Footer trust strip

| Reference element | Required behaviour | Status |
|---|---|---|
| Secure & Reliable / Your data is protected | Accurate security claims supported by controls and policies | Partial (trust strip describes existing account controls and role-scoped workspaces without promising absolute security) |
| Global Reach / Local to Worldwide | Localisation, country/currency support and international readiness | Partial (Uganda-first positioning; international rollout remains planned) |
| 24/7 Support / We are here to help | Only promise staffed support if service coverage exists; otherwise state support hours | Partial (support ticket link and honest notice that response hours are not guaranteed; no 24/7 claim) |
| Trusted Partners / Grow together | Verified partner directory and consent-based logos | Partial (provider verification status is disclosed; public verified partner directory and approved logos pending) |
| ETG — Building a Smarter, Connected and Prosperous World | Consistent company tagline | Partial |

## 11. Global acceptance requirements not visible as a single card

- Mobile-first, accessible, responsive layout; keyboard navigation and screen-reader labels.
- Role-based access for customer, seller, staff, partner, creator and administrator.
- Uganda-first localisation (UGX, EAT, local payment/delivery realities), with multi-country currencies, timezones, tax and language support designed for expansion.
- Security: secure sessions, CSRF protection, least-privilege permissions, encrypted secrets, audit logs, rate limits, privacy controls and account recovery.
- Financial correctness: immutable ledger entries, reconciliation, clear pending/available balances, idempotent payouts and provider-verified webhooks.
- Operational reliability: health checks, error states, monitoring, backups, recovery and clear service availability.
- Integration truthfulness: provider tiles must show disconnected, pending setup, connected or error based on real verified state. Never claim a provider, live stream, 24/7 support, GPS feed or AI service is active without evidence.
- Each visible button/link must perform its labelled action; no dead buttons or decorative fake controls.
- Tests for permissions, privacy, ownership, currency handling, empty/loading/error states and responsive navigation.

## 12. Implementation sequence

1. Complete visual/dashboard parity: all navigation, section layout, tile destinations, KPI placeholders with honest empty states, right rail, quick actions, news/vision and footer.
2. Complete core business operations: marketplace, Business OS, orders, finance, logistics, messaging and notifications.
3. Build education, services, media/TV, streaming, music/video and partner network.
4. Build Global Connect provider catalogue, OAuth lifecycle and secure integration management.
5. Build AI assistant and cross-division search.
6. Add international readiness, operational monitoring, security review and end-to-end acceptance tests.

**Release gate:** mark the reference dashboard complete only when every row above is implemented or has an explicitly approved product decision, all actions work, tests pass, and external dependencies are clearly labelled. Do not merge to `main` or deploy production without the user's explicit approval.


## 13. Verified dashboard navigation checkpoint — 2026-12-25

- The dedicated Logistics & Transport destination is present in desktop and mobile navigation and routes staff to the protected fulfilment workspace while directing customers to tracking.
- GitHub Actions run #667 completed successfully, including Django system checks, migration checks and automated tests.
- The complete image-parity checklist was committed and its follow-up CI run #670 also completed successfully.
- Logistics remains `Partial` overall because a dashboard destination and shipment operations workspace do not equal a complete fleet, live GPS, carrier-integration and international supply-chain product.


- Customer-facing marketplace logistics integration: order detail loads the authenticated order API and displays safe shipment tracking number/status/ETA/latest event. GPS and internal courier notes remain private; external carrier feeds and live GPS integrations remain pending.


- Enock Shopping customer orders experience: My Orders now loads the authenticated customer's own orders, displays shipment status/tracking where available, and links to the order detail page. Backend owner-scoped access and customer-safe shipment summary are covered by automated tests; latest CI validation passed in run #797.

- Delivery completion security gate: Partial (service-level Delivered transition now requires a consumed successful delivery-purpose QR + OTP event for the exact shipment within 15 minutes, in addition to separate delivery proof; fresh/stale checkpoint regression tests added; CI pending).

- Staff scanner delivery completion: Partial (the staff console now unlocks the recipient/method proof form only after same-shipment delivery QR + OTP verification and submits the existing guarded Delivered transition; automated UI assertions added, CI pending).

- Seller fulfilment payment integrity: Implemented at service level for online orders. Preparation requires a successful Payment record matching order, customer, provider, total and currency, not merely a PAID order flag. Regression tests added; CI pending.

- Logistics control centre now distinguishes shipment counts awaiting seller handover from those genuinely ready for carrier pickup; it also surfaces out-for-delivery customer-verification backlog and daily rejected QR/OTP checks. Aggregate-only staff API and regression coverage added; CI pending.


- Staff logistics exception queue: Partial (fulfilment control centre now loads open/escalated exception events and provides staff-only review-note, escalate and resolve actions; source shipment events remain immutable and staff actions are audit logged; CI pending).

- Logistics exception accountability: Partial (escalation assigns the acting staff owner and starts a four-hour review SLA; overdue count and due-time badges appear in the staff queue; CI pending).

- Logistics exception performance reporting: Partial (staff-only summary now reports open/escalated/overdue and resolution counts, with matching dashboard cards; CI pending).

- Logistics delivery-performance analytics: Implemented in staff summary API and fulfilment dashboard (on-time/late scoring, unscored deliveries and seven-day volume trend); CI pending.


- Seller handover performance: Implemented in staff operations summary and fulfilment dashboard (event-based average/median handover time, within-24-hour rate, and seven-day volume; CI validation pending).

- Carrier performance reporting: Implemented as staff-only aggregates grouped
  by the recorded shipment carrier label, with shipment totals, active and
  delivered counts, scored on-time rate, late deliveries, missing estimates
  and delivery exceptions. Staff fulfilment table and privacy regression tests
  added. External carrier feeds, carrier account integrations and live fleet
  tracking remain outstanding; CI validation pending.

| Logistics & Transport | Delivery partners, fleet drivers and vehicles, shipment dispatch assignment, workload/availability, tracking and delivery performance | Partial (partner, driver and vehicle records; staff dispatch board/API; exclusive assignment; driver account linking; mobile driver portal with assigned-shipment view and voluntary, assignment-scoped GPS pings. Carrier feeds, automated status updates, proof capture and route optimisation remain pending) |

- Driver operations portal: Implemented initial mobile web portal and driver-scoped assignment/location APIs. Driver account linking is configured by staff in Django Admin. Location sharing is tap-to-share only; background tracking and delivery completion by driver are not enabled. CI validation pending.

- Driver shipment progress: Initial driver-scoped next-stage controls implemented through the existing shipment state machine (pickup, in-transit and out-for-delivery); driver delivery completion remains prohibited and requires customer QR + OTP plus staff proof. CI validation pending.

- Fleet lifecycle: active driver/vehicle assignment is automatically released after a verified delivery transition, retaining historical allocation and an immutable release audit event. Failed delivery cannot release resources. CI validation pending.

- Driver performance: staff-only report and fulfilment dashboard table cover assignment history, completed/active jobs, completion and on-time rates, late deliveries, delivery exceptions, seven-day completed jobs and average assignment-to-release hours. Customer-private fields remain excluded. CI pending.

- Driver history: driver-only endpoint and portal panel show up to 50 completed assigned deliveries with assignment/release timing and vehicle/partner references. No customer contact, destination or GPS data exposed. CI validation pending.

- Logistics dispatch planning: dispatch board prioritises overdue/due-today/missing-estimate/future shipments and oldest waiters, shows waiting hours, and identifies currently occupied driver/vehicle resources. Busy resources are filtered from other shipment forms; backend booking constraints remain enforced. Automated route optimisation/traffic feeds remain pending. CI pending.

- Driver performance and driver history now require the immutable `released` assignment audit event, so reassignment alone cannot be misreported as a completed delivery. Dispatch resource aggregation uses the active assignment only. Full CI run #896 passed on corrected baseline `32223594`.

- Global shell unread indicators: notification and messaging icons show the authenticated user's actual unread counts with accessible labels; unread messages are scoped to conversations the user participates in and exclude their own sent messages. Regression tests added; CI pending.

- Global search: dashboard search now opens `/search/`, which searches active products, verified seller storefronts and active ETG divisions with bounded result counts and public-data filters. Full search across private business workspaces and all future ETG products remains planned. Tests added; CI pending.

- KPI implementation added: paid sales and customers, current-vs-previous-month growth where comparable, active delivery organisation count, and verified seller's own available wallet balance. Financial balance uses the canonical seller wallet calculation and remains currency-separated. CI pending.

- Seller Centre payout request form now uses the existing owner-scoped, balance-checked, idempotent payout endpoint. Masked destination reference only; request reserves balance for finance review and does not claim an automatic transfer. Test added; CI pending.


- **ETG Education & Digital Learning — foundation implemented:** dashboard division now links to `/learn/`; published course catalogue, course detail, staff-managed course/lesson publishing, authenticated enrolment, private My Learning progress and idempotent lesson completion are available in the new `education` app. Lesson material is hidden until enrolment; unpublished material is not publicly accessible. Automated tests and CI pending. Payments, certificates, live classes, learner assessments, instructor self-service and external LMS integrations remain future work.


- **ETG Digital Services — foundation implemented:** dashboard links to `/digital-services/`; active service catalogue and detail pages, staff-managed offerings, authenticated project-enquiry submission with email validation and a five-per-hour per-account rate limit, and private customer request history are implemented. Inactive services are hidden; staff manage request statuses/notes in Django Admin. Initial migration and access-control/publication tests added; CI pending. Online service payment, contracts, quotations/acceptance, project delivery workspace and external support integrations remain future work.


- **Advertising & Marketing readiness audit — 2026-12-26:** existing advertising code is not yet activated. It lacks serializers, URL routing and migrations. The live model source has now been corrected to reference the active catalogue model and configured user model; migration generation and verification are still outstanding. Its fixed-value ROI estimate is not suitable for reporting actual return. See `docs/ETG_ADVERTISING_READINESS.md`. Paid activation, ad delivery and billing remain disabled pending a tested rebuild.


- **Advertising & Marketing — API safety groundwork added:** advertiser-safe serializers now restrict campaign edits to drafts, bind creatives to the advertiser's own draft campaigns, validate campaign budgets/dates, and make spend/metrics read-only. Advertiser self-activation is blocked pending staff approval and billing verification. Advertising remains dormant and unrouted; migrations, integrated API endpoints, moderation/billing, consent-aware tracking and tests are still pending.

- [x] Advertising creative and sponsorship default-off safeguard: video ads, banners, product promotions and sponsorships default inactive; advertiser API serializers cannot set active; product promotion ownership validation fails closed without an authenticated request context. Migration and integrated testing remain pending while the app stays dormant.

- [x] Advertising campaign moderation service: owner-scoped submission, staff-only review, rejection reason, transactional status changes and admin audit log. Approved means awaiting billing; it does not activate ad delivery.
- [x] Added moderation service regression tests; pending integration into CI because the advertising app remains dormant pending initial migration and route wiring.

- [x] Advertising admin bypass protection: campaign status and creative/sponsorship active fields are read-only in Django admin.
- [x] Audited pause transition: only owner/staff may pause an active campaign; non-active campaigns cannot be paused; tests added.

- [x] Isolated advertising test configuration and dedicated CI test step added; app remains absent from production settings/routes. Awaiting CI execution result.

- [x] Advertising API router and isolated test-only URL inclusion added; campaign moderation API permission tests added. Production endpoints remain unrouted until migration and integrated verification.

- [x] Advertising initial migration added; app registered in production Django settings; authenticated API router mounted at /api/advertising/.
- [ ] Verify migration consistency, integrated test suite and API tests in CI before treating advertising integration as complete.

- [x] Staff-only advertising moderation queue page with approve/reject forms, mandatory rejection reason, dashboard staff link and access/approval regression tests.
- [x] Reviewed campaigns are fully read-only in Django admin, not just their status field.
- [ ] Confirm latest integrated CI run after migration index-name correction and staff page changes.

- [x] Staff moderation page routed under Business OS, separate from the API router; dashboard links updated.
- [x] Initial migration consistency confirmed by CI's makemigrations check; corrected duplicate test email fixtures and removed temporary isolated settings.
- [ ] Awaiting fresh full CI confirmation for final advertising API and staff moderation tests.

- [x] Advertising billing schema, advertiser invoice request, staff-only receipt verification, staff finance queue, and guarded campaign activation added. Payment gateway is not yet connected; manual staff verification only. CI verification pending.

- Additional hardening: verified payment references are protected by a conditional database uniqueness constraint and concurrent duplicate receipt verification is converted to a validation error. Added an end-to-end staff API test that verifies payment then activates the campaign and creative.

- [x] Advertiser Campaign Centre at /advertising/campaigns/ linked from ETG dashboard.
- [x] Authenticated campaign draft creation, submission, invoice request/status and pause actions.
- [x] Banner creative upload limited to the advertiser's own draft/rejected campaigns; creatives remain off until activation.
- [x] Backend submission guard requires at least one creative before review.
- [ ] Video-ad upload and product-promotion authoring UI; campaign editing and full advertiser analytics remain pending.
- [x] Advertisers can edit their own draft/rejected campaigns; submitted/approved/active campaigns are locked.
- [x] Advertiser dashboard metrics: own campaign count/status, planned budget, recorded impressions, clicks and CTR; no fabricated ROI or revenue.
- [x] Advertiser product-promotion form scoped to active products in the advertiser's verified store; default inactive and campaign draft/rejected only.
- [x] Product-promotion API enforces active product + own verified seller store; regression tests added.
- [x] Advertiser video creative upload for owned draft/rejected campaigns with file extension/size and duration checks; inactive by default.
- [ ] Video transcoding, content scanning and media CDN integration.


## Advertising & Marketing — advertiser workspace additions (2026-12-26)
| Reference element | Required behaviour | Status |
|---|---|---|
| Advertiser campaign management | Create/edit own drafts, submit for review, view status and invoice | Partial (Advertiser Campaign Centre exists; moderation and manual finance verification gates enforced; automated payment gateway pending) |
| Banner creative upload | Owner-scoped draft campaign selection, safe file constraints and inactive-by-default | Partial (JPG/JPEG/PNG/WebP extension and 5 MB size checks; malware scanning and deep signature validation pending) |
| Video creative upload | Owner-scoped MP4/WebM upload, thumbnail and duration constraints | Partial (100 MB video, 5 MB thumbnail, 1–600 second duration checks; storage scanning/transcoding/CDN delivery pending) |
| Product promotion | Promote only active products in own verified store | Partial (form/API owner and verified-store validation; no paid delivery until campaign activation) |
| Campaign creative counts | Show creative inventory on advertiser campaign cards | Implemented (banner, video and product promotion counts displayed) |


## Dashboard parity — finance workspaces
- [x] Staff desktop navigation links to ETG Financial Control Centre.
- [x] Staff mobile navigation links to ETG Financial Control Centre.
- [x] Staff navigation links to ledger reconciliation/audit, refund reconciliation and advertising billing.
- [x] Staff Quick Actions link to group finance and ledger audit.
- [x] Dashboard Finance & Commissions panel exposes staff finance workspace links.
- [x] Customer dashboard does not expose staff finance workspace links.
- [x] Existing group finance UI supports income recording/verification, expense submission/review/settlement, budget creation/approval, division financial summaries and commission snapshots.
- [x] Existing ledger reconciliation centre is read-only and reports source-to-journal discrepancies.
- [ ] Bank/mobile-money provider feeds, external statement matching, audited statutory reporting and company-wide tax/payroll/depreciation are not yet implemented.


## ETG Financial Control Centre — asset register
- [x] Staff can register immutable company asset acquisitions with division, asset tag, equipment identity, acquisition cost/currency, custodian/location and evidence references.
- [x] Staff can list registered assets from the group finance API.
- [x] Staff can submit custody transfer, maintenance, condition review and disposal-request lifecycle events.
- [x] Pending asset lifecycle events appear in a review queue; approval/rejection is recorded by server-side workflow and audit.
- [x] Asset and pending-event metrics added to finance centre.
- [ ] Depreciation schedules, disposals posting, asset revaluation and automated general-ledger integration remain future work.


## ETG Finance — ledger reporting
- [x] Staff-only date-range Profit & Loss report from posted journals, separated by currency.
- [x] Staff-only as-at Balance Sheet with assets, liabilities, recorded equity and unclosed earnings.
- [x] Financial statement controls and report tables integrated into ETG Financial Control Centre.
- [x] Statement totals include only posted journal entries; draft journals excluded.
- [x] Formal period-close foundation and retained-earnings transfer implemented; tax, depreciation and audited statutory reporting remain planned.


## ETG financial period close
- [x] Staff-only period create/list API with date overlap validation.
- [x] Close blocked when draft journals remain.
- [x] Income and expense account balances closed through balanced journals, by currency.
- [x] Net result transferred to selected active equity/retained-earnings account.
- [x] Period close actor/time and closing journal references recorded in append-only audit.
- [x] Posting to a closed period rejected in the ledger posting service.
- [x] Tests added for close, audit, posting lock, draft blocking, permissions, overlap, zero-net periods, multi-currency profit/loss and statements after close.
- [x] Profit & Loss excludes closing journals to preserve historical performance; Balance Sheet includes closing journals to reflect transferred retained earnings.
- [x] Finance control centre period creation, listing and close controls.
- [ ] Two-person close approval and controlled reopening workflow.
- [ ] Production migration and accounting policy approval (not performed).


## ETG Global Connect — provider directory and integration governance
- [x] Provider catalogue model with categories and official website/documentation references.
- [x] Workspace-level integration status records and staff management screen.
- [x] Staff cannot manually mark a provider connected; successful adapter verification is required.
- [x] Secret-safe configuration reference field; no API key/password/token value field.
- [x] Seed catalogue for core social, messaging, productivity, developer, commerce and collaboration providers.
- [ ] Provider-specific OAuth/API adapters, webhook validation, secret-manager wiring, health-check schedules and live external integrations.


## ETG AI Assistant — private workspace and provider governance
- [x] AI Assistant dashboard navigation opens the dedicated ETG AI workspace.
- [x] Private user-owned conversations, division selection, message history and archiving.
- [x] Division scope choices cover all 14 ETG divisions.
- [x] Staff-only provider metadata settings; HTTPS endpoint and secret-reference name only.
- [x] User message length limits and per-user hourly usage cap.
- [x] Tests for authentication, conversation ownership, message privacy, provider settings and unavailable-provider truthfulness.
- [x] OpenAI-compatible provider adapter with strict HTTPS hostname allowlist, environment-variable credential lookup, bounded request/response and safe failure handling.
- [ ] Configure a vetted provider hostname and deployment secret; verify real connectivity before enabling live responses.
- [ ] Secure response streaming, formal safety evaluation and scheduled provider health checks.
- [ ] Permission-aware retrieval from ETG business data, with per-division authorisation and audit logging; no business records are exposed to the assistant in this foundation.


- [x] ETG AI public marketplace knowledge: bounded lookup of active catalogue listings in active categories, restricted to platform-owned and verified-seller products; general/marketplace scopes only. No customer, finance, staff, seller-private or logistics records are sent to the provider.
- [ ] Provider consent/notice and deployment-level privacy review before live third-party AI use.


- [x] ETG AI third-party data-use notice and explicit, revocable per-user consent. Provider calls are blocked server-side without current consent; this is a prerequisite, not proof of provider compliance.
- [ ] Provider-specific privacy/legal review and deployment configuration before live third-party AI processing.


## Dashboard parity — Latest News & Updates
- [x] Staff-authored ETG announcements with category, summary, full content, publication status and timestamp.
- [x] Dashboard shows the latest three published announcements and links to the public news feed.
- [x] Public /news/ feed excludes drafts and future-dated announcements; empty state does not invent company news.
- [ ] Editorial approval policy, scheduled publication workflow, media attachments and external press/news syndication remain future work.
- [ ] Verify migration and regression tests in CI before marking the news module fully validated.


## ETG Partner Network — partnership and international relationship foundation
- [x] Partner directory and partnership enquiry route linked from ETG dashboard.
- [x] Only verified and explicitly public partner organisations appear in the public directory.
- [x] Partnership enquiries are stored separately from partner records and start as new/unapproved.
- [x] Staff-only review and status workflow; acceptance status is not represented as a signed agreement.
- [ ] Partner due diligence, document verification, agreement/e-signature, partner portal, notifications and legal review.


## ETG Global Trade dashboard parity
- [x] Global Trade product tile opens the public trade directory.
- [x] Global Trade panel explains publication controls and enquiry limitations.
- [x] Public directory shows only published, explicitly public and unexpired opportunities.
- [x] Public enquiry intake and staff-only review link are available.
- [ ] Supplier/buyer verification, compliance and customs workflows, shipping quotations, trade finance, contracts and transaction settlement remain planned.


## ETG Global Trade — extended dashboard parity
- [x] Public supplier/buyer directory and application intake links.
- [x] Staff-only supplier/buyer verification queue and internal compliance review register.
- [x] Dashboard links are role-aware: public users see directory/application; staff also see review workspaces.
- [ ] Secure document intake and evidence vault, external verification, sanctions/export-control screening, customs and legal sign-off remain planned.


## ETG trade evidence dashboard parity
- [x] Staff-only evidence register linked from the Global Trade dashboard panel.
- [x] Metadata and internal review status are recorded against compliance reviews.
- [ ] Actual secure document upload/retrieval, encrypted object storage, malware scanning and retention controls remain planned and are not represented as implemented.


### Trade evidence storage readiness panel
- [x] Staff-only storage verification action on the evidence register.
- [x] Shows disabled/configuration state without exposing secrets.
- [ ] Upload/download UI intentionally absent until secure storage and malware controls are operational.


### Trade evidence malware-scanning status
- [x] Evidence register displays scan status and scanner metadata.
- [x] Acceptance is blocked until a trusted clean scan result exists.
- [ ] Actual scanner provider, quarantine workflow, worker and file upload remain pending; the UI does not imply scanning is live.


- [x] Restricted evidence register includes historical scanner outcomes and references.
- [ ] Real malware scanning and quarantine are pending integration; displayed history is empty until a trusted scanner adapter is connected.


### Trade malware scanner worker
- [x] Scanner worker foundation and scan progress visibility are implemented in code.
- [ ] Worker service, private ClamAV daemon, quarantine bucket and file upload remain unprovisioned/unconfigured; do not present scanning as live.


### Trade evidence quarantine writer foundation
- [x] Server-side quarantine writer helper validates magic signatures, byte limits, SHA-256 and generated quarantine object keys.
- [x] Upload helper fails closed unless upload, private storage and malware-scanning feature switches and private-bucket verification all pass.
- [ ] Staff upload, approved-object promotion, authenticated retrieval and retention/deletion foundations are implemented; live storage services remain unconfigured.


### Trade evidence staff upload parity
- [x] Staff-only multipart upload form appears only when the upload feature switch is enabled.
- [x] Successful upload creates a pending evidence record in quarantine and queues malware scanning.
- [x] UI distinguishes queued evidence from accepted evidence; no public link or download action is exposed.
- [ ] Secure staff retrieval, clean-object promotion and retention/deletion controls are implemented; hosting storage operations remain pending.


### Trade evidence quarantine recovery
- [x] Staff/operator management command lists old unreferenced objects in private quarantine using paginated listing.
- [x] Dry-run is the default; explicit `--delete` is required for removal.
- [x] Evidence-linked objects and objects younger than the threshold are always retained.
- [ ] Hosting storage bucket, IAM permissions, backup/retention policy and operational runbook remain to be configured and reviewed.


### Trade evidence approved private storage
- [x] Clean-scanned and staff-accepted evidence can be copied from quarantine to a distinct private approved prefix.
- [x] Source and destination object metadata are checked against the recorded size and SHA-256 before the database pointer changes.
- [ ] Staff-only retrieval, access audit, retention controls and authorised deletion workflow are implemented; no public links are exposed.


### Secure trade evidence retrieval
- [x] Approved clean and accepted evidence is available only through authenticated staff streaming.
- [x] Accesses that successfully obtain the private object create append-only audit records; customers cannot use the staff route.
- [x] No public or presigned document URLs are generated; response is attachment-only and non-cacheable.
- [ ] Retention and secure deletion foundations are implemented; hosting storage operations remain pending.


### Trade evidence retention and secure deletion
- [x] Retention date is recorded for new evidence using a configurable default policy.
- [x] Staff can place a reasoned legal hold through the restricted evidence administration workflow; held evidence is never deletion-eligible.
- [x] Expired approved evidence has a dry-run report and a separately authorised superuser deletion command.
- [x] Append-only deletion audit is retained with evidence metadata; retrieval is disabled after successful storage deletion.
- [ ] Customer-facing retention notices, legally approved category-specific schedules, provider version purge and backup lifecycle remain pending.
- [ ] No production storage deletion, automatic scheduler or live storage activation has taken place.


### Customer privacy centre and data-rights dashboard parity
- [x] Signed-in customers can open a Privacy Centre from account navigation.
- [x] Customer request types cover access, portability, correction, deletion, restriction/objection and privacy concerns.
- [x] Customers can track only their own requests and withdraw a request only before staff review.
- [x] Staff review, assignment, status and immutable audit history are available in Django Admin.
- [x] In-app customer notifications on request receipt and staff status changes; notification content excludes private descriptions and staff notes.
- [x] Staff-only privacy request queue with ageing/unassigned/completed metrics and status/assignment filters.
- [x] Customer Communication Centre combines customer-owned support tickets, privacy requests and unread notification totals; support ticket events create safe in-app notifications.
- [ ] Fulfilment workflows, secure export delivery, verified correction/deletion, email/SMS delivery and approved legal response policy remain pending.
- [ ] Privacy requests do not automatically expose, modify or delete account, order, payment or trade records.


## Dashboard parity — Staff Customer Care
- [x] Staff-only Customer Care dashboard entry point with operational KPI cards for support and privacy work.
- [x] Unified queue filters by request type, status, assignment and seven-day age band.
- [x] Queue rows link to protected ticket conversations and privacy review; ticket self-assignment is audited.
- [x] Customer privacy descriptions and staff-only notes are excluded from the dashboard overview.
- [ ] Inline privacy assignment, response-time analytics, escalation automation and external email/SMS channels remain pending.


### Customer Care assignment and workload
- [x] Staff can assign privacy requests to themselves from the unified queue; customer accounts cannot invoke the action.
- [x] Assignment changes create append-only privacy event history and admin audit entries.
- [x] Dashboard includes active ticket and privacy-request counts assigned to the signed-in staff member.
- [ ] Team capacity planning, reassignment controls, response analytics and escalation policies remain pending.


## Dashboard parity — Customer Care response history
- [x] Staff Customer Care includes reporting-period controls (7, 30 and 90 days).
- [x] Aggregate cards report ticket volume, first staff response, ticket resolution and privacy completion.
- [x] Team activity table reports assignment volume, staff replies and privacy audit-event counts without displaying message bodies or private request notes.
- [ ] Trend visualisations, configurable service targets, escalation automation and scheduled reports remain planned.


- Help & Support / Customer Care escalation: Partial (staff queue computes configurable priority-based response targets, flags overdue active tickets and provides audited staff-only escalation to urgent priority for supervisor review; automated alert delivery and supervisor assignment rules remain pending).


- Help & Support / Privacy escalation: Partial (overdue active privacy requests can be escalated to a selected active staff supervisor; append-only privacy event and admin audit are written, and supervisor receives a content-minimised in-app notification. Automated email/SMS, on-call routing and legally approved response schedules remain pending).


## Dashboard parity — Supervisor Control Centre

| Reference capability | Required behaviour | Status |
|---|---|---|
| Supervisor team workload | Compare active support and privacy assignments by staff member | Partial (staff-only Customer Care workload counts implemented; capacity targets and trend reporting pending) |
| Work reassignment | Reassign active cases to authorised active staff with audit history | Implemented for shared support/privacy queues; division routing is not represented in current case models |
| Escalation history | Supervisor view of recent escalations without customer-private content | Partial (audit metadata view implemented; cross-division escalation history unavailable) |
| Overdue monitoring | Aggregate overdue support response targets and privacy review targets | Implemented for shared Customer Care; targets remain internal operational reminders |
| Cross-division control | Filter and balance work across all ETG divisions | Planned (support/privacy records currently have no division attribution field) |


## Dashboard parity — ETG Division Access Governance

| Reference capability | Required behaviour | Status |
|---|---|---|
| Group owner control | Group owner retains complete access authority | Implemented through superuser-only owner access centre; normal staff cannot grant roles |
| Division role framework | Viewer, staff, supervisor and division owner roles for all 14 divisions | Implemented as Django Group naming policy; no role table/migration |
| Role assignment | Grant/revoke scoped division access for active staff | Implemented with owner-only UI and admin audit |
| Division endpoint enforcement | Each module checks the required division and role before data/action access | Partial (shared policy and decorator ready; existing endpoints still require integration) |
| Staff lifecycle governance | Onboarding, offboarding, access expiry and periodic review | Planned |


## Division access governance — Finance

| Reference area | Required behaviour | Status |
|---|---|---|
| Finance & Payments / Business OS finance APIs | Require Finance division role; viewers read only; staff submit routine records; supervisors approve/settle/post/close; group owner retains global override | Partial (Finance API module gate and role thresholds added with tests; record-level business-division partitioning, UI integration and CI confirmation remain pending) |


| Reference area | Required behaviour | Status |
|---|---|---|
| Orders & Delivery / dispatch board | Logistics division viewers can inspect operational dispatch queue; only Logistics supervisors can assign/reassign drivers and vehicles; customers retain private shipment tracking | Partial (dispatch API role gate and regression tests added; other staff logistics endpoints and row-level partner/region partitions remain pending) |


## Customer Care supervisor queue correction — 2026-12-26

- Supervisor support queue now includes all active tickets (assigned and unassigned), with current assignee shown; reassignment remains staff-only and active-ticket-only. **Code updated; CI verification pending.**
- Customer Care metric querysets now retain foreign-key IDs required by their related-object loading. **Code updated; CI verification pending.**
- Privacy escalation now checks the explicit overdue flag; non-overdue requests are not reassigned. **Code updated; CI verification pending.**


## Shopping division governance — 2026-12-26

- Catalogue API: public product reads preserved; inactive listing visibility requires Shopping viewer; ETG staff product writes require Shopping staff; category writes require Shopping supervisor. **Implemented; CI pending.**
- Seller profile administration: seller's own profile edits preserved; editing another seller's profile requires Shopping supervisor. **Implemented; CI pending.**
- Product moderation: Shopping viewer can inspect pending queue; Shopping supervisor can approve/reject. **Implemented; CI pending.**
- Public browse/cart/checkout and seller-owned product/order workflows remain outside internal ETG division gates. **Preserved by design; regression tests added.**
- No row-level regional or seller partitioning has been introduced. **Not implemented.**


## Customer Care performance metric test correction — 2026-12-26

- Privacy received total counts both requests created in the reporting window, including the fixture's baseline active request and the additional completed request. Test expectation corrected from 1 to 2; reporting implementation unchanged. **Committed; fresh CI pending.**


## Shopping governance CI repair — 2026-12-26

- Corrected seller governance fixtures to use unique email addresses required by the custom user model.
- Updated legacy moderation workflow fixtures to use the Shopping supervisor role; dedicated tests still cover unscoped staff denial and viewer read-only access.
- Production permissions were not relaxed. **Test correction committed; CI verification pending.**


## Dashboard parity — Finance refund governance (2026-12-26)

- [x] Customer refund requests and own-request tracking remain customer-accessible.
- [x] Finance viewer role is required for staff-wide refund queue visibility.
- [x] Finance supervisor role is required to approve or reject refund requests; superuser owner override remains.
- [x] Regression tests cover unscoped staff denial and viewer read-only behaviour.
- [ ] Provider settlement, payout execution and customer refund notifications remain separate pending workflows; approval is not payment.
- [ ] CI verification pending; no production migration or deployment.


## Dashboard parity — Finance seller payout administration (2026-12-26)

- [x] Finance viewers can inspect seller payout records and immutable event history.
- [x] Finance supervisors can manage payout processing and settlement evidence.
- [x] Payout creation remains seller-originated; staff cannot create or delete payout records in Django Admin.
- [x] Unscoped staff are denied access to payout administration.
- [ ] Automated provider disbursement, bank/mobile-money reconciliation and production settlement integrations remain pending.
- [ ] CI verification pending; no production deployment or migration.


## Finance refund test correction (2026-12-26)

- Updated Finance viewer and unscoped staff refund-list tests to inspect the paginated `results` collection rather than the response envelope keys.
- This is a test-only correction; no customer or staff access policy was changed.
- Fresh CI verification pending; no deployment or migration.



## Dashboard parity — Finance operational control centre (2026-12-26)

- [x] Unified read-only refund and seller-payout queues added to the Finance API.
- [x] Existing refund and payout event histories surfaced without creating duplicate audit ledgers.
- [x] Finance viewer access inherited; unscoped staff denied; write methods are not exposed.
- [x] Payout destination references excluded from the combined queue response.
- [x] Totals grouped by currency and status, never added across currencies.
- [ ] CI verification for this new endpoint pending.
- [ ] Actual payment-provider settlement and external bank/mobile-money reconciliation remain separate future integrations.


## Dashboard parity — Finance operations workspace (2026-12-26)

- [x] Finance operations workspace linked from desktop and mobile ETG navigation.
- [x] Business OS shortcut added.
- [x] Read-only refund and seller-payout cards with search and independent status filters.
- [x] Currency/status totals and event histories displayed without cross-currency aggregation.
- [x] API Finance Viewer+ scope remains authoritative; ordinary staff cannot read global queues.
- [ ] CI verification pending.
- [ ] Sensitive approvals and provider settlement remain separate controlled workflows.


## Finance operations workspace validation note (2026-12-26)
- [x] Corrected the read-only queue test to expect the permission-layer 403 for a Finance Viewer write attempt.
- [ ] Re-run full CI against the corrected branch head before marking the Finance workspace verified.
- [x] Read-only UI and API design retained; no financial approval or settlement action added to the workspace.


## Dashboard parity — Finance payout approval and settlement controls (2026-12-26)

- [x] Finance Supervisors receive payout review controls in the Finance Operations workspace; viewers remain read-only.
- [x] Pending payouts can be approved for processing or cancelled with a reason through the supervisor API.
- [x] Processing payouts expose an evidence form requiring provider, settlement and refund-reconciliation references.
- [x] A different supervisor must record settlement; server-side permissions remain authoritative.
- [x] Payout becomes paid only after evidence validation and successful existing ledger posting; failures roll back the state change.
- [x] Payout event history and Finance audit records are written for review and settlement.
- [ ] Latest full CI on the updated branch head must pass before marking this workflow verified.
- [ ] Actual bank/mobile-money disbursement and provider reconciliation remain external integrations; the UI does not initiate transfers.


## Dashboard quick-action UI follow-up — 2026-12-26

- Replaced the generic quick-link collection with the six actions shown in the reference image: Create Store, Post Content, Start Live, Join Meeting, Check Orders and View Reports.
- Actions backed by existing workspaces link to those destinations. Content publishing, live streaming and meeting actions are visibly marked unavailable until their real services are implemented or connected; they are not presented as working buttons.
- Corrected a literal escaped newline in the old quick-action markup and removed a duplicate `logistics` HTML id so the logistics section anchor resolves to its section.
- Added dashboard regression assertions for all six labels and disabled-state disclosure.
- Code committed to `solid-invention`; CI verification is pending. No production deployment or main-branch merge was performed.


## Account identity separation — 2026-12-26

- ETG dashboard account/profile navigation opens the separate ETG Group Profile at `/etg/account/`.
- The existing Enock Shopping profile remains at `/account/` and is linked from the ETG profile page.
- The ETG profile has its own group display name, job title, division, bio, language and time-zone fields.
- Shared sign-in does not grant ETG roles and does not merge marketplace customer/seller data.
- Regression tests cover authentication and profile-data separation; awaiting CI result.


## Official ETG identity and logo integration (2026-12-27)

- [x] Adopted the current legal/product brand name **ELEVATE TECHNOLOGIES GROUP (ETG)**; the former “ENOCK TECHNOLOGIES GROUP” wording is not used as the company name.
- [x] Added a scalable ETG globe/orbit/ETG-lettermark SVG at `storefront/static/storefront/pwa/etg-logo.svg`, with the corrected company name and official slogan “Building Technology. Connecting Africa. Empowering the World.”
- [x] Replaced the ETG dashboard header placeholder with the official logo asset.
- [x] Replaced the ETG staff sign-in placeholder with the same logo asset.
- [x] Updated the ETG PWA app icon to a matching globe/orbit ETG mark and aligned its manifest description with the official slogan.
- [x] Updated the ETG dashboard footer slogan.
- [ ] Visual verification at desktop and mobile breakpoints, plus CI on the exact commit, remains pending.
- [ ] Enock Shopping branding remains separate; the ETG logo is not substituted for the Shopping product logo.


## ETG dashboard — Customer Care operational visibility (2026-12-30)

- [x] The group dashboard now calculates active support-ticket totals only for staff with the Customer Care division staff role or higher.
- [x] The dashboard summary separates active tickets, unassigned tickets, urgent tickets and overdue first-response targets; it does not expose ticket subjects, customer identities, messages or privacy-request details.
- [x] Staff without Customer Care scope and public visitors do not receive the aggregate support queue context or management link.
- [x] Dashboard regression tests cover authorised visibility and unscoped-staff denial.
- [ ] CI verification on the latest branch head remains pending; the metrics are not marked release-verified until the full test and security workflows complete.
- [ ] SLA automation, alert delivery, staffing capacity analytics and cross-division case routing remain outstanding.


## ETG dashboard — division-scoped operational summaries (2026-12-30)

- [x] Finance dashboard cards show aggregate pending refunds, disbursements awaiting approval and unresolved provider outcomes only to Finance viewers/supervisors and the Group Owner.
- [x] Logistics dashboard cards show active shipment and distinct delivery-exception counts only to Logistics viewers/supervisors and the Group Owner.
- [x] Finance control, refund/payout queue and ledger navigation is hidden from staff without Finance division access.
- [x] Staff fulfilment navigation is hidden from staff without Logistics division access; their ordinary customer tracking route remains available.
- [x] Marketing & Growth command-centre shortcut is restricted to Advertising division staff; public advertiser access remains separate.
- [x] Regression tests cover scoped Finance/Logistics metrics and unscoped staff visibility.
- [ ] Full CI and CodeQL validation on the latest branch head remain pending.


## Cybersecurity and Digital Trust division — additional implementation status

| Capability | Current implementation | Status |
|---|---|---|
| Scoped Cybersecurity Operations Centre | New read-only `/business-os/cybersecurity/` view protected by Cybersecurity division viewer access | Implemented in code; exact-head CI validation pending |
| Privileged access oversight | Aggregates active staff, superusers/global administrators, division owners and elevated grants | Implemented in code; database-backed tests added, CI pending |
| Invitation exposure monitoring | Counts pending invitations and those expiring within seven days without displaying email addresses or bearer tokens | Implemented in code; tests added, CI pending |
| Detailed access event review | Latest 50 append-only access-control events visible only to Cybersecurity supervisors/owners; viewer role receives aggregates only | Implemented in code; tests added, CI pending |
| Intrusion detection and alert ingestion | No automated login-anomaly, network, endpoint or provider alert ingestion is claimed by this dashboard | Planned / external security tooling |
| Vulnerability and penetration testing | Dependency audit and CodeQL workflows exist; independent penetration test and remediation evidence remain outstanding | Partial |
| Incident response and recovery | Existing infrastructure incident register, backup/recovery procedures and provider logs remain separate; cyber incident orchestration and tested recovery drills remain outstanding | Partial |

**Security boundary:** this dashboard reads ETG access-governance records only. It does not scan external systems, run commands, change staff permissions, revoke invitations, or claim that a clean metric means the platform is attack-free. Detailed event access is restricted to Cybersecurity supervisors and owners.
