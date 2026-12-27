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
| Customer account | `storefront/templates/storefront/account.html` | Removed accidental Markdown fences. Account experience still needs runtime verification and data binding checks. |
| Sign in | `storefront/templates/storefront/login.html` | Source contains a complete-looking responsive form and client-side validation. Removed accidental Markdown fences that were being emitted as page text. Server-side login behavior still needs integration testing. |
| Cart | `storefront/templates/storefront/cart.html` | Large responsive cart interface with loading/empty/error handling and JavaScript cart integration hooks. Removed accidental Markdown fences. Backend/API behavior needs runtime verification. |
| Checkout | `storefront/templates/storefront/checkout.html` | Layout is present, but source review found no HTML form around delivery fields and no checkout POST endpoint; the page button navigates to the generic payment page. This is not a verified order-placement flow. Do not treat this screen as production-ready checkout. |
| Payment | `storefront/templates/storefront/payment.html` | Removed accidental Markdown fences. Payment provider and transaction completion must be verified against server-side payment integration before enabling live payment claims. |
| Seller centre | `storefront/templates/storefront/seller_dashboard.html` | Renamed the page title and eyebrow to Enock Shopping Seller Centre so it is not confused with the separate ETG group workspace. |
| Orders and wishlist | `storefront/templates/storefront/orders.html`, `storefront/templates/storefront/wishlist.html` | Orders page is currently a compact loading placeholder that depends on JavaScript/API completion; wishlist needs deeper runtime review. |
| Seller/customer account, product detail, order history | Not fully audited in this pass | Pending review. |

## Changes made in this pass

1. Removed literal Markdown code fences from cart, login, checkout, payment and account templates.
2. Added a keyboard-accessible “Skip to main content” link to the shared marketplace layout.
3. Renamed seller dashboard branding to Enock Shopping Seller Centre, keeping it distinct from the ETG group workspace.
4. Added regression tests in `storefront/test_ui_quality.py` for the skip link and absence of Markdown fences on core storefront routes, including the account page.

## Known gaps and release gates

- Run Django checks, template rendering tests and the full test suite in Codespaces or CI; no test result is claimed by this document.
- Verify the host-specific URL routing and template names against the two-app host configuration.
- Complete browser checks at narrow mobile, tablet and desktop widths, including keyboard-only navigation and screen-reader labels.
- Review product cards, product details, seller directory/storefront, customer account, order history, wishlist and seller dashboard.
- Connect checkout to a real server-side order-creation flow with authoritative stock/price validation, CSRF protection, idempotency and clear pending/confirmed states.
- Keep payment, refunds, wallet and order placement online-only. Never present a redirect or client-side message as proof of payment.
- Verify all marketplace claims (seller coverage, delivery, secure payment availability and product availability) against implemented services.

## Verification status

- Source edits committed to GitHub: yes.
- Automated tests executed in this environment: no.
- GitHub Actions result checked after the final UI commits: pending.
- Live browser screenshots/device verification: pending.
- Production deployment or live payment activation: not performed.
