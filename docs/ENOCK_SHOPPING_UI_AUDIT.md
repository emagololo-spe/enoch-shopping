# Enock Shopping UI audit

Branch reviewed: `solid-invention`
Audit date: 2026-12-27
Status: first-pass source review; browser/device visual verification and automated test execution are still pending.

## Design standard

- Marketplace identity remains separate from the ETG group workspace and profile.
- Mobile-first responsive layouts, readable typography, clear navigation and accessible controls.
- Primary blue `#2563EB`, purple `#7C3AED`, white surfaces and Inter typography.
- Preserve working commerce features; do not imply an order or payment succeeded unless the backend confirms it.
- Do not display invented sales, inventory, seller, payment or delivery metrics.

## First-pass screen review

| Area | Source review | Status / finding |
|---|---|---|
| Shared layout and navigation | `storefront/templates/storefront/base.html` | Existing responsive header, search, desktop navigation and mobile bottom navigation. Added a keyboard skip link and main-content target. |
| Marketplace homepage | `storefront/templates/storefront/home.html`, `storefront/views.py` | Modern responsive hero, search, category/product sections and empty-product styling. Product results are filtered to active listings. Some global-marketplace wording should be checked against actual seller coverage before launch. |
| Customer account | `storefront/templates/storefront/account.html` | Removed accidental Markdown fences. Replaced a misleading self-link with an honest “Profile editing is not available yet” state. Security Centre link points to a registered customer security route. Account experience still needs browser verification. |
| Sign in | `storefront/templates/storefront/login.html` | Source contains a complete-looking responsive form and client-side validation. Removed accidental Markdown fences that were being emitted as page text. Server-side login behavior still needs integration testing. |
| Cart | `storefront/templates/storefront/cart.html` | Large responsive cart interface with loading/empty/error handling and JavaScript cart integration hooks. Removed accidental Markdown fences. Backend/API behavior needs runtime verification. |
| Checkout | `storefront/templates/storefront/checkout.html` | Layout is present, but source review found no HTML form around delivery fields and no checkout POST endpoint; the page button navigates to the generic payment page. This is not a verified order-placement flow. Do not treat this screen as production-ready checkout. |
| Payment | `storefront/templates/storefront/payment.html` | Removed accidental Markdown fences. Payment provider and transaction completion must be verified against server-side payment integration before enabling live payment claims. |
| Seller centre | `storefront/templates/storefront/seller_dashboard.html` | Renamed the page title and eyebrow to Enock Shopping Seller Centre so it is not confused with the separate ETG group workspace. |
| Orders | `storefront/templates/storefront/orders.html`, `storefront/static/storefront/js/app.js` | The page shows a loading state and calls the existing `loadOrdersPage()` API flow. Real authenticated order retrieval still needs runtime verification. |
| Wishlist | `storefront/templates/storefront/wishlist.html`, `storefront/static/storefront/js/app.js` | Restored the complete 1,394-line wishlist interface after finding that the file had been truncated to 17 lines. Added page adapters for catalogue-backed display, local removal, clear and add-to-cart actions. Wishlist membership is browser-local, not account-synchronised. |

## Changes made in this pass

1. Removed literal Markdown code fences from cart, login, checkout, payment and account templates.
2. Added a keyboard-accessible “Skip to main content” link to the shared marketplace layout.
3. Renamed seller dashboard branding to Enock Shopping Seller Centre, keeping it distinct from the ETG group workspace.
4. Restored the full wishlist page after identifying accidental truncation; aligned its primary colors with the marketplace palette.
5. Connected wishlist page actions to the existing local wishlist/cart state in `app.js`.
6. Added regression tests in `storefront/test_ui_quality.py` for skip links, template fences, seller branding, product detail accessibility, wishlist states and the account page's profile navigation.
7. Added an Enock Shopping local-storage owner marker. Cart and wishlist state is cleared when the browser switches between guest and signed-in marketplace identities, including successful sign-out; other tabs refresh account state when the owner marker changes. Guest shopping data is not silently merged into another customer's account.

## Known gaps and release gates

- Run Django checks, template rendering tests and the full test suite in Codespaces or CI; no test result is claimed by this document.
- Verify the host-specific URL routing and template names against the two-app host configuration.
- Complete browser checks at narrow mobile, tablet and desktop widths, including keyboard-only navigation and screen-reader labels.
- Review product cards, seller directory/storefront, customer account, order history and seller dashboard in a browser at mobile and desktop widths.
- Product photos are not yet connected to catalogue records. `GeneralMediaAsset.AssetType.PRODUCT_IMAGE` and the private quarantine, malware-scan, moderation and release services already exist, but `Product` has no media relationship and the current retrieval service is authenticated owner/staff-only. Do not expose quarantine objects or create public image URLs. Next implementation must add a validated product-to-released-media association, verify seller ownership and product status, and add a narrowly scoped public delivery path that serves only released, approved, malware-scan-clean product images with safe content headers. Keep admin/API/seller uploads disabled until these gates and durable object storage are verified.
- Cart and wishlist remain browser-local, not server-synchronised. Identity switching clears the previous local state for privacy; implement protected server-side cart/wishlist persistence before offering cross-device sync.
- Connect checkout to a real server-side order-creation flow with authoritative stock/price validation, CSRF protection, idempotency and clear pending/confirmed states.
- Keep payment, refunds, wallet and order placement online-only. Never present a redirect or client-side message as proof of payment.
- Verify all marketplace claims (seller coverage, delivery, secure payment availability and product availability) against implemented services.

## Public image fail-closed regression coverage

- Added a service-level regression test proving public delivery rejects malformed quarantine object keys, absolute object keys, non-image content types, pending moderation, malformed SHA-256 metadata and empty files before attempting object-store access.
- This supplements the active-product, release-state, private-object size/checksum and ETag checks. It does not replace live bucket security verification or production monitoring.

## Verification status

- Latest branch commit at this audit update: `26bae6791e35a13e30f94cb2928a79137c7dbed1`.
- GitHub Actions for product-image association model and migration commit `4e760fb826ca464208142ea42deaaab8bc058159`: completed successfully (runs `52071758354` and `52071748628`).
- CI for subsequent seller upload API and target-binding changes is still running; latest push run `52072180312` is in progress. Do not treat earlier successful checks as proof that the newest upload API has passed.
- Live browser screenshots/device verification: pending.
- Real private object-storage, ClamAV worker and production upload configuration: not provisioned or verified in this code change.
- Production deployment or live payment activation: not performed.


## Checkout safety update

- The checkout page is explicitly marked as a preview until a server-side order-creation flow exists.
- The payment navigation button is disabled and no longer redirects customers to the generic payment page.
- The page tells customers that orders cannot currently be placed and no payment will be collected.
- Payment choices remain visual previews only; no payment is initiated by this page.
- Added a regression test for the disabled CTA, customer notice and absence of client-side payment navigation.
- Remaining work before checkout activation: authenticated order creation, server-side price and stock revalidation, inventory reservation, idempotency, delivery validation, payment-provider integration, verified callbacks/webhooks, and clear pending/paid/failed states.


## Product image implementation review

- Confirmed that `integrations.models.GeneralMediaAsset.AssetType.PRODUCT_IMAGE` already exists; do not add a duplicate media category.
- Confirmed that the general-media upload service accepts image categories only after private object-storage configuration, file-size enforcement, content-signature detection, SHA-256 calculation and bucket security verification.
- Confirmed that malware scanning and moderation are separate gates. A clean scan alone does not publish an image; an authorised staff moderation decision and release transition are required.
- Confirmed that the current retrieval service requires authentication and owner/staff access. It is not a public catalogue image endpoint.
- Product model currently has no image or media relation. A future implementation should use a relational association to a released `PRODUCT_IMAGE` asset, enforce seller ownership and active product publication, and create a narrowly scoped public delivery view that never serves quarantine assets. Use fixed safe image content types, `X-Content-Type-Options: nosniff`, conservative cache policy and access-safe object streaming; do not expose bucket keys or general signed URLs.
- Release blocker: `ETG_MEDIA_STORAGE_ENABLED` is off by default and durable object storage plus scanner configuration must be provisioned and verified before seller uploads can be enabled.


## Product detail image-state improvement

- Product detail now labels the current illustration as `Product photo unavailable` and displays `Product photo not available yet`; it no longer leaves visitors to mistake the decorative placeholder for an actual product photograph.
- Added a regression test covering the accessible placeholder label and visible explanation.
- This is an honest fallback only. Real product photos remain blocked on the secure Product-to-released-media association and public delivery workflow described above.


## Product image association foundation

- Added `catalog.ProductImage`, a relational association to the existing `integrations.GeneralMediaAsset`; the asset is one-to-one so a released media object cannot be silently reused across unrelated catalogue listings.
- Association validation requires the existing `PRODUCT_IMAGE` category, released processing state, approved moderation, scan/review/release timestamps, supported JPEG/PNG/WebP content type and the existing private media storage backend.
- Seller-owned products can only use assets owned by that seller account and attached by that same account. Platform-owned products require a staff actor, with an asset owner that is either unset or that staff actor.
- Added a conditional database constraint to permit at most one primary image per product, plus regression tests for valid seller attachment, cross-seller rejection, unreleased-media rejection and staff-only platform product attachment.
- This is a data-model foundation only. It does not enable seller uploads, public image delivery or checkout. Those remain blocked until the upload/scanner/storage lifecycle and public delivery audit path are completed and verified.


## Seller product-image quarantine upload API

- Added authenticated multipart endpoint: `POST /api/catalog/products/<product_id>/images/upload/` with the file field `image`.
- The endpoint is disabled by default through `ETG_PRODUCT_IMAGE_UPLOAD_ENABLED=false`. It also refuses uploads unless both private media storage and general-media malware scanning are enabled.
- Only verified seller accounts can upload, and the product must belong to that seller and already be active. Cross-seller product IDs return not found.
- Accepted files are passed to the existing private general-media quarantine service with the `PRODUCT_IMAGE` asset type and product ownership metadata. The API returns a quarantine asset ID and processing states only; it does not return a storage key or public URL.
- The response explicitly tells the seller that the image is not visible until malware scanning, staff moderation and release finish.
- Added API tests for the default-off switch, missing scanner configuration, unverified seller denial, cross-seller denial and accepted quarantine-only response.
- The feature flag remains off. This repository change does not configure a real object-storage bucket, ClamAV service or background worker, and therefore does not make live uploads operational.


### Upload configuration hardening

- The seller upload endpoint now also requires a non-empty ClamAV scanner host and checks that the configured maximum image size does not exceed the scanner's maximum accepted file size. This avoids accepting images that the configured worker cannot scan.
- Added explicit image/video upload size defaults in settings (5 MiB images, 100 MiB videos); these are limits, not evidence that storage or scanning services are provisioned.
- Added a regression test for a missing scanner host. Uploads remain disabled by default and should stay disabled until the dedicated worker is deployed and its heartbeat/health is monitored.

- Product-image association now also checks the upload's recorded `catalog_product` parent and exact product ID. A seller cannot reuse one released image across different listings, even when they own both products.



## Seller released-image attachment API

- Added authenticated seller endpoint: `POST /api/catalog/products/<product_id>/images/attach/`.
- The seller must be verified and must own the active product.
- The asset must be a released, approved `PRODUCT_IMAGE` uploaded by that same seller for that exact product, with scan, moderation and release timestamps present.
- The endpoint returns only the catalogue association ID and state; it does not expose a storage key or media URL.
- Primary-image selection clears the previous primary association within a database transaction.
- Added API regression tests for successful attachment, cross-product asset denial and unreleased asset denial.
- Public product-image delivery was subsequently added and is described below. The upload feature flag remains off.



## Public product-image delivery security gate

- Added public GET endpoint: `/api/catalog/products/<product_id>/images/<image_id>/`.
- Delivery is limited to an image association whose product is still active.
- Every request rechecks product-image asset type, exact product parent binding, released processing state, approved moderation, scan/moderation/release timestamps, JPEG/PNG/WebP content type, private quarantine storage reference and safe object-key shape.
- Before streaming, the service verifies the private bucket security configuration and compares stored object size and SHA-256 metadata with the database record. It uses a private S3 object stream; it never creates a signed URL or returns a storage key.
- Responses use the recorded allow-listed image content type, inline disposition, short revalidation cache, `nosniff`, no-referrer and sandbox headers.
- The upload feature flag remains disabled. The product detail page now displays the primary released image (or the first released association when no primary is set) through this endpoint, and retains the honest unavailable-photo placeholder when no image association exists. Do not enable live uploads until object storage and the malware-scanning worker are provisioned and verified.


### Product detail image integration

- The public product detail view selects the primary associated image, falling back to the first associated image when no primary image is marked.
- The page renders that image only through the secure public delivery endpoint; it never renders a storage URL or object key.
- Products without an associated released image retain the accessible `Product photo not available yet` placeholder. If a previously released image becomes unavailable or fails to load, the detail page replaces the broken image with the same accessible placeholder.
- Added UI regression coverage for the public image URL, accessible image alt text and placeholder fallback. Added service coverage for active-product/release gates and private-object size/SHA-256/ETag integrity checks.
- CI for these newest changes is still pending; do not treat the implementation as production-verified until the latest workflow runs pass.
