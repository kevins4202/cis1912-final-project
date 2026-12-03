"""Optional Amazon S3 persistence for SQLite DB snapshots and uploaded profile photos.

When S3_BUCKET is unset (local dev and unit tests), all operations are no-ops and
files stay purely on local disk. When S3_BUCKET is configured in ECS Fargate,
uploaded photos and the SQLite database persist in S3 across container restarts
and redeploys.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from app.db import get_db_path, get_upload_dir

logger = logging.getLogger("hay_or_neigh")

_s3_client = None


def get_s3_bucket() -> str:
    return os.environ.get("S3_BUCKET", "").strip()


def _client():
    global _s3_client
    if _s3_client is None:
        import boto3

        _s3_client = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-east-1"))
    return _s3_client


def restore_db_from_s3() -> bool:
    """Download the persisted SQLite database from S3 on container startup."""
    bucket = get_s3_bucket()
    if not bucket:
        return False

    db_path = Path(get_db_path())
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _client().download_file(bucket, "db/hay_or_neigh.db", str(db_path))
        return True
    except Exception as exc:
        # First boot before any DB snapshot exists in S3
        code = getattr(getattr(exc, "response", None), "get", lambda *_: {})("Error", {}).get("Code", "")
        if code in ("404", "NoSuchKey"):
            return False
        logger.warning("Could not restore DB from S3: %s", exc)
        return False


def sync_db_to_s3() -> None:
    """Upload the latest SQLite database file to S3 after mutations."""
    bucket = get_s3_bucket()
    if not bucket:
        return
    db_path = Path(get_db_path())
    if db_path.is_file():
        _client().upload_file(str(db_path), bucket, "db/hay_or_neigh.db")


def save_upload_bytes(filename: str, raw: bytes, content_type: str) -> None:
    """Write uploaded profile photo to local cache and S3 (if enabled)."""
    out_path = get_upload_dir() / filename
    out_path.write_bytes(raw)

    bucket = get_s3_bucket()
    if bucket:
        _client().put_object(
            Bucket=bucket,
            Key=f"uploads/{filename}",
            Body=raw,
            ContentType=content_type,
        )


def ensure_upload_local(filename: str) -> Path | None:
    """Return local path for an uploaded photo, fetching from S3 if missing locally."""
    file_path = get_upload_dir() / filename
    if file_path.is_file():
        return file_path

    bucket = get_s3_bucket()
    if not bucket:
        return None

    try:
        _client().download_file(bucket, f"uploads/{filename}", str(file_path))
        return file_path if file_path.is_file() else None
    except Exception:
        return None
