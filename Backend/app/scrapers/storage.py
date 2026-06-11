"""
Document storage — uploads scraped PDFs to S3 (or saves locally in dev mode).
Naming convention: {county}/{reference_id}/{doc_type}_{timestamp}.pdf
"""
from __future__ import annotations

import os
from pathlib import Path
from datetime import datetime

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from loguru import logger

from app.core.config import get_settings

settings = get_settings()


def upload_document(local_path: str, county: str, reference_id: str, doc_type: str) -> str:
    """
    Upload a PDF to S3 and return the S3 key.
    Falls back to returning the local path in dev mode (no AWS keys configured).

    Returns:
        S3 key like  "Travis/POA-2026-12345/DOT_20240315_103200.pdf"
        or local path if in dev mode.
    """
    if not settings.aws_access_key_id or settings.aws_access_key_id == "your_access_key":
        logger.warning(f"[Storage] AWS not configured — keeping local file: {local_path}")
        return local_path

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    s3_key = f"{county}/{reference_id}/{doc_type}_{ts}.pdf"

    try:
        s3 = boto3.client(
            "s3",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )
        s3.upload_file(
            local_path,
            settings.aws_s3_bucket,
            s3_key,
            ExtraArgs={"ContentType": "application/pdf"},
        )
        logger.info(f"[Storage] Uploaded → s3://{settings.aws_s3_bucket}/{s3_key}")

        # Remove temp local file after successful upload
        try:
            os.remove(local_path)
        except OSError:
            pass

        return s3_key

    except (BotoCoreError, ClientError) as e:
        logger.error(f"[Storage] S3 upload failed: {e}")
        return local_path


def get_document_url(s3_key: str, expires_seconds: int = 3600) -> str:
    """Generate a pre-signed URL for downloading a document."""
    if not s3_key.startswith("s3://") and not s3_key.startswith("/"):
        try:
            s3 = boto3.client(
                "s3",
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )
            return s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": settings.aws_s3_bucket, "Key": s3_key},
                ExpiresIn=expires_seconds,
            )
        except Exception as e:
            logger.error(f"[Storage] Pre-sign failed: {e}")
    return s3_key
