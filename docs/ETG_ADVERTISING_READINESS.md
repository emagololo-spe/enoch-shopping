# ETG Advertising & Marketing Readiness Audit

**Branch:** `solid-invention`  
**Review date:** 2026-12-26

## Current repository state

The repository contains an `advertising` directory with campaign, video-ad, banner, product-promotion, sponsorship, metrics and ad-request model definitions, plus admin and partial API view code. It is **not** currently listed in `INSTALLED_APPS` and is not routed from `config/urls.py`.

The current code is not ready to expose as a customer-facing campaign workspace:

- The API views import `advertising.serializers`, but that module is absent.
- No `advertising/urls.py` or app migration package is present.
- Model relations refer to legacy `shop.User` and `shop.Product` labels, while the active project uses the `users.User` account model and the current catalogue app. These relations must be reconciled against the actual catalogue model before migrations are generated.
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
- Updated `ProductPromotion.product` to reference `catalog.Product` and `Sponsorship.sponsor` to use `settings.AUTH_USER_MODEL`.
- Removed the assumed UGX 50,000 conversion-value ROI estimate. The model now returns no ROI value until verified order attribution is available.
- These changes do not activate the app. The migration and test plan remains a release blocker.
