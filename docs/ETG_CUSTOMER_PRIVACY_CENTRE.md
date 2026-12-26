# ETG Customer Privacy Centre

## Customer-facing capability

Signed-in customers can open `/account/privacy/` to submit and track a request relating to:
- Access to their personal information.
- A portable copy of their information.
- Correction of inaccurate information.
- Account or data deletion.
- Restriction or objection to a use of information.
- A privacy concern.

Each submission is tied to the authenticated account, receives a reference number and starts in RECEIVED status. Customers can view only their own requests. A customer can withdraw a request through the portal only while it remains newly received; requests already under review must be discussed with ETG Support.

## ETG staff workflow

Authorised staff review requests through Django Admin under Customer data rights requests. Staff can assign a responsible reviewer, update the status and add an internal note. Status/note changes append an immutable event with the acting staff account, previous and new status, note and timestamp. The event register is read-only.

## Important processing boundary

This is a secure request-intake and tracking workflow, not an automatic data-export or account-erasure engine. Submitting an access, portability or deletion request does not expose a data archive, delete an account, erase an order, alter a payment, or remove a trade-evidence record. Those actions require a separate verified, approved and auditable fulfilment process.

ETG must assess identity, scope, legal and contractual retention requirements, fraud/security needs, financial records, disputes and legal holds before deciding a request. A request may require clarification, be partially fulfilled, or be declined where justified. Staff should communicate the decision through the approved support process.

## Customer safety and data minimisation

- Never ask customers to submit passwords, OTPs, payment-card security codes or authentication secrets in the request description.
- Keep internal staff notes out of the customer-facing request history.
- Do not email personal data exports as ordinary attachments or expose public file URLs.
- Confirm requester identity before disclosing or changing personal information.
- Keep access to the staff request register limited to authorised staff and review permissions periodically.
- Establish customer-facing privacy notices, response targets, appeal/escalation and applicable local-law procedures before production launch.

## Hosting and deployment

No external service or new package is required for this workflow. The migration must be applied through the normal approved deployment process. No production migration or account deletion has been performed as part of this development.
