"""Object storage (MinIO locally, S3/R2 in prod) via boto3."""

import boto3
from botocore.client import Config

from app.core.config import settings


def _client(endpoint: str):
    # When access keys are provided (MinIO locally, or static IAM creds) use them;
    # when blank, omit them so boto3's default chain — i.e. the ECS task role in
    # production — supplies credentials.
    creds = {}
    if settings.s3_access_key and settings.s3_secret_key:
        creds = {
            "aws_access_key_id": settings.s3_access_key,
            "aws_secret_access_key": settings.s3_secret_key,
        }
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=settings.s3_region,
        config=Config(signature_version="s3v4"),
        **creds,
    )


def presign_upload(key: str, content_type: str, expires: int = 3600) -> str:
    """Presigned PUT URL the browser uses to upload a document version directly."""
    return _client(settings.s3_public_endpoint_url).generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.s3_bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=expires,
    )


def presign_download(key: str, expires: int = 3600) -> str:
    """Presigned GET URL for viewing/downloading a stored version."""
    return _client(settings.s3_public_endpoint_url).generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": key},
        ExpiresIn=expires,
    )


def get_object_bytes(key: str) -> bytes:
    """Fetch object content (server-side, e.g. for text extraction)."""
    resp = _client(settings.s3_endpoint_url).get_object(Bucket=settings.s3_bucket, Key=key)
    return resp["Body"].read()


def put_bytes(key: str, data: bytes, content_type: str | None = None) -> None:
    """Store bytes server-side (e.g. an emailed attachment)."""
    extra = {"ContentType": content_type} if content_type else {}
    _client(settings.s3_endpoint_url).put_object(
        Bucket=settings.s3_bucket, Key=key, Body=data, **extra
    )
