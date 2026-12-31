# ETG Domain Registration Plan

**Status:** Planned — no domain has been purchased or reserved.

## Naming and structure

The parent brand is **ELEVATE TECHNOLOGIES GROUP (ETG)**. Register one parent domain in the organisation's control, then create DNS subdomains:

- `etg.<parent-domain>` — ETG group platform and Business OS.
- `shop.<parent-domain>` — Enock Shopping marketplace.
- Future optional addresses: `mail.<parent-domain>`, `api.<parent-domain>`, and product-specific subdomains, only when operationally needed.

## Candidate names to check (not availability-confirmed)

1. `elevatetechnologiesgroup.com` — closest match to the official parent brand.
2. `enocktechnologies.com` — shorter and connected to the founder's established project identity.
3. `etg.<available-extension>` — shortest, but only use if the extension and name are clear and credible internationally.

Do not advertise, print, or configure production DNS using a candidate until the registrar confirms availability and the owner approves the exact spelling.

## Extension recommendation

Prefer **.com** for the parent if the exact name is available at a sustainable renewal price. It is familiar internationally and supports the group's stated global direction. Consider securing the matching **.ug** or **.co.ug** later as a defensive/local identity if the budget allows. Do not buy multiple domains before the main name is confirmed and affordable.

## Registrar checks

Compare at least two providers and confirm the full first-year and renewal price, taxes, DNS management, domain transfer policy, account recovery, and that the registrant/owner details will be under the organisation's control. Enable registrar account two-factor authentication and auto-renew only when a reliable payment method is available. Keep recovery email and phone current.

Indicative public prices observed on 2026-12-27 (prices can change and are not endorsements):

- Generation Solutions lists .com at UGX 60,000/year and .ug at UGX 90,000/year, registered in the organisation's name: https://generationsolutions.ug/services/domain-registration-uganda/
- Hi-Tech Hosting lists .com at UGX 56,500 registration and UGX 80,000 renewal/year, before taxes: https://hitechwebhosting.com/ug-en/domain-pricing
- .UG Registry lists .ug and .co.ug at USD 25/year: https://registry.co.ug/

These are indicative listing prices, not confirmed checkout quotations. Compare renewal prices, not just first-year promotions. Verify current availability and final amount before payment.

## Ownership and security requirements

- Register the domain using the organisation's controlled email and legal/administrative details, not a developer or hosting provider's personal account.
- Keep registrar access separate from ordinary ETG and marketplace user accounts.
- Enable 2FA, store recovery codes securely, and maintain at least two authorised recovery contacts where supported.
- Keep DNS records documented. Use separate DNS records for ETG and Shopping, both pointing to the approved hosting target.
- Do not publish DNS records or configure Render custom domains until the owner approves the domain and deployment window.
- Do not set a shared parent-domain Django session cookie. ETG and Shopping sessions must remain host-only.

## Registration workflow

1. Agree on the exact primary domain candidate.
2. Check availability and compare renewal prices at two registrars.
3. Confirm the account/registrant will be controlled by ETG.
4. Owner purchases and secures the domain directly.
5. Record the registered domain and DNS provider in the deployment runbook.
6. Owner approves the two subdomains and Render custom-domain setup.
7. Configure and test host-only sessions, CSRF, PWA manifests, service-worker scopes and HTTPS for both origins.

## Current decision

Proceed with development using environment-variable placeholders. No specific domain string is selected, no availability is claimed, and no purchase or production DNS change is authorised.
