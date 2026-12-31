# ETG Reference Dashboard Image — Exact Visual Inventory

**Authority:** The user-confirmed dashboard image uploaded on 2026-12-25 is the master visual and feature specification. This inventory supplements `ETG_IMAGE_DASHBOARD_PARITY_CHECKLIST.md`; it does not replace it.

**Acceptance rule:** Preserve every named item and visible section below. A feature may be implemented in stages, but it must remain represented in the product and progress records. Never simulate live status, provider connections, balances, growth, news, streams or AI availability.

## A. Page composition

- Desktop composition: slim full-width top header, dark left navigation rail, central dashboard workspace, right-side information rail, bottom news/vision strip and trust footer.
- Responsive equivalent: all content and actions must remain reachable on mobile and tablet; no desktop-only feature may disappear silently.
- Visual language: ETG blue/navy identity, bright blue primary actions, white/light cards, rounded corners, clear iconography, compact high-contrast typography and distinct division-card colours. Use the repository's approved brand tokens and accessible contrast rather than hardcoding inaccessible colours.

## B. Top header — preserve every item

1. ETG globe emblem, ETG wordmark and “Global Technology Conglomerate” descriptor.
2. Company name: “ENOCK TECHNOLOGIES GROUP (ETG)”.
3. Tagline: “Building Technology. Connecting Africa. Empowering the World.”
4. Global service search field (“Search ETG services…”).
5. Notification bell with a real unread count.
6. Messages shortcut with a real unread count.
7. User avatar/photo slot.
8. Signed-in user's display name.
9. Membership tier label (“Premium Partner” in the reference; show only when earned/assigned).
10. Profile dropdown/action menu.

## C. Left navigation — preserve order and destinations

1. Dashboard
2. Marketplace
3. Business OS
4. Global TV & Radio (LIVE label only when a real authorised stream is live)
5. Live Streaming
6. Education
7. Services
8. International Trade
9. ETG Global Connect
10. AI Assistant
11. Finance & Payments
12. Orders & Delivery
13. Messages (real unread badge)
14. Notifications (real unread badge)
15. Settings
16. Help & Support
17. Join ETG Premium / Upgrade Now

Apply role-based permissions and mobile navigation without removing a destination from the overall product.

## D. Top dashboard summary row — all five cards

1. Total Sales — currency-aware, permission-aware, time-bounded sales aggregate and comparison.
2. Total Customers — distinct customer aggregate.
3. Active Partners — verified active partner aggregate with a documented definition.
4. Available Balance — reconciled withdrawable balance and a Withdraw action subject to eligibility, confirmation, audit and payout controls.
5. Date and local time — actual current date/time with the relevant user timezone (reference displays EAT).

All monetary values, counts and percentage changes must come from authoritative data. Provide honest loading, empty and unavailable states; never copy the reference's sample figures into production.

## E. Main hero banner

- ETG Global emblem/brand artwork.
- “ENOCK TECHNOLOGIES GROUP (ETG)”.
- “A Global Digital Ecosystem”.
- “Shop • Trade • Learn • Watch • Earn • Innovate”.
- “Explore ETG Universe” action.
- Four supporting points: Global Reach; Smart Solutions; Real Opportunities; Together Stronger.
- Artwork showing a connected global digital ecosystem. Use licensed or original assets.

## F. Division/product tiles — all ten pictured cards

1. ETG Marketplace — “Buy • Sell • Trade”.
2. ETG Business OS — “Manage • Grow • Scale”.
3. ETG Education — “Learn • Certify • Advance”.
4. ETG Services — “Hire • Get Services”.
5. ETG Media & Entertainment — “Watch • Listen • Enjoy”.
6. ETG Global TV & Radio — “Live • Broadcast”.
7. ETG Music & Video — “Stream • Create • Share”.
8. ETG Global Connect — “Link • Integrate • Share”.
9. Partner Network — “Collaborate • Earn”.
10. ETG Global Trade — “Import • Export • Expand”.

The wider 14-division ETG strategy remains in scope too; the ten cards above are the exact cards visible in this image. Do not mistake the pictured card count for the full company division count.

## G. Right information rail

### Global TV & Radio panel
- Panel title and conditional LIVE status.
- Featured broadcast/player area.
- Featured programme/station title.
- Station shortcuts shown in the image: BBC, CNN, Al Jazeera, DW and France 24.
- “View All TV Stations” destination.
- Use lawful, authorised streams/embeds and links; no fabricated live player or status.

### Commission Overview panel
- “Your Commission” amount.
- Percentage change/comparison.
- Agreement/commission-rate status (reference shows an approved 8% agreement).
- Progress indicator.
- “View Details” destination.
- Show the signed-in user's own ledger and actual agreement only; never hardcode the sample amount, rate, growth or progress.

## H. ETG Global Connect — Universal Integration Hub

- Section title and explanatory subtitle.
- Actual connection-health status control (reference says “All Connected”; never display this unless every represented connection is genuinely healthy).
- Global network artwork.
- Provider/category tiles exactly represented:
  - LinkedIn
  - Facebook
  - Instagram
  - YouTube
  - TikTok
  - X
  - WhatsApp
  - Telegram
  - Zoom
  - Microsoft Teams
  - Google
  - Microsoft
  - Shopify
  - WooCommerce
  - Salesforce
  - PayPal
  - Stripe
  - GitHub
  - More…
- “Manage Your Connections” action.
- Secure consent, scoped permissions, token storage, health/error state, disconnect/revoke and audit history are required. A logo is not evidence of a live integration.

## I. Quick Actions — all six

1. Create Store
2. Post Content
3. Start Live
4. Join Meeting
5. Check Orders
6. View Reports

Each action must lead to a real permission-checked workflow or be visibly marked unavailable/planned. No decorative dead buttons.

## J. ETG AI Assistant panel

- Assistant title and genuine Online/Offline health indicator.
- Assistant avatar/illustration.
- Contextual greeting (“Hello Enock!” is sample copy; use the signed-in user's display name where appropriate).
- Welcome/help prompt.
- Suggested actions: Find products; Business advice; Watch TV; Learn skills.
- Message input and send action.
- Secure, permission-aware, rate-limited assistant workflow. Do not show Online or claim AI capability until a configured service is healthy.

## K. Bottom news and vision strip

### Latest News & Updates
- Section title and “View All”.
- Three content cards as pictured:
  1. ETG Expands Global Partnerships — verified announcements only.
  2. Learn with ETG Education — link to the learning catalogue.
  3. Grow Your Business — link to business tools/services.
- Each card has an appropriate image, headline and concise summary. Do not fabricate company news.

### ETG Worldwide Vision
- Global map/connected-world artwork.
- “ETG Worldwide Vision”.
- “A smarter, connected and prosperous world”.
- “Join ETG Today” action.

## L. Footer trust strip — all four commitments

1. Secure & Reliable — “Your data is protected”.
2. Global Reach — “Local to Worldwide”.
3. 24/7 Support — “We are here to help”.
4. Trusted Partners — “Grow together”.
5. Closing brand line: “ETG — Building a Smarter, Connected and Prosperous World”.

Security, global reach, support coverage and partner claims must be substantiated by real policies, controls, service coverage and verified partners. Do not promise 24/7 staffed support until it exists.

## M. Cross-cutting implementation and release controls

- Every visible label, icon, badge, panel, card, CTA, navigation destination, status and footer commitment above is in scope.
- Provide desktop/tablet/mobile layouts, keyboard support, accessible labels, readable contrast and loading/empty/error states.
- Enforce customer/seller/staff/partner/creator/admin permissions server-side.
- Uganda-first localisation (UGX and EAT), designed for multiple currencies, countries, languages, tax rules and timezones.
- Protect accounts, secrets, integrations, payments, user data and audit history.
- Financial amounts must be ledger-backed and reconciled; payout actions must be idempotent and provider-verified.
- Live streams, external TV channels, OAuth integrations, AI, payments, meetings, support coverage and partner logos remain dependent on authorised providers and credentials.
- Update the companion parity checklist and `ETG_MASTER_PROGRESS.md` whenever implementation status changes.
- No production deployment, production database migration or merge to `main` without the user's explicit approval.

## N. Truthful status snapshot at creation

This file records requirements, not a claim of completion. Existing repository foundations include marketplace, seller workspaces, orders, commission/payment foundations, messaging, notifications and logistics operations. The pictured full dashboard experience and many external/provider-dependent capabilities remain partial, planned or dependent on integration. Consult the companion parity checklist and latest CI evidence for current implementation status.
