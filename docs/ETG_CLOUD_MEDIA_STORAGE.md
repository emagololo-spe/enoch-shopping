# ETG Cloud Media Storage

## Purpose

Keep application source code in GitHub and store uploaded media in an S3-compatible object-storage service. This avoids repository growth and avoids relying on an ephemeral application filesystem.

## Storage separation

- **Application source:** GitHub (Django code, templates, tests, migrations, requirements and documentation).
- **Static assets:** built by Django `collectstatic` and served through WhiteNoise/CDN.
- **General media:** a dedicated object-storage bucket for application uploads such as campaign media and future marketplace images.
- **Trade evidence:** a separate private bucket governed by `ETG_PRIVATE_STORAGE_SETUP.md`. Do not combine customer-facing media and sensitive trade evidence in one bucket.
- **Business records:** PostgreSQL stores metadata and relationships, not the binary media itself.

## Current implementation

- General media storage remains disabled by default with `ETG_MEDIA_STORAGE_ENABLED=false`.
- When enabled, Django's default FileField/ImageField storage uses the S3-compatible `storages.backends.s3.S3Storage` backend.
- The bucket is configured with no object ACL (`default_acl=None`); do not make the bucket public.
- Media URLs use short-lived signed requests (five minutes). This protects objects from unauthenticated long-term links, but a signed URL is a bearer link while it remains valid. Do not put sensitive documents in general media fields.
- File overwrite is disabled to reduce accidental replacement.
- Custom S3-compatible endpoints must use HTTPS.
- Static files continue using WhiteNoise and are not sent to the media bucket.
- The dependency is listed in `requirements.txt` for hosting builds. Storage remains inactive until all required environment settings are supplied and the bucket is provisioned.

## Required environment variables

| Variable | Purpose |
|---|---|
| `ETG_MEDIA_STORAGE_ENABLED` | Enable only after provisioning and testing |
| `ETG_MEDIA_STORAGE_BUCKET` | Dedicated general-media bucket |
| `ETG_MEDIA_STORAGE_REGION` | Bucket region |
| `ETG_MEDIA_STORAGE_ENDPOINT_URL` | Optional HTTPS S3-compatible endpoint |
| `ETG_MEDIA_STORAGE_ACCESS_KEY_ID` | Optional least-privilege key ID |
| `ETG_MEDIA_STORAGE_SECRET_ACCESS_KEY` | Optional secret; use a host workload role where possible |

Set secrets only in the hosting provider's secret manager. Never commit real credentials.

## Bucket and identity requirements before activation

1. Create a dedicated bucket with public access blocked and bucket-owner-enforced object ownership.
2. Enable default server-side encryption and versioning or another recoverable-deletion strategy.
3. Use a dedicated least-privilege identity limited to this bucket. Grant only the object operations required by the application; do not grant account-wide administration.
4. Set lifecycle rules for incomplete multipart uploads and reviewed retention/cleanup needs.
5. Confirm backup and restore behavior, storage region, data residency and provider costs.
6. Test upload, download, overwrite protection, deletion, signed URL expiry, and provider outage handling in a non-production bucket.
7. Confirm that current application upload forms validate file size, extension and actual content. Add malware scanning/quarantine before enabling sensitive or user-supplied document workflows.

## Migration and activation safeguards

- Do not enable the feature until a bucket has been provisioned and tested.
- Do not automatically copy or delete files from the repository's existing `media/` directory. First map each file to its database record and confirm its intended owner and visibility.
- Keep existing local files untouched during initial rollout.
- Use a dry-run inventory and checksum comparison before any bulk copy.
- Do not run a bulk migration or production activation without explicit owner approval.
- Rollback means setting `ETG_MEDIA_STORAGE_ENABLED=false` only after confirming no new uploads have been written exclusively to the bucket; otherwise preserve and reconcile those objects first.

## Known limitations

- This is a storage-backend foundation, not a complete media-management service.
- No bucket has been provisioned or connected.
- No media has been migrated.
- Product image fields, upload validation, image transformations, malware scanning for general uploads, CDN delivery and storage usage dashboards require separate implementation.
- Existing advertising uploads and any other FileFields will use the configured default media storage when the feature is enabled. Review every FileField before activation.
- Signed URLs are not a substitute for record-level authorisation. Sensitive trade evidence must continue using its separate private storage workflow.

## Status

**Implemented in code:** configurable, disabled-by-default S3-compatible default media storage; HTTPS endpoint validation; bucket/region validation; paired-credential validation; private signed URLs; no-overwrite behaviour; static/media separation.

**Not yet activated:** bucket provisioning, credentials/workload role, provider verification, existing-file migration, upload security review and production activation.


## Storage Management Centre

The first read-only management view is available at `/business-os/storage/` to staff with Infrastructure Viewer access (or the existing global-admin/superuser policy). It inventories database references to configured FileField/ImageField fields across installed Django apps. Local filesystem file sizes are measured with a 5,000-reference per-request scan cap; missing local files are counted. The page does not show filenames, paths, signed URLs, object contents, customer identities or storage credentials. Remote object sizes and provider costs are not queried because per-object network scans are unsuitable for a dashboard; connect provider-level metrics before presenting remote capacity or cost as facts. No upload, delete, migration or activation action is provided.


## Advertising upload validation — initial controls

Advertising creative uploads now pass through shared content checks before they are accepted by advertiser forms, REST serializers and the Django admin forms. Images are decoded and verified by Pillow and limited to JPEG/PNG/WebP, 5 MB and 40 million pixels. Video uploads are limited to MP4/WebM container signatures and 100 MB. The request-body ceiling defaults to 120 MiB and the in-memory upload threshold defaults to 2.5 MiB; values can be set with `ETG_MAX_REQUEST_BODY_BYTES` and `ETG_UPLOAD_MEMORY_THRESHOLD_BYTES`. These checks are not malware scanning, do not fully decode videos, and do not quarantine files. Configure Render/proxy request limits consistently. Keep untrusted media out of public delivery until a malware-scanning/quarantine workflow is implemented.
