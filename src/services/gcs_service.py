"""
Google Cloud Storage Service
Handles file uploads and GCS bucket operations.
Extracted from restate_worker.py for reusability.
"""

import os
import logging
from typing import Optional
from google.cloud import storage
from google.oauth2 import service_account
from src.config.secrets import get_secrets_config

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# GCS Configuration
# ============================================================================

# Load secrets configuration
_secrets = get_secrets_config()

SERVICE_ACCOUNT_FILE = _secrets.CLOUD_STORAGE_SERVICE_ACCOUNT_FILE
BUCKET_NAME = _secrets.CLOUD_STORAGE_BUCKET_NAME
ENVIRONMENT = _secrets.ENVIRONMENT

# ============================================================================
# GCS Client Management
# ============================================================================

_gcs_client = None


def get_gcs_client():
    """
    Get or create a GCS client using service account credentials.

    Returns:
        google.cloud.storage.Client: Authenticated GCS client

    Raises:
        RuntimeError: If SERVICE_ACCOUNT_FILE or BUCKET_NAME is not configured
    """
    global _gcs_client

    if _gcs_client is not None:
        return _gcs_client

    if not SERVICE_ACCOUNT_FILE:
        raise RuntimeError("CLOUD_STORAGE_SERVICE_ACCOUNT_FILE environment variable not set")

    if not BUCKET_NAME:
        raise RuntimeError("CLOUD_STORAGE_BUCKET_NAME environment variable not set")

    if not os.path.exists(SERVICE_ACCOUNT_FILE):
        raise RuntimeError(f"Service account file not found: {SERVICE_ACCOUNT_FILE}")

    try:
        _gcs_client = storage.Client.from_service_account_json(SERVICE_ACCOUNT_FILE)
        logger.info(f"[GCS] Client initialized successfully (bucket: {BUCKET_NAME})")
        return _gcs_client
    except Exception as e:
        logger.error(f"[GCS] Failed to initialize client: {e}")
        raise RuntimeError(f"Failed to initialize GCS client: {e}")


# ============================================================================
# GCS Upload Functions
# ============================================================================

def upload_to_gcs(
        local_path: str,
        destination_blob_path: str,
        make_public: bool = True,
        content_type: Optional[str] = None
) -> Optional[str]:
    """
    Upload a file to Google Cloud Storage.

    Args:
        local_path: Path to the local file to upload
        destination_blob_path: Destination path in GCS (relative to bucket)
        make_public: Whether to make the blob publicly accessible (default: True)
        content_type: MIME type of the file (optional)

    Returns:
        str: Public URL of the uploaded file (if make_public=True)
        str: GCS URI (gs://bucket/path) if make_public=False
        None: If upload fails

    Raises:
        FileNotFoundError: If local file doesn't exist
        RuntimeError: If GCS client initialization fails
    """
    # Validate input
    if not os.path.exists(local_path):
        raise FileNotFoundError(f"Local file not found: {local_path}")

    try:
        # Get GCS client
        client = get_gcs_client()
        bucket = client.bucket(BUCKET_NAME)

        # Construct final blob name with environment prefix
        final_blob_name = f"{ENVIRONMENT}/{destination_blob_path}"

        logger.info(f"[GCS] Uploading {local_path} → {final_blob_name}")

        # Create blob and upload
        blob = bucket.blob(final_blob_name)

        # Set content type if provided
        if content_type:
            blob.content_type = content_type

        # Upload file
        blob.upload_from_filename(local_path)

        logger.info(f"[GCS] Upload complete: {final_blob_name}")

        # Make public if requested
        if make_public:
            blob.make_public()
            public_url = blob.public_url
            logger.info(f"[GCS] File is now public: {public_url}")
            return public_url
        else:
            gcs_uri = f"gs://{BUCKET_NAME}/{final_blob_name}"
            logger.info(f"[GCS] File uploaded (private): {gcs_uri}")
            return gcs_uri

    except FileNotFoundError:
        raise
    except Exception as e:
        logger.error(f"[GCS] Upload failed for {local_path}: {e}")
        return None


def upload_to_gcs_with_retry(
        local_path: str,
        destination_blob_path: str,
        make_public: bool = True,
        content_type: Optional[str] = None,
        max_retries: int = 3
) -> Optional[str]:
    """
    Upload a file to GCS with retry logic on transient failures.

    Args:
        local_path: Path to the local file to upload
        destination_blob_path: Destination path in GCS
        make_public: Whether to make the blob publicly accessible
        content_type: MIME type of the file (optional)
        max_retries: Maximum number of retry attempts (default: 3)

    Returns:
        str: Public/GCS URL if successful, None if all retries fail
    """
    import time

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"[GCS] Upload attempt {attempt}/{max_retries}: {destination_blob_path}")
            result = upload_to_gcs(
                local_path,
                destination_blob_path,
                make_public=make_public,
                content_type=content_type
            )
            if result:
                return result
        except FileNotFoundError:
            # Don't retry if file doesn't exist
            logger.error(f"[GCS] File not found: {local_path}")
            raise
        except Exception as e:
            logger.warning(f"[GCS] Attempt {attempt} failed: {e}")
            if attempt < max_retries:
                wait_time = 2 ** attempt  # Exponential backoff: 2s, 4s, 8s
                logger.info(f"[GCS] Retrying in {wait_time}s...")
                time.sleep(wait_time)

    logger.error(f"[GCS] All {max_retries} upload attempts failed for {destination_blob_path}")
    return None


# ============================================================================
# GCS Metadata Functions
# ============================================================================

def get_blob_info(blob_path: str) -> Optional[dict]:
    """
    Get metadata about a blob in GCS.

    Args:
        blob_path: Path to the blob in GCS (relative to bucket)

    Returns:
        dict: Blob metadata (name, size, created, updated, content_type, etc.)
        None: If blob doesn't exist or error occurs
    """
    try:
        client = get_gcs_client()
        bucket = client.bucket(BUCKET_NAME)
        final_blob_name = f"{ENVIRONMENT}/{blob_path}"
        blob = bucket.get_blob(final_blob_name)

        if not blob:
            logger.warning(f"[GCS] Blob not found: {final_blob_name}")
            return None

        return {
            "name": blob.name,
            "size": blob.size,
            "created": blob.time_created,
            "updated": blob.updated,
            "content_type": blob.content_type,
            "public_url": blob.public_url if blob.public_url else None,
            "is_public": True in [r.role for r in blob.acl.get_entities() if r.role == 'READER']
        }

    except Exception as e:
        logger.error(f"[GCS] Failed to get blob info for {blob_path}: {e}")
        return None


def delete_blob(blob_path: str) -> bool:
    """
    Delete a blob from GCS.

    Args:
        blob_path: Path to the blob in GCS (relative to bucket)

    Returns:
        bool: True if deleted successfully, False otherwise
    """
    try:
        client = get_gcs_client()
        bucket = client.bucket(BUCKET_NAME)
        final_blob_name = f"{ENVIRONMENT}/{blob_path}"

        bucket.delete_blob(final_blob_name)
        logger.info(f"[GCS] Blob deleted: {final_blob_name}")
        return True

    except Exception as e:
        logger.error(f"[GCS] Failed to delete blob {blob_path}: {e}")
        return False


# ============================================================================
# Initialization
# ============================================================================

def initialize():
    """Initialize GCS service and validate configuration."""
    logger.info("[GCS] Initializing Google Cloud Storage service...")

    try:
        client = get_gcs_client()
        logger.info(f"[GCS] Service initialized successfully")
        logger.info(f"[GCS] Bucket: {BUCKET_NAME}")
        logger.info(f"[GCS] Environment: {ENVIRONMENT}")
        return True
    except Exception as e:
        logger.error(f"[GCS] Initialization failed: {e}")
        return False


if __name__ == "__main__":
    # Test the module
    import sys

    logging.basicConfig(level=logging.INFO)

    print("Google Cloud Storage Service Test")
    print("-" * 50)

    try:
        if initialize():
            print("✅ GCS service initialized successfully")
            print(f"Bucket: {BUCKET_NAME}")
            print(f"Environment: {ENVIRONMENT}")
        else:
            print("❌ GCS service initialization failed")
            sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
