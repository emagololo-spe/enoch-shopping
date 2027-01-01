# Enock Shopping voice ordering

## Customer flow
1. The signed-in customer opens `/api/cart/voice/`.
2. The customer presses **Speak** and says a product name, or types it.
3. Speech recognition only fills the search field. The customer presses **Search products**.
4. The server searches the existing public catalogue gateway. Only active listings in active categories from platform-owned or verified sellers are returned.
5. The customer reviews product name, seller, currency, price and stock.
6. Pressing **Add to cart** explicitly confirms the selected product and quantity. The server rechecks listing status, category status, seller verification and stock under a database transaction.
7. The customer reviews the cart and proceeds through the existing checkout/payment flow separately.

## Endpoints
- `GET /api/cart/voice/` — authenticated voice ordering page.
- `POST /api/cart/voice/search/` — authenticated, rate-limited public catalogue search.
- `POST /api/cart/voice/add-to-cart/` — authenticated, rate-limited cart mutation. Requires `confirm_add_to_cart: true`, product ID and quantity (1–99).

All endpoints use the signed-in customer's identity. The cart endpoint can only modify that customer's cart. Requests are CSRF-protected by the normal Django middleware and audited through `AgentGatewayAuditEvent`.

## Safety boundaries
- Voice is an input method, not identity verification or payment approval.
- Speech recognition never auto-searches, adds items, places orders or pays.
- Adding to cart requires a deliberate button press and explicit server-side confirmation field.
- The feature never creates orders, charges a payment method, initiates transfers, changes delivery addresses or releases seller payouts.
- Checkout and payment remain on the existing customer-controlled flow.
- No microphone recording is uploaded or stored by this page; the browser/device speech service may process audio under its own terms.
- Browser support and speech recognition language availability vary by device. If speech recognition is unavailable, typed search remains available.

## Local test
```bash
python manage.py check
python manage.py test cart.test_voice_ordering
```

This code has been added to a feature branch. Tests must pass in CI and on a real supported browser/device before the feature is treated as production-ready. Payment-provider, checkout, delivery and live deployment behavior are intentionally unchanged.
