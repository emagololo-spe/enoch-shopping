"""Fail-closed verification for ETG's future private S3-compatible trade vault.

This module verifies bucket controls only. It deliberately provides no upload,
download, public URL or presigned URL operation.
"""
from django.conf import settings
from urllib.parse import urlparse


class PrivateTradeStorageError(Exception):
    """Raised when private trade storage is unavailable or unsafe."""


def storage_configuration():
    enabled = bool(getattr(settings, "ETG_TRADE_STORAGE_ENABLED", False))
    bucket = getattr(settings, "ETG_TRADE_STORAGE_BUCKET", "")
    region = getattr(settings, "ETG_TRADE_STORAGE_REGION", "")
    endpoint = getattr(settings, "ETG_TRADE_STORAGE_ENDPOINT_URL", "")
    parsed_endpoint = urlparse(endpoint) if endpoint else None
    endpoint_valid = not endpoint or bool(
        parsed_endpoint.scheme == "https"
        and parsed_endpoint.hostname
        and not parsed_endpoint.username
        and not parsed_endpoint.password
        and not parsed_endpoint.query
        and not parsed_endpoint.fragment
    )
    configured = bool(enabled and bucket and region and endpoint_valid)
    return {
        "enabled": enabled,
        "configured": configured,
        "bucket_configured": bool(bucket),
        "region_configured": bool(region),
        "endpoint_valid": endpoint_valid,
        "ready": False,
    }


def _build_s3_client():
    import boto3

    kwargs = {
        "region_name": settings.ETG_TRADE_STORAGE_REGION,
    }
    endpoint = settings.ETG_TRADE_STORAGE_ENDPOINT_URL
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    access_key = settings.ETG_TRADE_STORAGE_ACCESS_KEY_ID
    secret_key = settings.ETG_TRADE_STORAGE_SECRET_ACCESS_KEY
    if bool(access_key) != bool(secret_key):
        raise PrivateTradeStorageError("Both storage access-key values must be configured together.")
    if access_key and secret_key:
        kwargs["aws_access_key_id"] = access_key
        kwargs["aws_secret_access_key"] = secret_key
    return boto3.client("s3", **kwargs)


def verify_private_trade_storage(*, client=None):
    """Verify private access, bucket ownership and encryption; fail closed."""
    config = storage_configuration()
    if not config["enabled"]:
        return {**config, "ready": False, "checks": {}, "message": "Private trade storage is disabled."}
    if not config["configured"]:
        return {**config, "ready": False, "checks": {}, "message": "Storage settings are incomplete or the endpoint is not HTTPS."}

    checks = {
        "bucket_reachable": False,
        "public_access_block": False,
        "bucket_owner_enforced": False,
        "encryption_at_rest": False,
    }
    try:
        client = client or _build_s3_client()
        bucket = settings.ETG_TRADE_STORAGE_BUCKET
        client.head_bucket(Bucket=bucket)
        checks["bucket_reachable"] = True

        block = client.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
        checks["public_access_block"] = all(
            block.get(key) is True
            for key in (
                "BlockPublicAcls",
                "IgnorePublicAcls",
                "BlockPublicPolicy",
                "RestrictPublicBuckets",
            )
        )

        ownership = client.get_bucket_ownership_controls(Bucket=bucket)["OwnershipControls"]["Rules"]
        checks["bucket_owner_enforced"] = any(
            rule.get("ObjectOwnership") == "BucketOwnerEnforced"
            for rule in ownership
        )

        rules = client.get_bucket_encryption(Bucket=bucket)["ServerSideEncryptionConfiguration"]["Rules"]
        encryption = [
            rule.get("ApplyServerSideEncryptionByDefault", {})
            for rule in rules
        ]
        algorithms = {item.get("SSEAlgorithm") for item in encryption}
        checks["encryption_at_rest"] = bool(algorithms.intersection({"AES256", "aws:kms"}))
        required_kms_key = getattr(settings, "ETG_TRADE_STORAGE_KMS_KEY_ID", "")
        if required_kms_key:
            checks["encryption_at_rest"] = any(
                item.get("SSEAlgorithm") == "aws:kms"
                and item.get("KMSMasterKeyID") == required_kms_key
                for item in encryption
            )
    except Exception:
        # Provider exceptions can contain endpoints, account details or request
        # metadata. Do not expose them in the staff-facing response.
        return {
            **config,
            "ready": False,
            "checks": checks,
            "message": "Storage verification could not complete. Check provider permissions and bucket settings.",
        }

    ready = all(checks.values())
    return {
        **config,
        "ready": ready,
        "checks": checks,
        "message": (
            "Private bucket controls passed verification."
            if ready else
            "Storage is not approved: every private-access, ownership and encryption check must pass."
        ),
    }
