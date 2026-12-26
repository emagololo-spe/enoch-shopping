# ETG General Media Quarantine and Malware Scanning

## Status
Phase 1 database foundation committed; upload, storage, scanning, release and deployment remain disabled. The migration is committed but has not been run against any database.

## Existing foundation
ETG already has a private trade-evidence scanning pipeline:
- `integrations/trade_uploads.py` writes bounded, signature-checked uploads to a generated private `quarantine/` object key.
- `integrations/clamav_scanner.py` streams files to ClamAV using INSTREAM and returns a SHA-256 digest, byte count, and clean/infected result.
- `integrations/management/commands/process_trade_evidence_scans.py` consumes a database queue in a private background worker, verifies the stored size and checksum, and fails closed.
- `integrations/trade_scanning.py` records trusted scan outcomes and append-only scan events.
- `docs/ETG_MALWARE_SCAN_WORKER.md` documents the operational prerequisites.

This pipeline is trade-evidence-specific. It must not be repurposed by changing its record model or allowing advertising records to enter the trade-evidence queue. Trade documents and advertising assets have different access, retention, review, and publication rules.

## General-media target architecture
Build a separate general-media quarantine domain while reusing only carefully extracted, domain-neutral scanner and storage primitives where that reduces duplication.

1. **Upload intake**
   - Apply request-size, file-size, signature, and content-type checks before accepting a file.
   - Generate opaque object keys server-side; never use a supplied filename as a storage path.
   - Write only to a private quarantine location.
   - Calculate SHA-256 and actual byte count while streaming.
   - Do not return a public or signed download URL.

2. **Queue and scan state**
   - Maintain a media-specific database record and append-only scan event history.
   - Suggested states: `quarantined`, `queued`, `scanning`, `clean`, `infected`, `error`, `released`, `rejected`.
   - A pending, missing, timed-out, or failed scanner result is never considered clean.
   - Claim jobs with row locks; recover stale leases; make retries bounded and observable.
   - Verify object size and SHA-256 after retrieving the private object and after scanning.

3. **Release and publication**
   - Clean scan is necessary but not sufficient for publication.
   - Require the asset owner's workflow approval and any product-specific moderation.
   - Release to approved private storage or a controlled delivery layer only after scan and policy checks.
   - Public delivery must verify the parent object's publication state; never infer permission from a clean scan alone.
   - Revoke access when an asset is rejected, withdrawn, or its parent object is unpublished.

4. **Access, privacy, and audit**
   - Keep quarantine objects private and inaccessible to customers and ordinary staff.
   - Authorise every retrieval against the owning record and role.
   - Store scanner name/version, opaque scan reference, result, digest, size, and timestamps; do not log file contents, secrets, or private object URLs.
   - Preserve append-only scan events and record release/rejection actions.
   - Define retention and deletion approval separately for advertising, seller product images, profile media, and trade evidence.

5. **Operations**
   - Run scanning as a private background worker, not in the upload request.
   - Keep ClamAV reachable only over a private network; monitor daemon health and signature freshness.
   - Fail closed if storage or scanner health checks fail.
   - Add bounded concurrency, queue-age alerts, retry limits, and operator runbooks.
   - Provision cloud bucket, scanner, worker and network only after cost/security review and explicit deployment approval.

## Initial integration scope
Prioritise advertising assets (banner image, video file, thumbnail, sponsorship logo) because upload validation has just been added. Keep the current JPEG/PNG/WebP and MP4/WebM format checks and size limits as the intake layer. Then assess catalog/product images and user profile media. Trade evidence remains on its existing isolated pipeline.

## Implemented foundation — 2026-12-26
- Added GeneralMediaAsset and GeneralMediaScanEvent in integrations/models.py with dedicated migration 0013_general_media_quarantine.py.
- Records include media category, storage backend alias, private quarantine key, SHA-256, content type, byte count, scan and moderation states, scan metadata, owner/creator, optional parent reference and timestamps.
- New records default to private quarantine and pending moderation. Model validation rejects keys outside media-quarantine/, malformed checksums, zero-byte assets, moderation approval before a clean scan, and release without a clean scan timestamp, separate approval and release timestamp.
- Scan events are append-only and contain content-minimised scan outcome, opaque reference, checksum, byte count and timestamps.
- Added regression tests for default state, private-key validation, moderation gate, release gate and append-only scan events.
- This is a data-model foundation only: no upload code writes these records, no scanner processes them, and no media is released.

## Required implementation sequence
1. Add a private quarantine storage adapter with generated keys, bounded streaming, checksum and content-type metadata.
3. Extract or reuse a domain-neutral ClamAV streaming client without coupling general media to trade-evidence models or settings.
4. Add a media-specific background worker with atomic claims, stale-job recovery, bounded retries, and fail-closed results.
5. Route new advertising uploads through quarantine; keep them unavailable for display until scan and moderation pass.
6. Add an explicit release service and authorised delivery path; no direct bucket URLs.
7. Add tests for clean, infected, scanner unavailable, malformed, oversized, checksum mismatch, stale lease, duplicate job, unauthorised access, rejected asset, and successful release.
8. Add staff visibility for queue health and asset status without exposing private object keys, customer data, or scan internals.
9. Document provider setup, operational monitoring, retention, incident response, and rollback.
10. Run full CI and security review before enabling any production feature switch.

## Acceptance criteria
- No unscanned or scan-error file can be served.
- No customer can access another customer's quarantined asset.
- A clean scan alone cannot publish an asset.
- Scanner outage leaves uploads quarantined and clearly pending/failed, never approved.
- Duplicate jobs cannot create conflicting release states.
- Staff actions and scan outcomes are auditable.
- Existing trade-evidence isolation and behaviour remain intact.
- No production service, bucket, secret, or feature switch is changed without explicit approval.

## Current non-goals
- No production deployment or service provisioning.
- No enabling `ETG_TRADE_SCAN_ENABLED`, `ETG_TRADE_STORAGE_ENABLED`, or advertising media scanning.
- No public bucket, public object ACL, or permanent public URL.
- No automatic deletion of customer uploads.


## Phase 2 — trusted scan-result state transition (2026-12-26)
- Added integrations/general_media_scanning.py with a transaction-protected result recorder for a currently claimed GeneralMediaAsset.
- Only internal code can call this service; no HTTP endpoint is exposed.
- Scanner outcomes are restricted to clean, infected or error. The service requires a bounded scanner name, opaque scan reference, valid SHA-256 and positive byte count.
- The asset must still be in scanning state, preventing replay or duplicate results from overwriting a completed scan.
- The service compares scanned checksum and byte count to upload metadata. Any mismatch becomes an audited error state, never clean.
- A clean result leaves moderation pending; it cannot publish or release the file.
- Added tests for clean matching results, checksum and size mismatches, infected outcomes, pending moderation and duplicate-result rejection.
- This service records results only; it does not claim a file was scanned unless a future trusted worker actually invokes it.


## Phase 3 — private general-media quarantine storage (2026-12-26)
- Added integrations/general_media_storage.py with a separate general-media S3-compatible storage adapter; it does not reuse trade-evidence bucket settings or models.
- Storage is fail-closed unless ETG_MEDIA_STORAGE_ENABLED is true and bucket, region, endpoint and paired credentials/workload identity are valid.
- Before writing, the adapter verifies bucket reachability, all four public-access-block controls, BucketOwnerEnforced ownership and server-side encryption.
- Uploads are streamed with bounded sizes (default 5 MiB images, 100 MiB videos), SHA-256 is calculated during streaming, and content type is derived from file signatures rather than browser MIME type or filename.
- Only allow-listed image/video asset types are accepted. Objects use generated media-quarantine/ keys, application/octet-stream content type and attachment disposition; no public or signed URL is generated.
- A database record is created as queued/pending only after the private object write succeeds. If record creation fails, the adapter attempts to remove the orphaned object and rejects the upload.
- Tests cover disabled-by-default behaviour, valid private image upload, failed bucket verification and signature-based content detection.
- The adapter is not yet connected to advertising forms/API/admin, and no scanner worker or release path exists. The existing feature switch remains off by default.


## Phase 4 — separate general-media ClamAV queue worker (2026-12-26)
- Added `integrations/management/commands/process_general_media_scans.py`, separate from the trade-evidence worker and using the shared ClamAV INSTREAM client only.
- Added independent opt-in settings: ETG_MEDIA_SCAN_ENABLED, ETG_MEDIA_SCAN_CLAMAV_HOST/PORT, ETG_MEDIA_SCAN_TIMEOUT_SECONDS, ETG_MEDIA_SCAN_MAX_BYTES, ETG_MEDIA_SCAN_POLL_SECONDS and ETG_MEDIA_SCAN_MAX_ATTEMPTS. All safe defaults are disabled/empty or bounded values.
- Worker startup requires both general-media scan and general-media private storage switches, a healthy ClamAV PING, a configured private storage client, and verified bucket public-access block, ownership and encryption controls.
- Claims queue items under database row locks, increments attempt counts, streams private objects to ClamAV, verifies object length plus scanner-returned SHA-256/size, closes object streams and records clean/infected/error results through the trusted transition service.
- Scanner/storage errors become ERROR, never CLEAN. Clean results remain pending moderation. Stale scans are retried only within the configured attempt cap; exhausted scans become ERROR with an audit event.
- Added worker tests for disabled startup, queue claiming, clean-but-unapproved results, scanner failure and stale-attempt exhaustion.
- Worker is not deployed or running. No scanner host, credentials, bucket or feature switch has been configured. CI must verify the latest commit before this phase is marked passed.


## Phase 5 — moderation decisions and release gate (2026-12-26)
- Added moderator identity, timestamp and bounded note fields to GeneralMediaAsset, plus append-only GeneralMediaModerationEvent records for approval, rejection and release.
- Added `integrations/general_media_moderation.py` with transaction-protected services. Only authenticated staff can act; approval requires a completed CLEAN scan; rejection requires a reason; release requires both clean scan and recorded approval.
- Rejected assets move to terminal REJECTED state. Scanning, already released and rejected assets cannot be moderated again through this service.
- Release changes workflow state only. It does not make a public URL, generate a signed URL, copy the object to a public bucket or expose a download endpoint. A separate controlled delivery design is still required.
- Added migration 0014 and tests for customer denial, scan gate, rejection reason, release gate and append-only audit.
- No moderation HTTP endpoint or staff UI exists yet; services are internal only. Do not connect public advertising delivery until authorised retrieval and parent-record linkage are implemented.


## Phase 6 — staff moderation centre and API
- Added a staff-only Business OS screen with bounded status filtering and approve/reject/release forms.
- Added a staff-only queue API (maximum 100 records) and action API. Responses omit object keys, backend names, filenames, URLs and file contents.
- Rejection reason and approval/release gates remain enforced by the transactional moderation services; audit events remain append-only.
- This phase still does not implement media retrieval or publication. A released status is an internal workflow state only.
- Tests cover staff-only access, safe metadata, API limits and action gating. Current-head CI must pass before this phase is marked verified.


## Phase 7 — authenticated retrieval gate
- Added append-only access audit records for general media.
- Retrieval service checks asset ownership/staff authorisation, RELEASED status, approved moderation, scan/review/release timestamps, expected storage backend and private key prefix.
- Re-verifies private bucket protections and validates stored object size and SHA-256 metadata before streaming.
- Authenticated retrieval route streams a generic attachment with private no-store caching and security headers. No signed URL or public link is created.
- Public delivery, video byte-range support, advertising/marketplace integration and CDN delivery remain out of scope until separately designed and tested.
- Migration 0015 creates access audit records. CI is required before marking this phase verified.


## Phase 8 — advertising record association foundation (2026-12-26)
- Added nullable, one-to-one protected links from Banner, VideoAd (video and thumbnail separately), and Sponsorship (logo) to GeneralMediaAsset.
- Legacy FileField/ImageField values remain unchanged and nullable links preserve all existing adverts. No files were moved and no old creative was assumed to have been scanned.
- Database PROTECT relationships prevent deletion of a quarantine asset while an advertising record references it; one-to-one constraints prevent reuse of the same asset in the same creative slot across multiple records.
- Advertiser-facing DRF serializers mark all new association fields read-only. Advertisers cannot attach an arbitrary asset ID or bypass the quarantine workflow.
- The association is groundwork only: no upload form/API/admin routing, no automatic parent linking, no public ad delivery, and no campaign activation change. A separate trusted staff/service integration must attach the exact asset type after private upload, and publication must independently verify scan, moderation, campaign and billing state.
- Migration 0004 depends on integrations 0015 and advertising 0003. It adds only nullable relations; existing database rows are preserved.
- Tests cover legacy compatibility, link protection, unique association and API read-only fields. CI is required before marking the phase verified.


## Phase 9 — trusted advertising attachment service (2026-12-26)
- Added `advertising/general_media.py` with a fixed allow-list for banner image, video file, video thumbnail and sponsorship logo slots. Callers cannot select arbitrary models or model fields.
- Attachment checks actor authentication and owner/staff authority; staff may act on an advertiser's behalf but the media asset must still belong to that advertiser.
- Checks exact asset category, image/video content-type family, private quarantine backend and key prefix, and rejects infected, rejected or failed-scan assets.
- Banner/video creatives may only be changed while their campaign is draft or rejected and the creative is inactive. Sponsorship logos may only be changed while the sponsorship is inactive.
- Prevents reassignment of an asset already linked to a different parent, and prevents silent replacement of an existing media slot. The association and parent metadata update in one database transaction.
- Attachment does not approve, release, publish or serve the file. Queued assets remain unavailable to customers; scan and moderation are still separate gates.
- Added tests for owner permissions, staff ownership boundary, wrong media type/category, infected asset rejection, campaign/creative state, parent mismatch and replacement restrictions.
- This service is an internal trusted primitive only; no advertiser endpoint or upload form calls it yet. CI must pass on the latest branch head before this phase is verified.


### Phase 10 — owner-scoped attachment API (2026-12-26)
- Added authenticated `attach-media` actions to Banner, VideoAd and Sponsorship API viewsets.
- Advertisers can attach only media they own to their own draft/rejected campaign creative; the API viewset scopes records to the authenticated advertiser and the service independently verifies ownership.
- Video ads accept only the explicit `video_file` or `thumbnail` slots. Banner and sponsorship slots are fixed by the endpoint.
- API response contains only creative ID, asset ID and safe processing/moderation states. It omits private storage keys and URLs.
- The response clearly states that the asset remains private. The endpoint does not upload, scan, approve, release, activate or publish media.
- Added tests for successful owner-scoped attachment, cross-advertiser denial, safe response fields and all four advertising media slots.
- New upload intake and public delivery remain separate work.


### Phase 11 — advertising upload intake API (2026-12-26)
- Added authenticated `upload-media` actions for Banner, VideoAd and Sponsorship records. Uploads use multipart field `file`; video ads additionally require the explicit `video_file` or `thumbnail` slot.
- New uploads are accepted only when both `ETG_MEDIA_STORAGE_ENABLED` and `ETG_MEDIA_SCAN_ENABLED` are enabled. Otherwise the endpoint returns HTTP 503 and confirms no file was accepted.
- Uploads are streamed through the existing private storage adapter, which enforces configured byte limits, derives content type from file signatures, hashes content, verifies private-bucket controls and stores only generated quarantine keys.
- Asset ownership is assigned to the authenticated advertiser. The upload action then attaches the asset through the trusted service; asset IDs supplied by advertisers are not accepted by this upload route.
- Success returns HTTP 202 and safe asset status only. No storage key, filename, signed URL or public URL is returned.
- If an unexpected association conflict occurs after the private object is stored, the asset remains quarantined and unserved; it is not silently deleted.
- Added tests for disabled-by-default fail-closed behaviour and mocked successful private upload/attachment. Actual cloud storage and scanner integration remain dependent on operator provisioning and configuration.
- No feature switch was enabled and no production bucket or worker was provisioned.


### Phase 12 — publication safety gate for attached media (2026-12-26)
- Phase 12 introduced temporary fail-closed publication guards while public delivery was absent. Phase 13 supersedes those blanket guards: activation now permits only fully RELEASED + APPROVED assets with complete scan/review evidence, and active sponsorships can be listed because their linked logos resolve through the controlled delivery route.
- Legacy-only creatives continue to use their existing FileField values. Linked quarantine media never falls back to the legacy file URL.


### Phase 13 — controlled public advertising-media delivery (2026-12-26)
- Added advertising/general_media_delivery.py. Public delivery is resolved through a fixed creative-type/slot allow-list and the creative's relation; callers cannot request an arbitrary GeneralMediaAsset ID.
- Banner and video delivery requires an active creative, active campaign, campaign date window, paid invoice and verified payment timestamp. Sponsorship logo delivery requires an active sponsorship within its own date window.
- Every request rechecks RELEASED processing state, APPROVED moderation, scan identity/reference and timestamps, moderator identity, release timestamp, exact asset category, allow-listed MIME type, private backend and generated quarantine-key prefix.
- The adapter verifies private bucket controls, object byte count, SHA-256 and signature-derived content-type metadata. A missing ETag or integrity mismatch fails closed; the object is fetched with IfMatch and streamed by the application.
- Added an anonymous public route at /advertising/media/<creative_type>/<creative_id>/<slot>/. It streams inline with nosniff, no-referrer, sandbox CSP and private no-store caching; no public/signed object URL is generated. Single HTTP byte-range requests are supported for video delivery (closed, open-ended and suffix ranges); multiple ranges and image ranges are rejected. The endpoint returns 206 and Content-Range for valid video ranges. Unsatisfiable or unsupported ranges return HTTP 416 with Content-Range: bytes */<asset-size>. View-level tests now cover 206/416 headers and stream cleanup; browser/device and real object-store playback validation remain follow-up work.
- Added append-only GeneralMediaPublicAccessEvent audit records that do not require a logged-in user. Migration 0016 creates this audit table.
- Banner, video and sponsorship serializers now substitute controlled delivery paths for legacy FileField URLs whenever a quarantine asset is linked.
- Campaign activation now permits linked assets only after all linked media is RELEASED + APPROVED with complete scan/review/release evidence. Sponsorship active listings include linked records, whose logos resolve through the controlled route.
- Automated tests cover released delivery, anonymous access audit, unreleased rejection, missing ETag, checksum mismatch, paused campaign, unknown creative and wrong slot.
- The public delivery path is application-streamed, not CDN-optimised. Storage/scanning switches remain off by default; no bucket, scanner, worker, production migration or deployment was enabled. Full CI is required before this phase is marked verified.

### Phase 14 — Advertising media access audit centre
- Added a staff-only, read-only audit page at /business-os/advertising/media-audit/.
- Staff can filter by known creative type and media slot, view aggregate counts and inspect the latest 100 delivery events.
- The interface deliberately excludes IP addresses, user agents, customer identities, object keys, checksums, file content and storage URLs.
- A shortcut is available from the ETG Business OS. Access is restricted to authenticated staff.
- The page does not alter or delete audit events and does not provide exports or retention controls.

