# ETG Private Trade Storage — Provisioning Checklist

This checklist prepares a private S3-compatible bucket for later ETG trade-document handling. The current application feature only verifies configuration. It does not upload, download, scan or serve documents.

## 1. Provision the bucket outside the application

- Create a dedicated bucket for ETG trade evidence in the intended region.
- Keep the bucket private; do not enable static website hosting or public object access.
- Set Object Ownership to **Bucket owner enforced** (ACLs disabled).
- Enable all four Block Public Access settings at bucket level:
  - Block public ACLs
  - Ignore public ACLs
  - Block public bucket policies
  - Restrict public buckets
- Configure default server-side encryption with SSE-S3 or SSE-KMS. If ETG configures a KMS key ID, the verifier requires that exact key.
- Use HTTPS for any S3-compatible custom endpoint.
- Review provider versioning, lifecycle, backup and deletion controls against the eventual retention policy before putting real records in the bucket.

## 2. Configure application environment variables

Set these in the hosting provider's secret/environment settings, not in GitHub source files:

| Variable | Purpose |
|---|---|
| `ETG_TRADE_STORAGE_ENABLED` | Keep `false` until provisioned and reviewed |
| `ETG_TRADE_STORAGE_BUCKET` | Dedicated private bucket name |
| `ETG_TRADE_STORAGE_REGION` | Bucket region |
| `ETG_TRADE_STORAGE_ENDPOINT_URL` | Optional HTTPS S3-compatible endpoint; leave empty for AWS |
| `ETG_TRADE_STORAGE_ACCESS_KEY_ID` | Optional key ID; prefer the host's workload/instance role |
| `ETG_TRADE_STORAGE_SECRET_ACCESS_KEY` | Optional secret paired with the key ID |
| `ETG_TRADE_STORAGE_KMS_KEY_ID` | Optional exact KMS key ID/ARN required by the bucket verifier |

Never commit credentials, paste them into issue comments, or enter them in the metadata form. If static credentials are unavoidable, use a dedicated least-privilege service identity and rotate them.

## 3. Permissions required for the current verification action

The identity used by the application must be able to inspect only the configured bucket's:
- bucket reachability (normally `s3:ListBucket` for `HeadBucket`)
- public-access block configuration (`s3:GetBucketPublicAccessBlock`)
- ownership controls (`s3:GetBucketOwnershipControls`)
- default encryption configuration (`s3:GetEncryptionConfiguration`)

Do not grant public ACL, public-policy, or broad account administration permissions. Future upload/retrieval permissions must be designed separately and added only when the upload pipeline, malware quarantine and access audit are ready.

## 4. Verify

1. Keep storage disabled while provisioning.
2. Add the bucket name, region and credentials/role through the hosting provider's environment settings.
3. Enable `ETG_TRADE_STORAGE_ENABLED=true` only after the bucket controls have been reviewed.
4. Open **Business OS → Trade Evidence Register** as an authorised staff member.
5. Run **Verify private bucket controls**.
6. If any check fails, keep storage disabled and correct the bucket/IAM configuration. The application intentionally fails closed.

A successful check proves only that the four configured bucket controls were readable and passed at that moment. It is not a penetration test, malware scan, compliance certification, or authorisation to upload files.

## 5. Before enabling actual documents

A separate implementation and security review is still required for:
- upload size/type validation and content sniffing;
- malware scanning and quarantine before acceptance;
- server-side encryption/key policy and key rotation;
- private object naming and tenant/record-level authorisation;
- short-lived authenticated retrieval (never public URLs);
- immutable access/audit events and staff access review;
- retention, legal hold, deletion and backup lifecycle;
- incident response and recovery testing.

**Current status:** verification only; document transfer is not implemented or enabled.
