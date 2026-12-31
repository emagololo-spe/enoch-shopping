# ETG Independent Courier Dispatch

## Implemented foundation

- An approved delivery partner applies through the existing authenticated Enock Shopping account. Approval is not employment and does not create an ETG staff account.
- Authorised Group Owner / Logistics supervisor can publish an eligible processing or picked-up shipment to the independent courier pool.
- Approved active couriers can view the open job board and accept one job.
- Service-area matching is not automated yet: the current board is a controlled technical foundation, not a production-wide offer feed. Logistics must publish only shipments intended for the right operating area until structured zones and eligibility rules are implemented.
- Application approval is a manual ETG review status; automated identity-document and phone verification integrations are not yet connected.
- Acceptance is transactional and protected by a database uniqueness constraint: one active independent job per courier and one job record per shipment.
- A courier who already has an active fleet-driver assignment cannot accept an independent job. A shipment with an active fleet assignment cannot be published or accepted through the independent pool.
- The open board deliberately hides customer and seller addresses and exact GPS coordinates. Exact collection and delivery details are returned only to the courier who accepted that job.
- Job publication and acceptance are recorded in append-only dispatch events.
- Existing fleet dispatch, shipment QR/OTP verification and delivery-proof workflows are not bypassed or replaced.

## API

- `GET /api/shipping/courier/jobs/` — approved courier's open jobs and own active job details.
- `POST /api/shipping/courier/jobs/publish/` — Group Owner or Logistics supervisor publishes `shipment_id`.
- `POST /api/shipping/courier/jobs/{job_id}/accept/` — approved courier accepts the job.

## Not yet implemented / not enabled

This is a dispatch foundation, not a complete courier marketplace. It does not yet:
- let a courier mark collection, transit or delivery complete;
- replace the shipment-bound customer QR plus OTP verification and separate delivery-proof record;
- provide a customer-facing courier identity/live tracking experience;
- calculate or release a courier earnings payable;
- execute MTN MoMo, Airtel Money, bank or other automatic disbursements;
- resolve courier disputes, cancellations, failed delivery or reassignment through a complete workflow.

Courier payout must be a separate Finance-controlled ledger. The delivery charge must be split transparently between courier payable and ETG service income, without reducing seller earnings. A payable can arise only after authenticated order payment and verified delivery. Refund, chargeback, dispute and fraud holds must block payout. Actual automatic payout requires the provider's current disbursement contract, sandbox credentials, verified recipient references, idempotency, authenticated transfer result and reconciliation. No live transfer is enabled.

## Migration and release safety

Migration `shipping.0020_courier_dispatch_job` creates dispatch job and audit-event records. It has not been applied to any database. Run the migration only after confirming an isolated development database; never apply it to production without a verified backup, restore rehearsal and explicit Group Owner approval.
