# ETG Advertising & Marketing Readiness Audit

**Branch:** `solid-invention`  
**Review date:** 2026-12-26

## Current repository state

The repository contains an `advertising` directory with campaign, video-ad, banner, product-promotion, sponsorship, metrics and ad-request model definitions, plus admin and partial API view code. It is **not** currently listed in `INSTALLED_APPS` and is not routed from `config/urls.py`.

The current code is not ready to expose as a customer-facing campaign workspace:

- The API views import `advertising.serializers`, but that module is absent.
- No `advertising/urls.py` or app migration package is present.
- Model relations were reconciled against the live model sources: sponsorship uses `settings.AUTH_USER_MODEL`, and product promotion now points to `catalog.Product`. Recheck these labels when generating migrations.
- The campaign ROI property estimates revenue using a fixed UGX 50,000 per conversion. That is not verified attribution and must not be displayed as actual ROI.
- Existing tracking views use authenticated-only permissions even for some public ad placement and tracking use cases; permission, consent, bot-abuse, event integrity and advertiser ownership need a deliberate design.
- Campaign spend and impression/click counters must not be treated as provider-verified billing or unique reach without validated event and reconciliation rules.

## Safe implementation sequence

1. Reconcile all model references with current user and catalogue models.
2. Define migrations and add the app only after Django migration checks pass.
3. Implement serializers and routes with advertiser-scoped querysets and staff moderation permissions.
4. Add a customer-safe campaign workspace and advertiser-owned campaign management page.
5. Replace estimated ROI with an explicitly labelled attributed-revenue metric backed by verified orders; otherwise omit ROI.
6. Add consent-aware event collection, rate limits, idempotency, fraud controls and audit records.
7. Add automated tests for ownership, role permissions, campaign lifecycle, budgets, metrics integrity and privacy.
8. Keep paid campaign activation disabled until payment collection, moderation and ad-delivery safeguards are verified.

## Release boundary

No advertising provider, paid campaign, ad placement, spend tracking, billing, or ROI is considered live by this audit. Do not enable the app or run production migrations until the above work is completed and CI passes.


## Model-source correction completed
- Verified `ProductPromotion.product` references `catalog.Product` and `Sponsorship.sponsor` uses `settings.AUTH_USER_MODEL`; a direct source inspection caught and corrected a stale `shop.Product` reference in the actual model file.
- Removed the assumed UGX 50,000 conversion-value ROI estimate. The model now returns no ROI value until verified order attribution is available.
- These changes do not activate the app. The migration and test plan remains a release blocker.


## Advertiser serializer and activation safeguards — 2026-12-26
- Added `advertising/serializers.py` with validated positive budgets, campaign date ordering, draft-only campaign edits, advertiser-owned draft campaign selection for child creatives, verified-own-store product promotion checks, and read-only analytics fields.
- Ad event metrics are read-only through the API serializer. Advertiser identity, campaign status, spend and counters are not client-writable.
- Removed the advertiser self-service campaign activation path: it now returns HTTP 403 until staff approval and billing verification exist.
- Public placement querysets now require an active campaign inside its scheduled date window as well as an active creative. This is a defensive filter, not a payment verification system.
- The app remains uninstalled and unrouted. Serializer integration, API routing, migrations, staff moderation workflow, billing evidence, consent/rate limits and automated tests are still release blockers. No paid ad delivery is claimed.

## Default-off creative and sponsorship safeguard — 2026-12-26
- New video ads, banners, product promotions and sponsorships now default to inactive at the model layer. API serializers already keep each active flag read-only, so advertiser submissions cannot switch on public delivery.
- Product-promotion validation now safely rejects requests without an authenticated request context instead of assuming one exists.
- A schema migration is required for the changed defaults before the advertising app can be enabled; the app remains deliberately uninstalled and unrouted. Existing database rows are not changed by this source edit.
- Staff review and billing evidence are still required before any creative or sponsorship is activated. No ad serving or billing is live.

## Campaign moderation workflow foundation — 2026-12-26
- Added campaign states: pending_review, approved (awaiting billing), and rejected (changes required). Existing database field is already CharField(max_length=20); no schema change is needed for these choice values.
- Added transactional submit_campaign and review_campaign services. Submission is owner-scoped and rejects expired/invalid campaign periods. Review is staff-only, permits only pending_review campaigns, requires a rejection reason, and records reviewer/decision/reason in Django's admin LogEntry audit trail.
- Added advertiser submit_for_review and staff-only review API actions in the dormant viewset. Staff can query all campaigns; advertisers remain limited to their own campaigns.
- Rejected campaigns can be edited and resubmitted. Approval does not activate delivery or verify payment. Campaigns remain absent from public placements unless separately activated through a future billing-controlled process.
- Added moderation service tests. They are not yet runnable through the project's normal test command because advertising remains intentionally absent from INSTALLED_APPS and has no initial migration or URL registration.

## Moderation bypass hardening — 2026-12-26
- Django admin can no longer directly edit campaign status or creative/sponsorship active flags. These fields are read-only pending dedicated audited approval/activation services.
- Campaign pause now uses a transactional service: only the campaign owner or staff can pause a currently active campaign, and the action is written to the admin audit log. Draft, pending-review and approved campaigns cannot be paused through this endpoint.
- Added regression tests for inactive pause rejection, ownership enforcement and pause audit history.
- Still pending: generate/verify initial migration, register app and routes, run integrated CI, add a staff review screen and billing-backed activation. No paid placement is live.

## Isolated CI coverage — 2026-12-26
- Added config.test_settings, which includes advertising only for an isolated test run and disables its migration module for test-database sync. Production settings and production INSTALLED_APPS remain unchanged.
- Added a dedicated CI step to execute the advertising moderation tests independently. This allows service tests to run before the production app is registered or its initial migration is accepted.
- This is test-only coverage, not production activation. The production migration, URL integration, staff UI and billing-controlled activation remain pending.

## API route and permission tests — 2026-12-26
- Added a DRF router for campaigns, video ads, banners, product promotions, sponsorships, advertiser requests and analytics. It is included only by config.test_urls for isolated test runs; production config.urls is unchanged.
- Added API-level tests for owner submission, cross-advertiser isolation, staff approval and non-staff review denial. These supplement the moderation service tests.
- Dedicated CI step now executes advertising tests with isolated settings. Awaiting the workflow result before claiming test success.

## Initial migration and application integration — 2026-12-26
- Added advertising/migrations/0001_initial.py for all seven advertising models, with swappable user and catalog migration dependencies and metrics indexes.
- Registered advertising in production INSTALLED_APPS and mounted its authenticated DRF router at /api/advertising/.
- Removed the temporary isolated-test CI step: advertising tests now run as part of the normal integrated Django suite, and migration consistency is checked by the normal makemigrations --check job.
- This is source-code integration only. It does not apply migrations to a deployed database, enable any active creative, or enable paid ad delivery. CI verification is pending.

## Staff campaign moderation workspace — 2026-12-26
- Added a staff-only web moderation queue at /business-os/advertising/moderation/ with campaign advertiser, description, requested budget, targeting and schedule details.
- Staff can approve or reject pending campaigns from the page. Rejections require a reason through the shared moderation service; decisions are audited. Approval still does not activate ads or charge advertisers.
- Added a staff-only ETG dashboard navigation link and page access/approval tests.
- Reviewed campaign fields become read-only in Django admin once a campaign leaves draft/rejected, preventing edits after submission or approval.
- CI for the corrected migration index names and moderation screen is still running; do not treat the feature as verified until the latest integrated run passes.

## Staff moderation page routing and CI fixture correction — 2026-12-26
- Moved the staff moderation page out of the API router to the Business OS route /business-os/advertising/moderation/. The API router now contains API endpoints only; the ETG dashboard staff links point to the Business OS page.
- Integrated CI confirmed the initial migration is consistent ("No changes detected"). The advertising API test class initially exposed duplicate blank email fixtures due to the custom User model's unique email constraint; test users now have unique email addresses.
- Removed the obsolete isolated test settings/URL files now that advertising is part of the normal installed app and standard test suite.
- Latest integrated CI after these fixes is pending.

## Campaign billing and activation controls — 2026-12-26
- Added AdCampaignInvoice and immutable AdBillingEvent models with migration 0002. One UGX invoice per approved campaign; issue action is advertiser-owned and idempotent.
- Added staff-only payment verification requiring method and provider/bank reference. The server never trusts a customer-submitted "paid" flag; finance staff must independently confirm receipt outside this application. Reused payment references are rejected.
- Added separate staff-only activation requiring approved campaign, paid invoice, verified timestamp, current campaign schedule and at least one creative. Activation switches campaign status and its associated banner/video/product creatives on within one transaction and writes audit history.
- Added Business OS → Advertising Billing page for finance staff, dashboard navigation, API actions, immutable admin records, and service/API/page tests.
- This is manual finance verification, not a live Airtel Money, MTN MoMo, card or bank gateway. No funds are collected by the app. Do not treat an entered reference as proof without checking the provider's actual transaction record.
- Latest integrated CI and migration check are pending for these changes.

- Additional hardening: verified payment references are protected by a conditional database uniqueness constraint and concurrent duplicate receipt verification is converted to a validation error. Added an end-to-end staff API test that verifies payment then activates the campaign and creative.

## Advertiser self-service centre and creative preparation — 2026-12-26
- Added authenticated advertiser workspace at /advertising/campaigns/ with draft campaign creation, campaign status, invoice summary, invoice request, submit-for-review and pause actions.
- Added banner creative upload to an advertiser-owned draft/rejected campaign. Campaign selector is scoped to the signed-in advertiser and draft/rejected campaigns; uploaded banners remain inactive.
- Campaign submission now requires at least one banner, video ad or product promotion. Campaign activation retains its own independent payment, schedule and creative checks.
- ETG dashboard now links directly to the advertiser campaign centre. Added form, ownership and workflow tests. Video creative upload, product promotion authoring and campaign editing remain future work.
- Added advertiser editing for owned draft/rejected campaigns only; approved, submitted and active campaigns remain locked. Tests cover owner editing and cross-account/status isolation.
- Added advertiser-only campaign summary cards for campaign count, active/review count, planned budget, recorded impressions, clicks and CTR. Totals are scoped to the logged-in advertiser; planned budget is explicitly not presented as money spent or paid.
- Added advertiser product-promotion creation. The form only lists active products belonging to the signed-in user’s verified seller store and only draft/rejected campaigns; new promotions remain inactive. Discount validation covers positive values, percentage maximum and fixed discount not exceeding product price. Tests cover ownership, product status and inactive-by-default behavior.
- API hardening: product-promotion creation now rejects inactive products as well as products outside the advertiser’s own verified seller store. Added API tests for successful inactive-by-default promotion creation and rejection of pending products.
- Added advertiser video-ad creative upload for own draft/rejected campaigns, with MP4/WebM extension allow-list, 100 MB video cap, 5 MB thumbnail cap and 1–600 second duration validation. New video ads default inactive and remain off until campaign activation. File content scanning/transcoding and CDN delivery are not implemented; staff moderation remains required.


## Advertiser creative upload hardening — 2026-12-26
- Banner uploads now accept only JPG, JPEG, PNG or WebP filename extensions and are capped at 5 MB.
- Video thumbnails use the same image extension allowlist and 5 MB cap. Video files remain limited to MP4/WebM and 100 MB.
- Added regression tests for unsupported SVG uploads and oversized banner images.
- These extension and size checks are server-side validation, not malware scanning or deep file-signature verification. Production upload scanning and object-storage policy remain deployment controls; uploads are not treated as safe solely because a browser accept attribute is present.


## Advertiser invoice presentation — 2026-12-26
- Added an authenticated, owner-scoped invoice detail route at `/advertising/invoices/<id>/`.
- Advertisers can print the invoice or use the browser's Save as PDF feature. The page shows invoice number, campaign, dates, billed account, amount, payment status and billing event history.
- The invoice page is inaccessible to anonymous users and other advertisers (404 for non-owners).
- Pending invoices explicitly say payment is not verified and direct advertisers to wait for official ETG payment instructions. No bank/mobile-money number or payment destination is fabricated.
- The invoice remains a billing record, not proof of payment. Payment confirmation remains a separate staff-only workflow.


## Advertiser payment-reference submission — 2026-12-26
- Advertisers can submit a payment method and provider/bank reference against their own pending invoice from Campaign Centre or the campaign API.
- Submission creates an immutable billing event and returns HTTP 202; invoice status remains pending. The submitted reference is visible to staff in the finance queue and to the invoice owner in invoice history.
- Repeated references are rejected case-insensitively, including references submitted using another payment method.
- Finance staff still must independently verify receipt in the provider/bank account before marking the invoice paid. Submission alone cannot activate a campaign.
- Payment gateway webhooks, live mobile-money/card/bank connections and provider reconciliation remain unconnected.


## Advertising finance reconciliation dashboard — 2026-12-26
- Staff finance page now shows pending, verified and void invoice counts; advertiser-submitted reference count; currency-separated verified collection totals and outstanding invoice totals.
- Search supports invoice ID, campaign name, advertiser username/email, payment reference and billing event notes; status filters support all, pending, paid and void.
- Each invoice exposes its billing audit trail, including advertiser reference submissions and staff verification/activation events.
- Totals are based only on invoice records with the corresponding status. Pending claims are not counted as collections. Currency totals are kept separate; no cross-currency conversion is implied.
- This is campaign-advertising billing reconciliation only, not a complete ETG company-wide accounting ledger. Refund processing, bank/provider imports, gateway webhooks, and accounting exports remain future work.


## Finance reconciliation CSV export — 2026-12-26
- Staff-only finance dashboard supports exporting the currently filtered invoice records as a UTF-8 CSV with spreadsheet BOM.
- Export fields include invoice/campaign identity, advertiser contact, currency/amount, status, payment method/reference, issue/verification timestamps and verifying staff member.
- Export honours the current search and status filter. Access remains restricted to staff.
- CSV is an operational reconciliation aid, not an accounting ledger or provider statement; finance staff must reconcile against original bank/mobile-money records.
