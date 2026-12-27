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
- Add real product media support: the Product model currently has no image field, so product detail currently displays an intentional placeholder rather than a product photograph.
- Cart and wishlist remain browser-local, not server-synchronised. Identity switching clears the previous local state for privacy; implement protected server-side cart/wishlist persistence before offering cross-device sync.
- Connect checkout to a real server-side order-creation flow with authoritative stock/price validation, CSRF protection, idempotency and clear pending/confirmed states.
- Keep payment, refunds, wallet and order placement online-only. Never present a redirect or client-side message as proof of payment.
- Verify all marketplace claims (seller coverage, delivery, secure payment availability and product availability) against implemented services.

## Verification status

- Source edits committed to GitHub: yes.
- Automated tests executed in this environment: no.
- GitHub Actions on the earlier audit commit: Django system and migration checks passed; the full suite ran 691 tests and failed one UI regression test because the account template still rendered two literal Markdown fences. The current branch account template has been re-fetched and verified to contain zero fences, and a regression test now checks that the profile card does not link back to itself. The later account/storage commits have not yet received a completed CI result.
- Live browser screenshots/device verification: pending.
- Production deployment or live payment activation: not performed.


## Checkout safety update

- The checkout page is explicitly marked as a preview until a server-side order-creation flow exists.
- The payment navigation button is disabled and no longer redirects customers to the generic payment page.
- The page tells customers that orders cannot currently be placed and no payment will be collected.
- Payment choices remain visual previews only; no payment is initiated by this page.
- Added a regression test for the disabled CTA, customer notice and absence of client-side payment navigation.
- Remaining work before checkout activation: authenticated order creation, server-side price and stock revalidation, inventory reservation, idempotency, delivery validation, payment-provider integration, verified callbacks/webhooks, and clear pending/paid/failed states.
