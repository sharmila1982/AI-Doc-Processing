"""
Restate Service Integration Module
Handles all Restate workflow orchestration and integration.
Extracted from app2.py for reusability and modularity.
"""

import os
import json
import logging
from typing import Optional, Dict, Any
import httpx
from src.config.secrets import get_secrets_config

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# Restate Configuration
# ============================================================================

# Load secrets configuration
_secrets = get_secrets_config()

AI_TOKEN = _secrets.AI_API_TOKEN
ORDER_SAVE_URL = _secrets.ORDER_SAVE_URL
TRACK_ORDER_URL = _secrets.TRACK_ORDER_URL
PROCESS_ORDER_URL = _secrets.PROCESS_ORDER_URL
RESTATE_AUTH_TOKEN = _secrets.RESTATE_AUTH_TOKEN

# Validate required configuration
if not AI_TOKEN:
    logger.warning("[Restate] AI_API_TOKEN not configured")

if not PROCESS_ORDER_URL:
    logger.warning("[Restate] PROCESS_ORDER_URL not configured")


# ============================================================================
# Restate Headers & Client Helpers
# ============================================================================

def get_AI_headers() -> Dict[str, str]:
    """
    Get headers for AI API requests.

    Returns:
        dict: Headers with Bearer token and content-type
    """
    return {
        "Authorization": f"Bearer {AI_TOKEN}",
        "Content-Type": "application/json"
    }


def get_restate_headers() -> Dict[str, str]:
    """
    Get headers for Restate API requests.

    Returns:
        dict: Headers with optional Bearer token
    """
    headers = {"Content-Type": "application/json"}
    if RESTATE_AUTH_TOKEN:
        headers["Authorization"] = f"Bearer {RESTATE_AUTH_TOKEN}"
    return headers


# ============================================================================
# Order Processing Functions
# ============================================================================

async def queue_document_upload(
        filename: str,
        local_filepath: str,
        account_name: str,
        organization_code: str,
        warehouse_code: str,
        account_code: str,
        organization_id: str,
        file_content_type: Optional[str] = None,
        auto_customer_order_no: bool = False,
        channel: str = "ui",
        email_ref_id: Optional[int] = None,
        shipper_domain: Optional[str] = None,
        carrier_domain: Optional[str] = None,
        timeout: float = 60.0
) -> bool:
    """
    Queue a document upload for processing via Restate.
    Fire-and-forget async operation.

    Args:
        filename: Final filename of the uploaded file
        local_filepath: Path to the locally saved file
        account_name: Account name
        organization_code: Organization code
        warehouse_code: Warehouse code
        account_code: Account code
        organization_id: Organization ID
        file_content_type: MIME type of the file (optional)
        auto_customer_order_no: Whether to auto-generate customer order number
        channel: Source channel (ui, email, etc.) - default: "ui"
        email_ref_id: Email request ID if from email channel (optional)
        shipper_domain: Shipper domain if from email channel (optional)
        carrier_domain: Carrier domain if from email channel (optional)
        timeout: Request timeout in seconds (default: 60)

    Returns:
        bool: True if queued successfully, False otherwise
    """
    if not PROCESS_ORDER_URL:
        logger.error("[Restate] PROCESS_ORDER_URL not configured")
        return False

    try:
        # Create payload for Restate
        # Validate email_ref_id: convert 0 or invalid values to None
        normalized_email_ref_id = email_ref_id if (email_ref_id is not None and email_ref_id > 0) else None
        
        payload = {
            "filename": filename,
            "local_filepath": local_filepath,
            "account_name": account_name,
            "organization_code": organization_code,
            "warehouse_code": warehouse_code,
            "account_code": account_code,
            "organization_id": organization_id,
            "file_content_type": file_content_type,
            "auto_customer_order_no": auto_customer_order_no,
            "channel": channel,
            "email_ref_id": normalized_email_ref_id,
            "shipper_domain": shipper_domain if shipper_domain else None,
            "carrier_domain": carrier_domain if carrier_domain else None
}

        headers = get_restate_headers()

        logger.info(f"[Restate] Queuing document upload: {filename}")

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                PROCESS_ORDER_URL,
                json=payload,
                headers=headers
            )

        if response.status_code in (200, 201, 202):
            logger.info(f"[Restate] Document queued successfully: {filename}")
            return True
        else:
            logger.warning(
                f"[Restate] Failed to queue document: {filename} "
                f"(status: {response.status_code})"
            )
            return False

    except Exception as e:
        logger.error(f"[Restate] Error queuing document upload: {e}")
        return False


# ============================================================================
# Order Status & Tracking Functions
# ============================================================================

async def save_extracted_order(
        extracted_data: Dict[str, Any],
        timeout: float = 20.0
) -> Optional[str]:
    """
    Save extracted order data to AI.

    Args:
        extracted_data: Extracted order information as dictionary
        timeout: Request timeout in seconds (default: 20)

    Returns:
        str: ackId from the response if successful, None otherwise
    """
    if not ORDER_SAVE_URL:
        logger.error("[Restate] ORDER_SAVE_URL not configured")
        return None

    if not AI_TOKEN:
        logger.error("[Restate] AI_TOKEN not configured")
        return None

    try:
        headers = get_AI_headers()

        logger.info("[Restate] Saving extracted order data")

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                ORDER_SAVE_URL,
                json=extracted_data,
                headers=headers
            )

        if response.status_code not in (200, 201):
            logger.error(
                f"[Restate] Save failed (status: {response.status_code}): "
                f"{response.text}"
            )
            return None

        try:
            resp_json = response.json()
            ack_id = resp_json.get("ackId")
            logger.info(f"[Restate] Order saved successfully. ackId: {ack_id}")
            return ack_id
        except Exception as e:
            logger.warning(f"[Restate] Could not parse response JSON: {e}")
            return None

    except Exception as e:
        logger.error(f"[Restate] Error saving order: {e}")
        return None


async def track_order_status(
        ack_id: str,
        timeout: float = 20.0
) -> Optional[Dict[str, Any]]:
    """
    Track the status of an order via Restate.

    Args:
        ack_id: Acknowledgment ID from the save response
        timeout: Request timeout in seconds (default: 20)

    Returns:
        dict: Response containing status, customerOrderId, errorMessages
        None: If request fails
    """
    if not TRACK_ORDER_URL:
        logger.error("[Restate] TRACK_ORDER_URL not configured")
        return None

    try:
        headers = get_restate_headers()
        payload = {"ack_id": ack_id}

        logger.info(f"[Restate] Tracking order status: {ack_id}")

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                TRACK_ORDER_URL,
                json=payload,
                headers=headers
            )

        if response.status_code not in (200, 201):
            logger.warning(
                f"[Restate] Track failed (status: {response.status_code}): "
                f"{response.text}"
            )
            return None

        try:
            data = response.json()
            logger.info(
                f"[Restate] Track response received. "
                f"Status: {data.get('status')}, "
                f"CustomerOrderId: {data.get('customerOrderId')}"
            )
            return data
        except Exception as e:
            logger.warning(f"[Restate] Could not parse response JSON: {e}")
            return None

    except Exception as e:
        logger.error(f"[Restate] Error tracking order: {e}")
        return None


# ============================================================================
# Order Workflow Functions
# ============================================================================

async def process_and_track_order(
        extracted_data: Dict[str, Any],
        save_timeout: float = 20.0,
        track_timeout: float = 20.0
) -> Optional[Dict[str, Any]]:
    """
    Complete workflow: Save extracted order and track its status.

    Args:
        extracted_data: Extracted order information
        save_timeout: Timeout for save request (seconds)
        track_timeout: Timeout for track request (seconds)

    Returns:
        dict: Status tracking result with ackId, status, customerOrderId, etc.
        None: If either step fails
    """
    try:
        # Step 1: Save the order
        ack_id = await save_extracted_order(extracted_data, timeout=save_timeout)

        if not ack_id:
            logger.error("[Restate] Could not save order - ack_id not received")
            return None

        logger.info(f"[Restate] Order saved with ack_id: {ack_id}")

        # Step 2: Track the order status
        track_result = await track_order_status(ack_id, timeout=track_timeout)

        if not track_result:
            logger.warning("[Restate] Could not track order status")
            return {
                "ack_id": ack_id,
                "status": "PROCESSING",
                "customerOrderId": None,
                "errorMessages": ["Could not retrieve status from Restate"],
                "completed": False
            }

        # Enrich result with ack_id
        track_result["ack_id"] = ack_id
        track_result["completed"] = track_result.get("status") == "COMPLETED"

        return track_result

    except Exception as e:
        logger.error(f"[Restate] Error in process_and_track_order: {e}")
        return None


# ============================================================================
# Response Helpers
# ============================================================================

def map_status_to_order_status(restate_status: str) -> str:
    """
    Map Restate status to application order status.

    Args:
        restate_status: Status from Restate (COMPLETED, PROCESSING, EXCEPTION, TIMEOUT, etc.)

    Returns:
        str: Application order status (Completed, Processing, Exception, Timeout)
    """
    status_map = {
        "COMPLETED": "Completed",
        "PROCESSING": "Processing",
        "EXCEPTION": "Exception",
        "TIMEOUT": "Timeout",
        "401": "Exception"  # Unauthorized
    }
    return status_map.get(restate_status, "Exception")


# ============================================================================
# Initialization
# ============================================================================

def initialize():
    """Initialize Restate service and validate configuration."""
    logger.info("[Restate] Initializing Restate service...")

    missing_config = []
    if not AI_TOKEN:
        missing_config.append("AI_API_TOKEN")
    if not ORDER_SAVE_URL:
        missing_config.append("ORDER_SAVE_URL")
    if not TRACK_ORDER_URL:
        missing_config.append("TRACK_ORDER_URL")
    if not PROCESS_ORDER_URL:
        missing_config.append("PROCESS_ORDER_URL")

    if missing_config:
        logger.warning(f"[Restate] Missing configuration: {', '.join(missing_config)}")
        return False

    logger.info("[Restate] Restate service initialized successfully")
    logger.info(f"[Restate] Order Save URL: {ORDER_SAVE_URL}")
    logger.info(f"[Restate] Track Order URL: {TRACK_ORDER_URL}")
    logger.info(f"[Restate] Process Order URL: {PROCESS_ORDER_URL}")
    return True


if __name__ == "__main__":
    # Test the module
    import sys

    logging.basicConfig(level=logging.INFO)

    print("Restate Service Module Test")
    print("-" * 50)

    if initialize():
        print("✅ Restate service initialized successfully")
    else:
        print("⚠️ Restate service initialized with warnings")
