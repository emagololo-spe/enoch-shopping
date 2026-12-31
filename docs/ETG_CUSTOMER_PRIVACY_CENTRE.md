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

Authorised staff review requests through Django Admin under Customer data rights requests. Staff can assign a responsible reviewer, update the status and add an internal note. Status/note changes append an immutable event with the acting staff account, previous and new status, note and timestamp. A status change also creates a customer in-app notification. The event register is read-only. Staff can use /business-os/privacy-requests/ to view open, unassigned, ageing and completed counts, and filter the queue by status or assignment.

## Important processing boundary

This is a secure request-intake and tracking workflow, not an automatic data-export or account-erasure engine. Submitting an access, portability or deletion request does not expose a data archive, delete an account, erase an order, alter a payment, or remove a trade-evidence record. Those actions require a separate verified, approved and auditable fulfilment process.

ETG must assess identity, scope, legal and contractual retention requirements, fraud/security needs, financial records, disputes and legal holds before deciding a request. A request may require clarification, be partially fulfilled, or be declined where justified. Staff should communicate the decision through the approved support process. In-app notifications are created on receipt and on staff status changes. Notification text contains only the request reference and a safe status/action message; it never copies the customer's description or internal staff notes. Email and SMS delivery are not enabled by this milestone.

## Customer safety and data minimisation

- Never ask customers to submit passwords, OTPs, payment-card security codes or authentication secrets in the request description.
- Keep internal staff notes out of the customer-facing request history.
- Do not email personal data exports as ordinary attachments or expose public file URLs.
- Confirm requester identity before disclosing or changing personal information.
- Keep access to the staff request register limited to authorised staff and review permissions periodically.
- Establish customer-facing privacy notices, response targets, appeal/escalation and applicable local-law procedures before production launch.

## Hosting and deployment

No external service or new package is required for this workflow. The migration must be applied through the normal approved deployment process. No production migration or account deletion has been performed as part of this development.


## Notifications and operational queue

- Customer submissions create an in-app account notification linked to the privacy request.
- Staff status changes create a second in-app notification; status-only messages are deliberately used for requests needing information, completion and rejection.
- Notifications use the existing ETG Notifications model and authenticated notification API. They are account-scoped and do not expose request details to other customers.
- The staff queue at /business-os/privacy-requests/ is restricted to staff and reports open, unassigned, over-seven-day and completed counts. It supports status and assignment filters and links to the protected Django Admin review record.
- The seven-day figure is an internal ageing indicator only, not a statutory deadline or legal conclusion. No response-time promise is made.
- Email/SMS providers, scheduled escalation, legal response targets and actual request fulfilment remain unconfigured or pending.


## Unified customer communications

Customers can open the Customer Communication Centre at /support/communications/. It combines their own support requests, privacy requests and unread notification count. The underlying support and privacy records remain access-controlled by their respective account ownership checks.

Support ticket creation notifies the requester. Staff replies and ticket status changes notify the requester; customer replies notify the assigned agent when an assignment exists. Notification messages contain ticket reference and status/event only, not the text of private conversations. The existing support ticket detail page remains the secure place to read and write conversation messages.

This is in-app notification delivery only. Email/SMS, real-time chat, attachments and automated service-level escalations are not enabled.
