"""
API Endpoints for PDF extraction, CSV uploads, and order management.
Extracted from app2.py with updated imports for src/ structure.
"""

import functools
import asyncio
import os
import time
import uuid
import json
from typing import List, Optional, Dict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx
from fastapi import File, UploadFile, Form, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

# Updated imports for new structure
from src.core.extractors import pdf_extractor
from src.database import get_db
from src.models import DocumentUpload, DocumentOrder, ExtractedDataRevision, DocumentUploadStatus, DocumentOrderStatus, EmailRequest, EmailRequestStatus
from src.config import settings
from src.services import cleanup_service, restate_service


# ============================================================================
# Pydantic Models
# ============================================================================

class OrderStatusUpdate(BaseModel):
    order_id: int
    action: str  # "accepted" or "rejected"


class ExtractedDataUpdateRequest(BaseModel):
    order_id: int
    edited_data: dict


class CSVUploadRequest(BaseModel):
    file_uuid: str = None  # Optional, will be generated if not provided

class EmailRequestCreate(BaseModel):
    from_email: str
    subject: str
    body: str
    attachments: Optional[List[Dict]] = None  # List of {filename, document_url} objects
    shipper_domain: Optional[str] = None
    carrier_domain: Optional[str] = None
    gmail_message_id: Optional[str] = None  # Original Gmail message ID for threading replies

class AcknowledgementEmailRequest(BaseModel):
    to_email: str
    subject: Optional[str] = "Email Acknowledgement"
    body: Optional[str] = None
    reply_to_message_id: Optional[str] = None  # Gmail message ID for threaded replies
    order_id: Optional[int] = None  # Order ID to include in acknowledgement
    order_status: Optional[str] = None  # Order status to include in acknowledgement


# ============================================================================
# ADMIN METRICS MODELS
# ============================================================================

class OrderDetailResponse(BaseModel):
    order_id: int
    document_upload_id: int
    organization_code: str | None
    channel: str | None
    order_type: str | None
    status: str
    ref_ack_id: str | None
    customer_order_id: str | None
    user_action: str | None
    created_at: str | None
    updated_at: str | None
    failure_reason: str | None
    document_url: str | None

    class Config:
        from_attributes = True


class OrderStatusSummary(BaseModel):
    status: str
    count: int
    percentage: float


class OrderTypeBreakdown(BaseModel):
    order_type: str | None
    count: int
    percentage: float


class OrgMetricsData(BaseModel):
    total_orders: int
    total_uploads: int
    status_summary: List[OrderStatusSummary]
    order_type_breakdown: List[OrderTypeBreakdown]
    orders: List[OrderDetailResponse]

    class Config:
        from_attributes = True


class AdminMetricsResponse(BaseModel):
    organizations: Dict[str, OrgMetricsData]
    query_timestamp: str

    class Config:
        from_attributes = True

# ============================================================================
# CSV Upload Cache Management
# ============================================================================

CSV_CACHE_DIR = "csv_uploads_cache"
os.makedirs(CSV_CACHE_DIR, exist_ok=True)


def _get_csv_cache_path():
    """Get the path to the CSV cache file."""
    return os.path.join(CSV_CACHE_DIR, "csv_uploads.json")


def _load_csv_cache():
    """Load CSV uploads tracking cache from disk."""
    cache_path = _get_csv_cache_path()
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"[WARN] Failed to load CSV cache: {e}")
            return {}
    return {}


def _save_csv_cache(cache_data):
    """Save CSV uploads tracking cache to disk."""
    cache_path = _get_csv_cache_path()
    try:
        with open(cache_path, "w") as f:
            json.dump(cache_data, f, indent=2)
    except Exception as e:
        print(f"[ERROR] Failed to save CSV cache: {e}")


def _create_csv_upload_entry(file_uuid, organization_id, account_code, warehouse_code, filename, status="processing"):
    """Create a cache entry for CSV upload tracking."""
    return {
        "file_uuid": file_uuid,
        "organization_id": organization_id,
        "filename": filename,
        "account_code": account_code,
        "warehouse_code": warehouse_code,
        "status": status,
        "created_at": time.strftime('%Y-%m-%d %H:%M:%S'),
        "updated_at": time.strftime('%Y-%m-%d %H:%M:%S')
    }


def _update_csv_status(file_uuid, status):
    """Update CSV upload status in cache."""
    cache = _load_csv_cache()
    if file_uuid in cache:
        cache[file_uuid]["status"] = status
        cache[file_uuid]["updated_at"] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        _save_csv_cache(cache)
        return True
    return False


def _get_csv_by_uuid(file_uuid):
    """Get CSV upload entry by UUID."""
    cache = _load_csv_cache()
    return cache.get(file_uuid)


def _generate_csv_filename():
    """Generate renamed filename with format: Orders_DDMMYYYYHHMMSS in UTC timezone."""
    now_utc = datetime.now(timezone.utc)
    filename = now_utc.strftime("Orders_%d%m%Y%H%M%S")
    return filename


def _recover_stale_csv_uploads():
    """
    Generic cleanup mechanism to remove old entries from cache.
    Runs on server startup to clean up abandoned/old uploads.
    Removes entries older than 5 minutes regardless of status.
    This keeps the cache lean and prevents it from growing indefinitely.
    """
    cache = _load_csv_cache()
    current_time = datetime.now(timezone.utc)
    cleanup_threshold = 300
    entries_removed = 0

    entries_to_remove = []

    for file_uuid, entry in cache.items():
        try:
            created_at = datetime.strptime(entry.get("created_at", ""), '%Y-%m-%d %H:%M:%S')
            # Make it timezone-aware (assume UTC)
            created_at = created_at.replace(tzinfo=timezone.utc)
            time_elapsed = (current_time - created_at).total_seconds()

            if time_elapsed > cleanup_threshold:
                entries_to_remove.append(file_uuid)
                print(f"[CLEANUP] Removing old entry: {file_uuid}, status: {entry.get('status')}, age: {time_elapsed}s")
        except Exception as e:
            print(f"[CLEANUP] Error processing entry {file_uuid}: {e}")

    # Remove old entries
    for file_uuid in entries_to_remove:
        del cache[file_uuid]
        entries_removed += 1

    if entries_removed > 0:
        _save_csv_cache(cache)
        print(f"[CLEANUP] Removed {entries_removed} old entries from cache")

    return cache


def _load_email_organization_mapping():
    """
    Load and cache the email-to-organization mapping from JSON file.
    Reads the file path from EMAIL_ORGANIZATION_MAPPING_FILE environment variable.
    Returns a dictionary mapping sender_email -> org_code.
    """
    mapping_file = os.getenv("EMAIL_ORGANIZATION_MAPPING_FILE")

    mapping = {}
    
    try:
        if os.path.exists(mapping_file):
            with open(mapping_file, "r") as f:
                mapping = json.load(f)
            print(f"[Email Mapping] Loaded {len(mapping)} mappings from {mapping_file}")
        else:
            print(f"[Email Mapping] File not found: {mapping_file}")
    except Exception as e:
        print(f"[Email Mapping] Error loading mapping: {e}")
    
    return mapping


def _get_organization_code_for_sender(sender_email: str) -> str:
    """
    Get the organization code for a sender email.
    Returns the org_code if found, otherwise returns empty string.
    """
    mapping = _load_email_organization_mapping()
    sender_email_lower = sender_email.lower()
    org_code = mapping.get(sender_email_lower, "")
    
    if org_code:
        print(f"[Email Request] Found organization code '{org_code}' for sender '{sender_email}'")
    else:
        print(f"[Email Request] No organization code found for sender '{sender_email}'")
    
    return org_code


# ============================================================================
# Async Background Tasks
# ============================================================================

async def _process_csv_external_upload(
    file_uuid: str,
    filename: str,
    file_bytes: bytes,
    file_content_type: str,
    organization_id: str,
    account_code: str,
    warehouse_code: str,
    auto_customer_order_no: bool
):
    """
    Async background task to upload CSV to external API.
    Updates cache status based on response.
    """
    try:
        # Prepare headers and form data
        headers = {
            "authentication-key": settings.CSV_EXTERNAL_AUTH_KEY
        }

        form_data = {
            "org_id": organization_id,
            "account_code": account_code,
            "warehouse_code": warehouse_code,
            "auto_customer_order_no": str(auto_customer_order_no).lower(),
            "integration_code": ""
        }

        files = {
            "file": (filename, file_bytes, file_content_type or "application/octet-stream")
        }

        print(f"[CSV Processing] Sending {file_uuid} to external API: {settings.CSV_EXTERNAL_URL}")

        # Send to external API
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                settings.CSV_EXTERNAL_URL,
                headers=headers,
                data=form_data,
                files=files
            )

        print(f"[CSV Response] UUID: {file_uuid}, Status Code: {response.status_code}")

        # Determine status based on response
        if response.status_code in (200, 201):
            final_status = "completed"
            print(f"[CSV Success] UUID: {file_uuid}")
        else:
            final_status = "failed"
            print(f"[CSV Failed] UUID: {file_uuid}, Response: {response.text}")

        # Update cache with final status
        _update_csv_status(file_uuid, final_status)

    except Exception as e:
        print(f"[CSV Processing Error] UUID: {file_uuid}, Error: {e}")
        _update_csv_status(file_uuid, "failed")


# ============================================================================
# PDF Upload Endpoints
# ============================================================================

async def test_upload_endpoint(
    file: UploadFile = File(...),
    account_name: str = Form(default=""),
    organization_code: str = Form(default="")
):
    """
    Test endpoint for single PDF file upload.
    Processes file synchronously and returns extracted data.
    """
    if not file:
        return JSONResponse(content={"message": "No file uploaded"}, status_code=400)

    # checking if pdf contains data or not
    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    # Validating file type - restricting unsupported formats other than pdf
    file_extension = file.filename.split(".")[-1].lower()
    if file_extension not in ["pdf", "PDF"]:
        raise HTTPException(status_code=400, detail="Unsupported file type")

    filename = "".join(c for c in file.filename.strip() if c.isalnum() or c in ("_", ".", "-"))
    updated_filename = filename.lower().removesuffix(".pdf")
    uu_id = uuid.uuid4().hex
    filename = updated_filename + "-" + uu_id + ".pdf"
    filepath = os.path.join("uploads", filename)

    os.makedirs("uploads", exist_ok=True)
    if not os.path.exists(filepath):
        with open(filepath, "wb") as f:
            f.write(pdf_bytes)

    print(
        f"|INFO   | File name: {file.filename}, - Account name: {account_name}, - Organization Code: {organization_code}")
    try:
        # Getting uploaded pdf file
        pdf_file_path = os.getcwd() + '/uploads/'
        pdf_path = pdf_file_path + filename

        start_time = time.time()
        executor = ThreadPoolExecutor(max_workers=10)
        func = functools.partial(pdf_extractor, filename, pdf_path, account_name, organization_code)
        loop = asyncio.get_running_loop()
        details = await loop.run_in_executor(executor, func)
        # os.remove(pdf_path)
        print(f"|INFO   | Processing Time: {time.time() - start_time}")

        if details:
            # Handle both list and dict returns from pdf_extractor
            if isinstance(details, (list, dict)):
                # Already structured data from LLM service
                return JSONResponse(content={"data": details})
            else:
                # Legacy: try to parse if it's a string
                try:
                    details = eval(str(details).replace("\\n", ' ').replace("UUID", ""))
                    return JSONResponse(content=details)
                except (SyntaxError, ValueError) as e:
                    # If eval fails, it's likely an error message
                    print(f"|Error  | Failed to parse response: {e}")
                    return JSONResponse(
                        content={"message": "error", "type": "Failed to process PDF", "details": str(details)},
                        status_code=400
                    )
        else:
            return JSONResponse(content={"message": "error", "type": "Unable to process"}, status_code=400)
    except Exception as e:
        print(f"|Error  | Exception during PDF extraction: {e}")
        raise Exception(e)


async def process_pdf_endpoint(
    files: List[UploadFile] = File(...),
    account_name: str = Form(default=""),
    organization_code: str = Form(default=""),
    warehouse_code: str = Form(default=""),
    account_code: str = Form(default=""),
    organization_id: str = Form(default=""),
    auto_customer_order_no: bool = Form(default=False),
    channel: str = Form(default="ui"),
    email_ref_id: Optional[int] = Form(None),
    shipper_domain: str = Form(default=""),
    carrier_domain: str = Form(default=""),
    db: Session = Depends(get_db)
):
    """
    Accept multiple files of all formats.
    Return instant file details.
    Queue processing in Restate for async handling.
    """
    try:
        if not files or len(files) == 0:
            return JSONResponse(content={"message": "No files uploaded"}, status_code=400)

        uploaded_files = []

        for file in files:
            try:
                if not file or not file.filename:
                    continue

                pdf_bytes = await file.read()
                if not pdf_bytes:
                    uploaded_files.append({
                        "filename": file.filename,
                        "status": "error",
                        "message": "File is empty"
                    })
                    continue

                original_filename = file.filename
                safe_filename = os.path.basename(original_filename)
                # Add UUID to filename to ensure uniqueness across concurrent uploads
                # This prevents file collisions when multiple files with same name are uploaded simultaneously
                # name_parts = safe_filename.rsplit(".", 1)
                # if len(name_parts) == 2:
                #     unique_filename = f"{name_parts[0]}_{uuid.uuid4().hex[:8]}.{name_parts[1]}"
                # else:
                #     unique_filename = f"{safe_filename}_{uuid.uuid4().hex[:8]}"
                local_dir = "uploads"
                os.makedirs(local_dir, exist_ok=True)
                local_filepath = os.path.join(local_dir, safe_filename)

                with open(local_filepath, "wb") as f:
                    f.write(pdf_bytes)

                # Queue in Restate asynchronously (fire-and-forget)
                asyncio.create_task(
                    restate_service.queue_document_upload(
                        filename=safe_filename,
                        local_filepath=local_filepath,
                        account_name=account_name,
                        organization_code=organization_code,
                        warehouse_code=warehouse_code,
                        account_code=account_code,
                        organization_id=organization_id,
                        file_content_type=file.content_type,
                        auto_customer_order_no=auto_customer_order_no,
                        channel=channel,
                        email_ref_id=email_ref_id,
                        shipper_domain=shipper_domain,
                        carrier_domain=carrier_domain
                    )
                )

                # Add to response immediately
                uploaded_files.append({
                    "filename": original_filename,
                    "final_filename": safe_filename,
                    "content_type": file.content_type,
                    "size": len(pdf_bytes),
                    "status": "queued",
                    "message": "File received and queued for processing"
                })

            except Exception as file_err:
                print(f"[Upload File Error] {file.filename}: {file_err}")
                uploaded_files.append({
                    "filename": file.filename if file and file.filename else "unknown",
                    "status": "error",
                    "message": str(file_err)
                })

        if not uploaded_files:
            return JSONResponse(
                content={"message": "No files were processed"},
                status_code=400
            )

        return JSONResponse(
            {
                "message": "Files received. Processing queued...",
                "total_files": len(uploaded_files),
                "data": {
                    "account_name": account_name,
                    "organization_code": organization_code,
                    "warehouse_code": warehouse_code,
                    "account_code": account_code,
                    "organization_id": organization_id,
                    "channel": channel,
                    "files": uploaded_files
                }
            },
            status_code=200
        )

    except Exception as e:
        print("[Upload Endpoint Exception]", e)
        return JSONResponse(
            content={"message": "error", "type": "Unable to process upload", "error": str(e)},
            status_code=500
        )


# ============================================================================
# Order Status & Data Management Endpoints
# ============================================================================

async def update_order_status(payload: OrderStatusUpdate, db: Session = Depends(get_db)):
    """
    Update order status and process with external API.
    Handles order acceptance/rejection and Restate tracking.
    """
    action = (payload.action or "").lower()
    order_id = payload.order_id

    print(f"[DEBUG] Received update request: order_id={order_id}, action={action}")

    if action not in ("created", "discarded"):
        raise HTTPException(status_code=400, detail="action must be 'created' or 'discarded'")

    order = db.query(DocumentOrder).filter(DocumentOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    order.user_action = action
    db.commit()

    if action == "discarded":
        order.status = DocumentOrderStatus.Discarded
        db.commit()
        return {"message": "order discarded", "order_id": order_id}

    revision = (
        db.query(ExtractedDataRevision)
        .filter(ExtractedDataRevision.document_order_id == order_id)
        .order_by(ExtractedDataRevision.created_at.desc())
        .first()
    )

    if not revision:
        order.status = DocumentOrderStatus.Exception
        db.commit()
        return JSONResponse(
            {"message": "no extracted data found", "order_id": order_id},
            status_code=400
        )

    print(f"[DEBUG] Found revision={revision.id} for order_id={order_id}")

    try:
        extracted = revision.extracted_info
        if isinstance(extracted, str):
            extracted = json.loads(extracted)

        headers = {
            "Authorization": f"Bearer {settings.AI_API_TOKEN}",
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient(timeout=20) as client:
            save_resp = await client.post(
                settings.ORDER_SAVE_URL,
                json=extracted,
                headers=headers
            )

        if save_resp.status_code not in (200, 201):
            order.status = DocumentOrderStatus.Exception
            db.commit()
            return JSONResponse(
                {
                    "message": "external API failure",
                    "order_id": order_id,
                    "status_code": save_resp.status_code,
                    "response_body": save_resp.text
                },
                status_code=502
            )

        # Extract ack_id
        try:
            resp_json = save_resp.json()
            print("[DEBUG] Save response JSON:", resp_json)
        except:
            resp_json = {}

        ack_id = resp_json.get("ackId")

        order.ref_ack_id = ack_id
        order.status = DocumentOrderStatus.Processing
        db.commit()

        try:
            restate_headers = {"Content-Type": "application/json"}
            if settings.RESTATE_AUTH_TOKEN:
                restate_headers["Authorization"] = f"Bearer {settings.RESTATE_AUTH_TOKEN}"
            async with httpx.AsyncClient(timeout=20) as client:
                restate_resp = await client.post(
                    settings.TRACK_ORDER_URL,
                    json={"ack_id": ack_id},
                    headers=restate_headers,
                )

            if restate_resp.status_code not in (200, 201):
                print("[DEBUG] Restate failed:", restate_resp.text)

                # ❗ Do NOT mark as Exception — keep Processing
                order.status = DocumentOrderStatus.Processing
                db.commit()

                return {
                    "message": "Restate tracking pending",
                    "order_id": order_id,
                    "ack_id": ack_id,
                    "external_status": "PROCESSING",
                    "completed": False,
                    "customer_order_id": None
                }

            restate_data = restate_resp.json()
            print("[DEBUG] Restate data:", restate_data)
            customer_order_id = restate_data.get("customerOrderId")
            final_status = restate_data.get("status")
            errors = restate_data.get("errorMessages") or []

        except Exception as e:
            # ❗ Timeout or other failures — keep Processing
            order.status = DocumentOrderStatus.Processing
            db.commit()

            return {
                "message": "Restate, processing in background",
                "order_id": order_id,
                "ack_id": ack_id,
                "external_status": "PROCESSING",
                "completed": False,
                "customer_order_id": None
            }

        if customer_order_id:
            order.customer_order_id = customer_order_id
        if final_status == "COMPLETED":
            order.status = DocumentOrderStatus.Completed
        elif final_status == "PROCESSING":
            order.status = DocumentOrderStatus.Processing
        elif final_status == "EXCEPTION":
            order.status = DocumentOrderStatus.Exception
            order.failure_reason = errors[0] if errors else "Unknown error"
        elif final_status == "TIMEOUT":
            order.status = DocumentOrderStatus.Timeout
        else:
            order.status = DocumentOrderStatus.Exception
            order.failure_reason = errors[0] if errors else "Unknown error"

        db.commit()

        return {
            "message": "Order accepted and processed",
            "order_id": order_id,
            "ack_id": ack_id,
            "external_status": final_status,
            "completed": (final_status == "COMPLETED"),
            "customer_order_id": customer_order_id
        }

    except Exception as e:
        order.status = DocumentOrderStatus.Exception
        db.commit()

        return JSONResponse(
            {"message": "external API error", "error": str(e)},
            status_code=502
        )


async def update_extracted_data(payload: ExtractedDataUpdateRequest, db: Session = Depends(get_db)):
    """
    Update extracted data for an order.
    Creates a new revision/version of the extracted data.
    """
    order_id = payload.order_id
    edited_data = payload.edited_data

    order = db.query(DocumentOrder).filter(DocumentOrder.id == order_id).first()
    if not order:
        return JSONResponse(content={"message": "Order not found"}, status_code=404)

    # Get the latest revision for this order
    latest_revision = (
        db.query(ExtractedDataRevision)
        .filter(ExtractedDataRevision.document_order_id == order_id)
        .order_by(ExtractedDataRevision.created_at.desc())
        .first()
    )

    if not latest_revision:
        return JSONResponse(content={"message": "No extracted data found for this order"}, status_code=404)

    base_data = latest_revision.extracted_info
    if isinstance(base_data, str):
        try:
            base_data = json.loads(base_data)
        except Exception:
            pass

    # Compare base_data and edited_data
    if base_data == edited_data:
        return JSONResponse(content={"message": "No changes found"}, status_code=200)

    # Update expired_at of previous revision
    latest_revision.expired_at = time.strftime('%Y-%m-%d %H:%M:%S')
    db.commit()

    # Create a new revision/version
    new_revision = ExtractedDataRevision(
        document_order_id=order_id,
        extracted_info=edited_data
    )
    db.add(new_revision)
    db.commit()

    return JSONResponse(content={"message": "Your changes have been updated", "revision_id": new_revision.id}, status_code=201)


async def get_extracted_data(order_id: int, db: Session = Depends(get_db)):
    """
    Fetch the latest extracted data for a given order ID.
    """
    # Fetch the latest revision for the given order_id
    revision = (
        db.query(ExtractedDataRevision)
        .filter(ExtractedDataRevision.document_order_id == order_id)
        .order_by(ExtractedDataRevision.created_at.desc())
        .first()
    )

    if not revision:
        return JSONResponse(content={"message": "No extracted data found for this order"}, status_code=404)

    extracted_info = revision.extracted_info
    if isinstance(extracted_info, str):
        try:
            extracted_info = json.loads(extracted_info)
        except Exception:
            pass

    return JSONResponse(content={"extracted_info": extracted_info}, status_code=200)


async def get_upload_history(
    organization_code: str = None,
    db: Session = Depends(get_db)
):
    """
    Get upload history with all associated orders for an organization.
    Returns document uploads and their nested orders.
    """
    query = db.query(DocumentUpload)
    if organization_code:
        query = query.filter(DocumentUpload.organization_code == organization_code)
    uploads = query.all()

    def dt_to_str(dt):
        return dt.isoformat() if dt else None

    documents = []
    for upload in uploads:
        orders = db.query(DocumentOrder).filter(DocumentOrder.document_upload_id == upload.id).all()
        order_objs = []
        for order in orders:
            order_objs.append({
                "order_id": order.id,
                "order_ref_document_url": order.order_ref_document_url,
                "status": order.status.value if hasattr(order.status, "value") else order.status,
                "ref_ack_id": order.ref_ack_id,
                "created_at": dt_to_str(getattr(order, "created_at", None)),
                "updated_at": dt_to_str(getattr(order, "updated_at", None)),
                "customer_order_id": order.customer_order_id,
                "order_type": order.order_type,
                "error_reason": order.failure_reason
            })
        documents.append({
            "document_upload_id": upload.id,
            "document_url": upload.document_url,
            "document_filename": upload.document_filename,
            "status": upload.status.value if hasattr(upload.status, "value") else upload.status,
            "created_at": dt_to_str(getattr(upload, "created_at", None)),
            "updated_at": dt_to_str(getattr(upload, "updated_at", None)),
            "organization_code": upload.organization_code,
            "account_code": upload.account_code,
            "warehouse_code": upload.warehouse_code,
            "channel": upload.channel,
            "orders": order_objs
        })

    # Always return an array for documents, even if empty
    return JSONResponse(content={"documents": documents if documents is not None else []}, status_code=200)


# ============================================================================
# CSV Upload Endpoints
# ============================================================================

async def csv_upload_endpoint(
    files: List[UploadFile] = File(...),
    organization_id: str = Form(...),
    account_code: str = Form(default=""),
    warehouse_code: str = Form(default=""),
    auto_customer_order_no: bool = Form(default=False),
):
    """
    Accept multiple CSV/XLSX files and handle them directly in FastAPI.
    Returns immediate response with file_uuids and status "processing" for each file.
    Async sends files to external API and updates cache on completion.
    """
    try:
        if not files or len(files) == 0:
            return JSONResponse(
                content={"message": "No files provided"},
                status_code=400
            )

        uploaded_files = []
        cache = _load_csv_cache()

        for file in files:
            try:
                # Validate file
                if not file or not file.filename:
                    uploaded_files.append({
                        "filename": file.filename if file else "unknown",
                        "status": "error",
                        "message": "File name is missing"
                    })
                    continue

                file_extension = file.filename.split(".")[-1].lower() if file.filename else ""
                if file_extension not in ["csv", "xlsx"]:
                    uploaded_files.append({
                        "filename": file.filename,
                        "status": "error",
                        "message": f"Invalid file type. Only CSV and XLSX are supported. Received: {file_extension}"
                    })
                    continue

                # Read file content
                file_bytes = await file.read()
                if not file_bytes:
                    uploaded_files.append({
                        "filename": file.filename,
                        "status": "error",
                        "message": "File is empty"
                    })
                    continue

                # Generate UUID for tracking this upload
                file_uuid = str(uuid.uuid4())
                original_filename = file.filename

                # Generate renamed filename with UTC timezone: Orders_DDMMYYYYHHMMSS
                renamed_filename = _generate_csv_filename()
                # Add file extension to renamed filename
                renamed_filename_with_ext = f"{renamed_filename}.{file_extension}"

                # Record created_at as UTC timezone
                created_at_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')

                # Create cache entry with initial "processing" status
                cache_entry = {
                    "file_uuid": file_uuid,
                    "organization_id": organization_id,
                    "filename": renamed_filename_with_ext,
                    "original_filename": original_filename,
                    "account_code": account_code,
                    "warehouse_code": warehouse_code,
                    "status": "processing",
                    "created_at": created_at_utc,
                    "updated_at": created_at_utc
                }

                cache[file_uuid] = cache_entry

                print(f"[CSV Upload] UUID: {file_uuid}, Original: {original_filename}, Renamed: {renamed_filename_with_ext}, Org: {organization_id}")

                # Queue async processing (fire-and-forget)
                asyncio.create_task(
                    _process_csv_external_upload(
                        file_uuid=file_uuid,
                        filename=renamed_filename_with_ext,
                        file_bytes=file_bytes,
                        file_content_type=file.content_type,
                        organization_id=organization_id,
                        account_code=account_code,
                        warehouse_code=warehouse_code,
                        auto_customer_order_no=auto_customer_order_no
                    )
                )

                # Add to response immediately
                uploaded_files.append({
                    "file_uuid": file_uuid,
                    "filename": renamed_filename_with_ext,
                    "status": "processing",
                    "message": "File received and queued for processing",
                    "created_at": created_at_utc
                })

            except Exception as file_err:
                print(f"[CSV Upload File Error] {file.filename if file else 'unknown'}: {file_err}")
                uploaded_files.append({
                    "filename": file.filename if file and file.filename else "unknown",
                    "status": "error",
                    "message": str(file_err)
                })

        # Save cache after processing all files
        _save_csv_cache(cache)

        if not uploaded_files:
            return JSONResponse(
                content={"message": "No files were processed"},
                status_code=400
            )

        # Return immediate response with list of files
        return JSONResponse(
            content={
                "message": "CSV files received and queued for processing",
                "total_files": len(uploaded_files),
                "organization_id": organization_id,
                "account_code": account_code,
                "warehouse_code": warehouse_code,
                "files": uploaded_files
            },
            status_code=202
        )

    except Exception as e:
        print(f"[CSV Upload Error] {e}")
        return JSONResponse(
            content={"message": "error", "type": "CSV upload failed", "error": str(e)},
            status_code=500
        )


async def get_csv_upload_status(file_uuid: str):
    """
    Get the status of a CSV upload by UUID.
    Returns file metadata and current processing status.
    """
    entry = _get_csv_by_uuid(file_uuid)

    if not entry:
        return JSONResponse(
            content={"message": "CSV upload not found"},
            status_code=404
        )

    return JSONResponse(
        content={
            "file_uuid": entry["file_uuid"],
            "original_filename": entry.get("original_filename", entry["filename"]),
            "renamed_filename": entry["filename"],
            "organization_id": entry["organization_id"],
            "account_code": entry.get("account_code", ""),
            "warehouse_code": entry.get("warehouse_code", ""),
            "status": entry["status"],
            "created_at": entry["created_at"],
            "updated_at": entry["updated_at"]
        },
        status_code=200
    )

async def get_email_history(
    organization_code: str = None,
    db: Session = Depends(get_db)
):
    """
    Get email request history with their associated document uploads and orders.
    Returns a list of email requests, each with their document uploads and orders.
    """
    # Query email requests
    email_requests = db.query(EmailRequest).order_by(EmailRequest.created_at.desc()).all()

    def dt_to_str(dt):
        return dt.isoformat() if dt else None

    emails = []
    for email_req in email_requests:
        # Get document uploads linked to this email request
        uploads = db.query(DocumentUpload).filter(
            DocumentUpload.email_ref_id == email_req.id
        ).all()

        # If organization_code filter is provided, apply it to uploads
        if organization_code:
            uploads = [u for u in uploads if u.organization_code == organization_code]

        document_uploads = []
        for upload in uploads:
            # Get orders for this document upload
            orders = db.query(DocumentOrder).filter(
                DocumentOrder.document_upload_id == upload.id
            ).all()

            order_objs = []
            for order in orders:
                order_objs.append({
                    "order_id": order.id,
                    "order_ref_document_url": order.order_ref_document_url,
                    "status": order.status.value if hasattr(order.status, "value") else order.status,
                    "ref_ack_id": order.ref_ack_id,
                    "created_at": dt_to_str(getattr(order, "created_at", None)),
                    "updated_at": dt_to_str(getattr(order, "updated_at", None)),
                    "customer_order_id": order.customer_order_id,
                    "order_type": order.order_type,
                    "error_reason": order.failure_reason
                })

            document_uploads.append({
                "document_upload_id": upload.id,
                "document_url": upload.document_url,
                "document_filename": upload.document_filename,
                "status": upload.status.value if hasattr(upload.status, "value") else upload.status,
                "created_at": dt_to_str(getattr(upload, "created_at", None)),
                "updated_at": dt_to_str(getattr(upload, "updated_at", None)),
                "organization_code": upload.organization_code,
                "account_code": upload.account_code,
                "warehouse_code": upload.warehouse_code,
                "orders": order_objs
            })

        emails.append({
            "email_request_id": email_req.id,
            "from_email": email_req.from_email,
            "subject": email_req.subject,
            "body": email_req.body,
            "status": email_req.status.value if hasattr(email_req.status, "value") else email_req.status,
            "attachments_count": len(json.loads(email_req.attachments)) if email_req.attachments else 0,
            "created_at": dt_to_str(getattr(email_req, "created_at", None)),
            "processed_at": dt_to_str(getattr(email_req, "processed_at", None)),
            "document_uploads": document_uploads
        })

    # Always return an array for emails, even if empty
    return JSONResponse(content={"emails": emails if emails is not None else []}, status_code=200)

async def create_email_request(payload: EmailRequestCreate, db: Session = Depends(get_db)):
    """
    Create a new email request entry in the database.
    Accepts from_email, subject, body, and optional attachments.
    Sets created_at to current datetime, status to Pending.
    
    Attachment format: [{filename: str, document_url: str (base64)}, ...]
    
    If attachments are present, converts base64 to files and uploads via /api/upload
    with organization_code='CX', warehouse_code='CX', account_code='AND1001', channel='email'
    """
    print(f"[Email Request] ===== CREATE_EMAIL_REQUEST CALLED =====")
    print(f"[Email Request] Payload: from_email={payload.from_email}, subject={payload.subject}")
    print(f"[Email Request] Attachments provided: {payload.attachments is not None}")
    if payload.attachments:
        print(f"[Email Request] Number of attachments: {len(payload.attachments)}")
        for i, att in enumerate(payload.attachments):
            print(f"[Email Request]   Attachment {i}: filename={att.get('filename')}, has_url={bool(att.get('document_url'))}")
    
    try:
        # Prepare attachments JSON if provided
        attachments_json = None
        if payload.attachments:
            attachments_json = json.dumps(payload.attachments)

        email_request = EmailRequest(
            from_email=payload.from_email,
            subject=payload.subject,
            body=payload.body,
            status=EmailRequestStatus.Pending,
            attachments=attachments_json,
            shipper_domain=payload.shipper_domain,
            carrier_domain=payload.carrier_domain,
            gmail_message_id=payload.gmail_message_id,
            created_at=datetime.now(timezone.utc),
            processed_at=None
        )

        db.add(email_request)
        db.commit()
        db.refresh(email_request)

        # NOTE: Acknowledgement email with order information will be sent by Restate worker after orders are created.
        # Do not send acknowledgement here as orders don't exist yet at this point.

        # Process attachments if present
        upload_response = None
        if payload.attachments and len(payload.attachments) > 0:
            print(f"[Email Request] Processing {len(payload.attachments)} attachments for email_request_id={email_request.id}")

            # Download attachment files from URLs and prepare for upload
            files_to_upload = []
            temp_files = []  # Track temp files for cleanup

            for attachment in payload.attachments:
                try:
                    filename = attachment.get("filename", "document")
                    document_url = attachment.get("document_url", "")

                    if not document_url:
                        print(f"[Email Request] Skipping attachment {filename}: no document_url")
                        continue

                    # Download file from URL (e.g., GCS URL)
                    print(f"[Email Request] Downloading {filename} from {document_url}")
                    async with httpx.AsyncClient(timeout=60.0) as dl_client:
                        dl_response = await dl_client.get(document_url)

                    if dl_response.status_code != 200:
                        print(f"[Email Request] Failed to download {filename}: status {dl_response.status_code}")
                        continue

                    file_bytes = dl_response.content
                    print(f"[Email Request] Downloaded {filename} ({len(file_bytes)} bytes)")

                    # Store temporarily
                    import tempfile
                    tmp_dir = tempfile.gettempdir()
                    tmp_filename = f"{uuid.uuid4()}-{filename}"
                    tmp_path = os.path.join(tmp_dir, tmp_filename)
                    with open(tmp_path, "wb") as tmp_file:
                        tmp_file.write(file_bytes)
                    temp_files.append(tmp_path)

                    # Create file tuple for upload: (filename, content, content_type)
                    files_to_upload.append((
                        "files",
                        (filename, file_bytes, "application/octet-stream")
                    ))

                    print(f"[Email Request] Prepared attachment: {filename} ({len(file_bytes)} bytes)")

                except Exception as attach_err:
                    print(f"[Email Request] Error processing attachment {attachment.get('filename', 'unknown')}: {attach_err}")
                    continue

            # Upload files if we have any
            if files_to_upload:
                # Get organization code for the sender email
                organization_code = _get_organization_code_for_sender(payload.from_email)
                
                upload_data = {
                    "account_name": payload.from_email,
                    "organization_code": organization_code,
                    "warehouse_code": "",
                    "account_code": "",
                    "organization_id": "",
                    "auto_customer_order_no": False,
                    "channel": "email",
                    "email_ref_id": email_request.id,
                    "shipper_domain": payload.shipper_domain if payload.shipper_domain else "",
                    "carrier_domain": payload.carrier_domain if payload.carrier_domain else ""
                }

                print(f"[Email Request] Uploading {len(files_to_upload)} files to /api/upload")
                print(f"[Email Request] Files to upload: {[f[1][0] for f in files_to_upload]}")
                print(f"[Email Request] Upload data: {upload_data}")

                try:
                    # Make multipart request to /api/upload
                    upload_url = "http://127.0.0.1:8000/api/upload"
                    print(f"[Email Request] Making POST request to {upload_url}")
                    
                    async with httpx.AsyncClient(timeout=120.0) as client:
                        upload_response = await client.post(
                            upload_url,
                            data=upload_data,
                            files=files_to_upload
                        )

                    print(f"[Email Request] Upload response status: {upload_response.status_code}")
                    print(f"[Email Request] Upload response headers: {dict(upload_response.headers)}")
                    print(f"[Email Request] Upload response body (first 500 chars): {upload_response.text[:500]}")

                    if upload_response.status_code in (200, 201, 202):
                        try:
                            response_json = upload_response.json()
                            print(f"[Email Request] Successfully uploaded attachments for email_request_id={email_request.id}")
                            print(f"[Email Request] Upload response JSON: {response_json}")
                        except Exception as json_err:
                            print(f"[Email Request] Could not parse response JSON: {json_err}")
                    else:
                        print(f"[Email Request] Upload failed with status {upload_response.status_code}: {upload_response.text}")

                except Exception as upload_err:
                    print(f"[Email Request] ERROR uploading attachments: {type(upload_err).__name__}: {upload_err}")
                    import traceback
                    print(f"[Email Request] Traceback: {traceback.format_exc()}")

                finally:
                    # Clean up temp files
                    for tmp_path in temp_files:
                        try:
                            if os.path.exists(tmp_path):
                                os.remove(tmp_path)
                                print(f"[Email Request] Cleaned up temp file: {tmp_path}")
                        except Exception as cleanup_err:
                            print(f"[Email Request] Failed to clean up {tmp_path}: {cleanup_err}")

        return JSONResponse(
            content={
                "message": "Email request created successfully",
                "email_request_id": email_request.id,
                "from_email": email_request.from_email,
                "subject": email_request.subject,
                "status": email_request.status.value,
                "shipper_domain": email_request.shipper_domain,
                "carrier_domain": email_request.carrier_domain,
                "attachments_count": len(payload.attachments) if payload.attachments else 0,
                "created_at": email_request.created_at.isoformat() if email_request.created_at else None
            },
            status_code=201
        )
    
    except Exception as e:
        print(f"[Email Request Creation Error] {e}")
        import traceback
        print(f"[Email Request Creation Error] Traceback: {traceback.format_exc()}")
        return JSONResponse(
            content={"message": "error", "type": "Failed to create email request", "error": str(e)},
            status_code=500
        )


async def send_acknowledgement_email(payload: AcknowledgementEmailRequest, db: Session = Depends(get_db)):
    """
    Send an acknowledgement email reply to a sender.
    
    This endpoint uses Gmail API to send a reply email in the same thread.
    
    Args:
        to_email: Recipient email address
        subject: Email subject (optional)
        body: Email body (optional, if not provided will generate with order info)
        reply_to_message_id: Gmail message ID to reply to (for threading)
        order_id: Order ID to include in acknowledgement
        order_status: Order status to include in acknowledgement
    
    Returns:
        JSON response with success status and message ID or error details
    """
    try:
        print(f"[Acknowledgement] Sending acknowledgement email to {payload.to_email}")
        
        # Build email body if not provided
        email_body = payload.body
        if not email_body:
            email_body = "Thank you for your email. We have received your attachment and are processing it."
            
            # If order info is provided, enhance the body
            if payload.order_id or payload.order_status:
                email_body = f"Thank you for your email.\n\n"
                email_body += "We have received your attachment and are processing it.\n\n"
                
                if payload.order_id:
                    email_body += f"Order ID: {payload.order_id}\n"
                if payload.order_status:
                    email_body += f"Order Status: {payload.order_status}\n"
                
                email_body += "\nYou will be notified once the processing is complete.\n\n"
                email_body += "Best regards,\nAI Enable"
        
        from src.scripts.gmail_integration import GmailIntegration
        
        # Initialize Gmail integration
        gmail = GmailIntegration()
        
        # Setup Gmail connection
        if not await gmail.setup():
            return JSONResponse(
                content={
                    "success": False,
                    "message": "Failed to initialize Gmail connection",
                    "error": "Gmail authentication failed"
                },
                status_code=500
            )
        
        # Send acknowledgement email as a threaded reply
        success, result = await gmail.send_acknowledgement_email(
            to_address=payload.to_email,
            subject=payload.subject,
            body=email_body,
            reply_to_message_id=payload.reply_to_message_id
        )
        
        if success:
            print(f"[Acknowledgement] Successfully sent acknowledgement email to {payload.to_email}. Message ID: {result}")
            return JSONResponse(
                content={
                    "success": True,
                    "message": "Acknowledgement email sent successfully",
                    "to_email": payload.to_email,
                    "message_id": result,
                    "subject": payload.subject
                },
                status_code=200
            )
        else:
            print(f"[Acknowledgement Error] Failed to send acknowledgement email: {result}")
            return JSONResponse(
                content={
                    "success": False,
                    "message": "Failed to send acknowledgement email",
                    "error": result,
                    "to_email": payload.to_email
                },
                status_code=500
            )
    
    except Exception as e:
        print(f"[Acknowledgement Error] Exception occurred: {type(e).__name__}: {e}")
        import traceback
        print(f"[Acknowledgement Error] Traceback: {traceback.format_exc()}")
        
        return JSONResponse(
            content={
                "success": False,
                "message": "Error sending acknowledgement email",
                "error": str(e)
            },
            status_code=500
        )


# ============================================================================
# Admin Metrics Endpoints
# ============================================================================

async def get_admin_metrics(
    db: Session = Depends(get_db)
):
    """
    Comprehensive admin dashboard endpoint for order metrics grouped by organization.
    Returns aggregated metrics and detailed order information grouped by organization_code.
    
    Response includes per organization:
    - Total orders and uploads count
    - Order status breakdown with counts and percentages
    - Order type breakdown with counts and percentages
    - Detailed list of all orders for that organization
    """
    try:
        # Get all document uploads
        uploads = db.query(DocumentUpload).all()
        
        # Get all orders related to these uploads
        upload_ids = [upload.id for upload in uploads]
        
        if not upload_ids:
            # No uploads - return empty organizations
            return AdminMetricsResponse(
                organizations={},
                query_timestamp=datetime.now(timezone.utc).isoformat()
            )
        
        orders = db.query(DocumentOrder).filter(
            DocumentOrder.document_upload_id.in_(upload_ids)
        ).all()
        
        # Group uploads by organization_code
        org_uploads = {}
        for upload in uploads:
            org_code = upload.organization_code or "Unknown"
            if org_code not in org_uploads:
                org_uploads[org_code] = []
            org_uploads[org_code].append(upload)
        
        # Group orders by organization_code
        org_orders = {}
        for order in orders:
            upload = db.query(DocumentUpload).filter(
                DocumentUpload.id == order.document_upload_id
            ).first()
            
            org_code = upload.organization_code if upload else "Unknown"
            if org_code not in org_orders:
                org_orders[org_code] = []
            org_orders[org_code].append((order, upload))
        
        # Build response grouped by organization
        organizations_data = {}
        
        for org_code in sorted(org_orders.keys()):
            org_order_list = org_orders[org_code]
            org_upload_count = len(org_uploads.get(org_code, []))
            
            # Extract just the orders for this org
            orders_for_org = [item[0] for item in org_order_list]
            total_orders_for_org = len(orders_for_org)
            
            # Calculate status breakdown
            status_counts = {}
            for order in orders_for_org:
                status = order.status.value if hasattr(order.status, "value") else str(order.status)
                status_counts[status] = status_counts.get(status, 0) + 1
            
            status_summary = [
                OrderStatusSummary(
                    status=status,
                    count=count,
                    percentage=round((count / total_orders_for_org * 100), 2) if total_orders_for_org > 0 else 0
                )
                for status, count in sorted(status_counts.items())
            ]
            
            # Calculate order type breakdown
            order_type_counts = {}
            for order in orders_for_org:
                order_type = order.order_type or "Unspecified"
                order_type_counts[order_type] = order_type_counts.get(order_type, 0) + 1
            
            order_type_breakdown = [
                OrderTypeBreakdown(
                    order_type=order_type,
                    count=count,
                    percentage=round((count / total_orders_for_org * 100), 2) if total_orders_for_org > 0 else 0
                )
                for order_type, count in sorted(order_type_counts.items())
            ]
            
            # Build detailed order list for this org
            order_details = []
            for order, upload in org_order_list:
                order_detail = OrderDetailResponse(
                    order_id=order.id,
                    document_upload_id=order.document_upload_id,
                    organization_code=upload.organization_code if upload else None,
                    channel=upload.channel if upload else None,
                    order_type=order.order_type,
                    status=order.status.value if hasattr(order.status, "value") else str(order.status),
                    ref_ack_id=order.ref_ack_id,
                    customer_order_id=order.customer_order_id,
                    user_action=order.user_action,
                    created_at=order.created_at.isoformat() if order.created_at else None,
                    updated_at=order.updated_at.isoformat() if order.updated_at else None,
                    failure_reason=order.failure_reason,
                    document_url=upload.document_url if upload else None
                )
                order_details.append(order_detail)
            
            # Create metrics data for this organization
            organizations_data[org_code] = OrgMetricsData(
                total_orders=total_orders_for_org,
                total_uploads=org_upload_count,
                status_summary=status_summary,
                order_type_breakdown=order_type_breakdown,
                orders=order_details
            )
        
        return AdminMetricsResponse(
            organizations=organizations_data,
            query_timestamp=datetime.now(timezone.utc).isoformat()
        )
    
    except Exception as e:
        print(f"[Admin Metrics Error] {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve metrics: {str(e)}"
        )