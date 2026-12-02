"""Generate short-lived read URLs for private media objects."""
from app.core.config import settings


def private_media_url(object_key: str | None, expires_in: int = 900) -> str | None:
    if not object_key:
        return None
    if object_key.startswith(("https://", "http://")):
        return object_key if object_key.startswith("https://") else None
    if not settings.AWS_S3_BUCKET_NAME:
        return None
    try:
        import boto3
        client = boto3.client("s3", region_name=settings.AWS_REGION)
        return client.generate_presigned_url(
            "get_object", Params={"Bucket": settings.AWS_S3_BUCKET_NAME, "Key": object_key},
            ExpiresIn=max(60, min(expires_in, 3600)),
        )
    except Exception:
        return None
