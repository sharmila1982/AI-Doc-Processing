"""
API Routes - FastAPI router with organized endpoint definitions.
Imports endpoints from endpoints.py and registers them with appropriate paths and methods.
"""

from fastapi import APIRouter

from . import endpoints

# Create main router
router = APIRouter(prefix="/api", tags=["api"])

# ============================================================================
# Test Endpoints
# ============================================================================

router.add_api_route(
    "/test/upload",
    endpoints.test_upload_endpoint,
    methods=["POST"],
    tags=["test"]
)

# ============================================================================
# PDF Upload Endpoints
# ============================================================================

router.add_api_route(
    "/upload",
    endpoints.process_pdf_endpoint,
    methods=["POST"],
    tags=["pdf-uploads"]
)

# ============================================================================
# Order Status & Data Management Endpoints
# ============================================================================

router.add_api_route(
    "/status",
    endpoints.update_order_status,
    methods=["POST"],
    tags=["orders"]
)

router.add_api_route(
    "/update/extracted/data",
    endpoints.update_extracted_data,
    methods=["POST"],
    tags=["extracted-data"]
)

router.add_api_route(
    "/extracted/data",
    endpoints.get_extracted_data,
    methods=["GET"],
    tags=["extracted-data"]
)

router.add_api_route(
    "/upload/history",
    endpoints.get_upload_history,
    methods=["GET"],
    tags=["uploads"]
)

# ============================================================================
# CSV Upload Endpoints
# ============================================================================

router.add_api_route(
    "/csv/upload",
    endpoints.csv_upload_endpoint,
    methods=["POST"],
    tags=["csv-uploads"]
)

router.add_api_route(
    "/csv/status/{file_uuid}",
    endpoints.get_csv_upload_status,
    methods=["GET"],
    tags=["csv-uploads"]
)

router.add_api_route(
    "/email/history",
    endpoints.get_email_history,
    methods=["GET"],
    tags=["emails"]
)
router.add_api_route(
    "/update/email/request",
    endpoints.create_email_request,
    methods=["POST"],
    tags=["emails"]
)
router.add_api_route(
    "/send/acknowledgement",
    endpoints.send_acknowledgement_email,
    methods=["POST"],
    tags=["emails"]
)

# ============================================================================
# Admin Metrics Endpoints
# ============================================================================

router.add_api_route(
    "/admin/metrics/orders",
    endpoints.get_admin_metrics,
    methods=["GET"],
    tags=["admin-metrics"]
)