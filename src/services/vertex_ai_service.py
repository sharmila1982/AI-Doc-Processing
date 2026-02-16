"""
Vertex AI Service Module
Thin orchestration layer for PDF document processing using Vertex AI.
Delegates core extraction logic to specialized modules in src/core.
"""

import json
import os
import logging

from src.config.secrets import get_secrets_config
from src.core.extractors.vertex_ai_extractor import extract_document

# Configure logging
logger = logging.getLogger(__name__)

# ============================================================================
# Configuration
# ============================================================================

# Load secrets configuration
_secrets = get_secrets_config()

# Set up Vertex AI credentials
if _secrets.VERTEX_AI_SERVICE_ACCOUNT_FILE:
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = _secrets.VERTEX_AI_SERVICE_ACCOUNT_FILE


# ============================================================================
# Schema Configuration Helpers
# ============================================================================


def _apply_organization_schema_modifications(
    schema: dict, organization_code: str, orders_per_page: str
) -> dict:
    """
    Apply organization-specific schema modifications.

    Args:
        schema (dict): Base JSON schema
        organization_code (str): Organization identifier
        orders_per_page (str): Processing mode ("single" or "multi")

    Returns:
        dict: Modified schema
    """
    org_code = organization_code.lower()

    if org_code == "cx":
        schema["routing"] = {"type": "string"}

    if org_code == "vc":
        schema["properties"]["items_details"]["items"]["properties"]["item_number"] = {
            "type": "string"
        }

    if org_code == "sfs" and orders_per_page == "single":
        schema["word"] = {"type": "string"}

    return schema


# ============================================================================
# Public API
# ============================================================================


def processor(details_dict: dict) -> str:
    """
    Process a PDF document using Vertex AI generative models.

    This is a thin orchestration layer that:
    1. Loads and configures the extraction schema
    2. Applies organization-specific customizations
    3. Delegates extraction to the core extraction module

    Supports both single-pass and parallel page-by-page extraction.
    Page-by-page extraction is used for documents with more than
    5 pages (currently enabled for VC organization only).

    Args:
        details_dict (dict): Processing configuration containing:
            - filename: Path to the JSON schema file
            - pdf_path: Path to the PDF to process
            - organization_code: Organization identifier
            - prompt: System prompt for extraction
            - orders_per_page: "single" or "multi" processing mode
            - warehouse_code (optional): Warehouse identifier
            - account_code (optional): Account identifier

    Returns:
        str: JSON string containing extracted data

    Raises:
        FileNotFoundError: If schema or PDF file not found
        json.JSONDecodeError: If schema file is invalid JSON
        Exception: If extraction fails
    """
    try:
        logger.debug("Started PDF extraction process")

        # Load the schema
        with open(details_dict["filename"], "r") as f:
            schema = json.load(f)

        # Apply organization-specific schema modifications
        organization_code = details_dict["organization_code"]
        orders_per_page = details_dict.get("orders_per_page", "single")
        schema = _apply_organization_schema_modifications(
            schema, organization_code, orders_per_page
        )

        # Delegate to core extraction module
        output_data = extract_document(
            schema=schema,
            system_prompt=details_dict["prompt"],
            organization_code=organization_code,
            pdf_path=details_dict["pdf_path"],
            orders_per_page=orders_per_page,
        )

        logger.debug("PDF extraction completed successfully")
        return output_data

    except FileNotFoundError as e:
        logger.error(f"File not found: {e}")
        raise
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in schema: {e}")
        raise
    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        raise