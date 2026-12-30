# ETG Seller Appeal Evidence Security

## Scope

Seller Centre can attach private supporting evidence to an existing open seller appeal. This is not a public media feature and does not publish evidence as a product image or advertising asset.

## Upload boundary

- Accepted file signatures: PDF, JPEG, PNG and WebP. Browser-provided MIME type and filename are not trusted.
- Default maximum size: 10 MiB, configurable through `ETG_SELLER_EVIDENCE_MAX_BYTES`.
- Storage uses generated opaque keys under the private `media-quarantine/` prefix. Original filenames are not persisted.
- Uploads use the existing general-media quarantine adapter and separate media queue, not the trade-evidence queue.
- The object is recorded as `seller_evidence`, owned by the seller account and linked to the appeal.
- Upload is fail-closed when private media storage is disabled, incompletely configured or fails its bucket security checks.

## Malware scan and retrieval

- New files enter `queued` state and are not downloadable.
- The existing `process_general_media_scans` worker scans the private object with ClamAV and verifies the recorded size and SHA-256.
- Only an asset with a recorded clean scan can pass the seller evidence retrieval service.
- Retrieval rechecks private bucket controls, object size, SHA-256 metadata and detected content type, then streams the file as an attachment with no-store and nosniff headers.
- No public URL, signed URL, direct bucket URL or browser preview is provided.
- Scan clean does not release the file for public use. Seller evidence remains a private case attachment; it does not use the general-media moderation/release flow.

## Authorisation and audit

- Seller can retrieve only evidence attached to their own appeal.
- Group Owner can retrieve evidence for any seller case.
- A Shopping supervisor can retrieve evidence only while currently assigned as that seller's investigator.
- Other staff, other sellers and anonymous users are denied.
- Evidence upload, metadata and each successful download are recorded in append-only application audit models. The private object key is never shown in the UI.
- The investigator's findings remain advisory; evidence access does not grant authority to change seller status.

## Operational configuration

The implementation is disabled until the existing general-media private S3-compatible storage is configured and verified, and the separate general-media ClamAV worker is enabled and running. Relevant settings include:

- `ETG_MEDIA_STORAGE_ENABLED`
- `ETG_MEDIA_STORAGE_BUCKET`
- `ETG_MEDIA_STORAGE_REGION`
- `ETG_MEDIA_STORAGE_ENDPOINT_URL`
- paired `ETG_MEDIA_STORAGE_ACCESS_KEY_ID` / `ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY` or approved workload identity
- `ETG_MEDIA_SCAN_ENABLED`
- `ETG_MEDIA_SCAN_CLAMAV_HOST`, `ETG_MEDIA_SCAN_CLAMAV_PORT`
- `ETG_MEDIA_SCAN_MAX_BYTES`
- `ETG_SELLER_EVIDENCE_MAX_BYTES`

Keep all switches off until a dedicated private bucket has block-public-access enabled, bucket-owner-enforced ownership, server-side encryption, least-privilege identity, backup/lifecycle policy and verified ClamAV connectivity. Never place credentials in source control or chat.

## Known limitations and next gates

- This implementation does not provision a bucket, scanner or worker, and does not enable production uploads.
- No evidence retention period, legal hold or deletion approval policy has been approved yet; no automatic evidence deletion is implemented.
- No document OCR, AI extraction, image preview or external email/SMS notifications are enabled.
- Evidence upload is currently available for existing submitted/in-review appeals. It does not replace the seller onboarding application workflow.
- CI, migration consistency, browser/device testing, storage integration testing against a real isolated bucket, malware-positive sample testing, restore testing and independent security review must pass before enabling the feature.
- Never upload passwords, PINs, OTPs or full payment credentials as evidence.

## Follow-up safeguards

- Investigator evidence retrieval rechecks the investigator's current explicit Shopping supervisor division group on every download; removing that role immediately removes access.
- Investigators can access evidence only for currently submitted or in-review appeals. Group Owner and the seller retain access to their own case evidence history.
- Seller Centre hides the upload form unless both general-media private storage and malware scanning feature switches are enabled. This UI gate is not a substitute for verifying the bucket and confirming the worker is healthy.

- Each evidence record is bound to the exact seller appeal and seller-owned media asset; mismatched seller/appeal/asset references are rejected by model validation.
- Investigator access is revalidated against the current Shopping supervisor group on every request. Closed-appeal evidence is no longer available to the investigator through that assignment.
