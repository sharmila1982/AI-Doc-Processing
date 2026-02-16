import restate
import aiohttp
import asyncio
import os
from dotenv import load_dotenv
import restate
from datetime import timedelta, datetime, timezone
import asyncio
import os
import json
import uuid
import time
import functools
import httpx
from typing import Tuple, Optional
from google.cloud import storage
# Import whatever helper functions and models you have in your project
# Make sure these imports match your project structure.
from src.core.extractors import pdf_extractor
from src.database import get_db  # this is the same dependency used by FastAPI
from src.models import (
    DocumentUpload,
    DocumentUploadStatus,
    DocumentOrder,
    DocumentOrderStatus,
    ExtractedDataRevision,
    ExtractedDataRevision,
    EmailRequest,
    EmailRequestStatus
)
from src.services import gcs_service
from concurrent.futures import ThreadPoolExecutor  # your existing executor for CPU work
from sqlalchemy.orm import Session
from dotenv import load_dotenv

load_dotenv()

ORDER_STATUS_URL = os.getenv("ORDER_STATUS_URL")
CSV_EXTERNAL_URL = os.getenv("CSV_EXTERNAL_URL")
CSV_EXTERNAL_AUTH_KEY = os.getenv("CSV_EXTERNAL_AUTH_KEY")
FE_UI_BASE_URL = os.getenv("FE_UI_BASE_URL")

upload_service = restate.Service("UploadProcessorService")

load_dotenv()

AI_TOKEN = os.getenv("AI_API_TOKEN")

HEADERS = {
    "Authorization": f"Bearer {AI_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
    "User-Agent": "PythonClient/1.0"
}

track_service = restate.Service("TrackOrderService")


def _open_db_from_get_db() -> Tuple[Session, object]:
    """
    Use your get_db dependency (usually a generator) to obtain a Session object
    and return both the session and generator so we can close it later.
    """
    db_gen = get_db()
    try:
        db = next(db_gen)
    except TypeError:
        # If get_db is a simple function that returns a Session (not a generator),
        # then just use it directly.
        db = db_gen
        db_gen = None
    return db, db_gen


async def fetch_status_once(session, url: str):
    try:
        async with session.get(url, headers=HEADERS, allow_redirects=False) as resp:

            print("[Fetch] Status:", resp.status)
            body = await resp.text()
            print("[Fetch] Body:", body)

            # Handle redirect manually
            if resp.status in (301, 302, 307, 308):
                redirect_url = resp.headers.get("Location")
                if redirect_url.startswith("/"):
                    redirect_url = f"http://api-beta.AI.com{redirect_url}"

                print("Redirect URL:", redirect_url)

                async with session.get(redirect_url, headers=HEADERS) as r2:
                    print("[Redirect] Status:", r2.status)
                    body2 = await r2.text()
                    print("[Redirect] Body:", body2)

                    if r2.status != 200:
                        return None, None, []

                    data2 = await r2.json()
                    return data2.get("status"), data2.get("customerOrderId"), data2.get("errorMessages", [])

            # Unauthorized
            if resp.status == 401:
                return "401", None, []

            # Non-200 error
            if resp.status != 200:
                return None, None, []

            data = await resp.json()
            return data.get("status"), data.get("customerOrderId"), data.get("errorMessages", [])

    except Exception as e:
        print("Request error:", e)
        return None, None, []


async def get_status_with_retry(
        ctx: restate.Context,
        ack_id: str,
        max_retries: int = 10
):
    """
    Retry logic with exponential backoff using Restate durable timers.
    - Retries when status is unavailable/None OR when status is 'PROCESSING'
    - Exponential interval: 2^n seconds
    - Max delay capped at 6 minutes (360 seconds)
    - Max retries: 10
    - Returns 'TIMEOUT' if status remains unavailable after all retries
    - Returns final status as-is if it remains 'PROCESSING' after all retries
    - Also returns errorMessages list
    """
    url = f"{ORDER_STATUS_URL}{ack_id}"
    last_status = None
    last_customer_order_id = None
    last_error_messages = []

    for attempt in range(1, max_retries + 1):
        print(f"🔁 Attempt {attempt}/{max_retries} → {ack_id}")

        # Define async runner for ctx.run
        async def fetch_runner():
            async with aiohttp.ClientSession() as session:
                status, cust_id, errors = await fetch_status_once(session, url)
                # Ensure we always return 3 values
                return (status, cust_id, errors if errors else [])

        # Execute the status check as a durable step
        try:
            result = await ctx.run(
                f"fetch_status_attempt_{attempt}",
                fetch_runner
            )
            # Handle both 2-value and 3-value returns for backward compatibility
            if isinstance(result, tuple) and len(result) == 2:
                status, customer_order_id = result
                error_messages = []
            else:
                status, customer_order_id, error_messages = result
        except ValueError:
            # Fallback if unpacking fails
            status, customer_order_id, error_messages = None, None, []

        last_status = status
        last_customer_order_id = customer_order_id
        last_error_messages = error_messages if error_messages else []

        # Check if status is available and NOT 'PROCESSING'
        if status is not None and status != "" and status != "PROCESSING":
            print(f"✅ Final status received: {status}")
            if status == "COMPLETED":
                print("🎉 Order Completed!")
            return status, customer_order_id, last_error_messages

        # Status is unavailable or still PROCESSING - need to retry
        if status is None or status == "":
            print(f"⚠️ Status unavailable on attempt {attempt}")
        else:
            print(f"⏳ Status is PROCESSING on attempt {attempt}")

        # Calculate exponential backoff delay with cap at 6 minutes
        if attempt < max_retries:
            delay_seconds = min(2 ** attempt, 360)  # Cap at 6 minutes (360 seconds)
            print(f"⏳ Retrying in {delay_seconds} seconds...\n")

            # Use Restate's durable sleep instead of asyncio.sleep
            await ctx.sleep(timedelta(seconds=delay_seconds))

    # All retries exhausted - return appropriate final status
    if last_status is None or last_status == "":
        print(f"⚠️ Max retries reached. Status still unavailable. Returning TIMEOUT.")
        return "TIMEOUT", last_customer_order_id, last_error_messages
    else:
        print(f"⚠️ Max retries reached. Final status: {last_status}")
        return last_status, last_customer_order_id, last_error_messages


@track_service.handler("trackOrder")
async def track_order(ctx: restate.Context, payload: dict):
    ack_id = payload["ack_id"]

    # Call the retry function with the Restate context
    final_status, customer_order_id, error_messages = await get_status_with_retry(
        ctx,
        ack_id,
        max_retries=10
    )

    return {
        "ack_id": ack_id,
        "status": final_status,
        "customerOrderId": customer_order_id,
        "errorMessages": error_messages
    }


@track_service.handler("processUpload")
async def process_upload(ctx: restate.Context, payload: dict):
    """
    payload expected keys:
      - filename (final filename used locally, e.g. sanitized + uuid + .pdf or original filename)
      - local_filepath (absolute or relative path to saved file)
      - account_name
      - organization_code
      - warehouse_code
      - account_code
      - organization_id
      - file_content_type (optional)
    """

    # Unpack payload values (mirror original variable names)
    filename = payload.get("filename")
    local_filepath = payload.get("local_filepath")
    account_name = payload.get("account_name", "")
    organization_code = payload.get("organization_code", "")
    warehouse_code = payload.get("warehouse_code", "")
    account_code = payload.get("account_code", "")
    organization_id = payload.get("organization_id", "")
    auto_customer_order_no = payload.get("auto_customer_order_no")
    channel = payload.get("channel", "ui")

    # Optional: content type if provided
    file_content_type = payload.get("file_content_type")
    email_ref_id = payload.get("email_ref_id")
    # Validate email_ref_id: convert 0 or invalid values to None
    if email_ref_id is not None and email_ref_id <= 0:
        email_ref_id = None
    shipper_domain = payload.get("shipper_domain")
    carrier_domain = payload.get("carrier_domain")

    # We'll create document_upload variable later same as original code
    document_upload = None

    # Access DB session using your get_db() (Option A)
    db, db_gen = _open_db_from_get_db()

    try:
        # Read file bytes if needed for CSV/XLSX handling (original endpoint read file bytes)
        # But here, we already have the file saved locally; read bytes only when needed.
        file_extension = filename.split(".")[-1].lower() if filename else ""
        print(f"[Restate] Processing file: {filename} (ext: {file_extension})")

        # For non-csv/xlsx, ensure extension is pdf-like
        if file_extension not in ["pdf", "PDF"]:
            # Remove local file on unsupported types (original raised HTTPException; here we return error)
            try:
                os.remove(local_filepath)
            except Exception:
                pass
            return {"message": "error", "type": "Unsupported file type"}

        # The original endpoint sanitized filename and used uu_id etc. We assume filename already sanitized
        # If not sanitized in FastAPI side, you may sanitize here similarly.
        # Save locally first - in our case file already saved by FastAPI
        if not os.path.exists(local_filepath):
            return {"message": "error", "type": "local file missing"}

        uuid_str = str(uuid.uuid4())  # just in case you need a new UUID here
        # Upload to GCS (reuse original bucket and blob naming)
        gcs_blob_name = f"uploads/{uuid_str}-{filename}"
        try:
            gcs_url = gcs_service.upload_to_gcs(local_filepath, gcs_blob_name)
        except Exception as e_upload:
            print(f"[ERROR] upload_to_gcs failed: {e_upload}")
            # we can still proceed to create DB record marking error if desired
            gcs_url = None

        print(
            f"|INFO   | File name: {filename}, - Account name: {account_name}, - Organization Code: {organization_code}")

        # Create DocumentUpload record (same as original)
        document_upload = DocumentUpload(
            document_url=gcs_url,
            document_filename=filename,
            status=DocumentUploadStatus.Processing,
            organization_code=organization_code,
            account_code=account_code,
            warehouse_code=warehouse_code,
            channel=channel,
            email_ref_id=email_ref_id
        )
        db.add(document_upload)
        db.commit()
        db.refresh(document_upload)

        start_time = time.time()
        func = functools.partial(
            pdf_extractor,
            filename,
            local_filepath,
            account_name,
            organization_code,
            warehouse_code,
            account_code
        )
        executor = ThreadPoolExecutor(max_workers=10)
        loop = asyncio.get_running_loop()
        details = await loop.run_in_executor(executor, func)

        # Remove local file as original code did
        try:
            os.remove(local_filepath)
        except Exception:
            pass

        print(f"|INFO   | Processing Time: {time.time() - start_time}")

        if details:
            # Normalize details to JSON-compatible structure just like original
            details = json.loads(json.dumps(details))

            # Flatten the result if it contains nested lists (multi-order pages)
            flattened_details = []
            for item in details:
                if isinstance(item, list):
                    # If item is a list, extend flattened_details with it
                    flattened_details.extend(item)
                else:
                    # If item is a dict, append it
                    flattened_details.append(item)

            details = flattened_details

            # If a single-element list with Failed, handle failure path (exactly like original)
            if isinstance(details, list) and len(details) == 1 and isinstance(details[0], dict) and details[0].get(
                    "status") == "Failed":
                failure_reason = details[0].get("reason", "Unknown error")
                try:
                    document_upload.status = DocumentUploadStatus.Error
                    db.commit()
                except Exception:
                    pass

                # Ensure attachments array present on failure extracted_info
                failure_info = details[0]
                existing_attachments = failure_info.get("attachments") or []
                new_attachment = {"document_url": failure_info.get("order_ref_document_url"), "document_tag": "BOL"}
                # Append new attachment if not already present
                if not any(a.get("document_url") == new_attachment.get("document_url") and a.get(
                        "document_tag") == new_attachment.get("document_tag") for a in existing_attachments):
                    existing_attachments.append(new_attachment)
                failure_info["attachments"] = existing_attachments

                # Add shipper_domain and carrier_domain if provided (from email channel)
                if shipper_domain:
                    failure_info["shipper_domain"] = shipper_domain
                if carrier_domain:
                    failure_info["carrier_domain"] = carrier_domain
                if channel == "email":
                    failure_info["source_from"] = "EMAIL"

                order_record = DocumentOrder(
                    document_upload_id=document_upload.id,
                    order_ref_document_url=None,
                    status=DocumentOrderStatus.Exception,
                    ref_ack_id=None
                )
                db.add(order_record)
                db.commit()
                db.refresh(order_record)

                revision = ExtractedDataRevision(
                    document_order_id=order_record.id,
                    extracted_info=failure_info
                )
                db.add(revision)
                db.commit()

                return {"message": "error", "type": failure_reason}

            # Otherwise treat details as list of orders
            orders_list = details if isinstance(details, list) else [details]
            created_orders = []
            shared_order_ref_url = None  # For single order per page, all orders share same PDF
            pdf_upload_cache = {}  # Cache of normalized_path -> gcs_url to avoid re-uploading same PDF
            files_to_remove = []  # Track files to remove after all orders are processed

            for idx, order in enumerate(orders_list):
                # Upload split PDF to GCS
                split_pdf_path = order.get("pdf_path") or order.get("_split_pdf_path")
                order_ref_url = shared_order_ref_url  # Default to previously uploaded URL

                if split_pdf_path:
                    split_pdf_path = os.path.abspath(os.path.normpath(split_pdf_path))
                    
                    # Check if this PDF was already uploaded
                    if split_pdf_path in pdf_upload_cache:
                        print(f"[DEBUG] Reusing cached URL for split PDF: {split_pdf_path}")
                        order_ref_url = pdf_upload_cache[split_pdf_path]
                        # Store this URL for subsequent orders (in case of single order per page)
                        if shared_order_ref_url is None:
                            shared_order_ref_url = order_ref_url
                    elif os.path.exists(split_pdf_path):
                        try:
                            split_filename = os.path.basename(split_pdf_path)
                            uuid_str = str(uuid.uuid4())
                            split_gcs_blob = f"orders/{uuid_str}-{split_filename}"
                            order_ref_url = gcs_service.upload_to_gcs(split_pdf_path, split_gcs_blob)
                            # Cache this URL for potential reuse
                            pdf_upload_cache[split_pdf_path] = order_ref_url
                            # Store this URL for subsequent orders (in case of single order per page)
                            if shared_order_ref_url is None:
                                shared_order_ref_url = order_ref_url
                            # Mark file for removal after all orders processed
                            if split_pdf_path not in files_to_remove:
                                files_to_remove.append(split_pdf_path)
                        except Exception as ex_upload:
                            print(f"[ERROR] Upload failed for {split_pdf_path}: {ex_upload}")
                    else:
                        print(f"[DEBUG] Split PDF not found at normalized path: {split_pdf_path}. Using shared URL if available: {shared_order_ref_url}")
                else:
                    print(f"[DEBUG] Split PDF path missing for order {idx}, using shared URL: {shared_order_ref_url}")

                # Remove pdf_path entry just like original
                order.pop("pdf_path", None)

                # Append attachments array to the extracted_info before creating the order
                existing_attachments = order.get("attachments") or []
                new_attachment = {"document_url": order_ref_url, "document_tag": "BOL"}
                if not any(a.get("document_url") == new_attachment.get("document_url") and a.get(
                        "document_tag") == new_attachment.get("document_tag") for a in existing_attachments):
                    existing_attachments.append(new_attachment)
                order["attachments"] = existing_attachments

                # Add shipper_domain and carrier_domain if provided (from email channel)
                if shipper_domain:
                    order["shipper_domain"] = shipper_domain
                    order["shipper_code"] = shipper_domain
                if carrier_domain:
                    order["carrier_domain"] = carrier_domain
                    order["carrier_code"] = carrier_domain
                if channel == "email":
                    order["source_from"] = "EMAIL"

                order_record = DocumentOrder(
                    document_upload_id=document_upload.id,
                    order_ref_document_url=order_ref_url,
                    status=DocumentOrderStatus.Unverified,
                    ref_ack_id=None,
                    order_type=order.get("order_type")
                )
                db.add(order_record)
                db.commit()
                db.refresh(order_record)
                created_orders.append(order_record)
                revision = ExtractedDataRevision(
                    document_order_id=order_record.id,
                    extracted_info=order
                )
                db.add(revision)
            db.commit()

            # Clean up all split PDF files after all orders have been processed
            for file_path in files_to_remove:
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        print(f"[INFO] Removed split PDF: {file_path}")
                except Exception as ex_rm:
                    print(f"[WARN] Failed to remove local split PDF: {file_path} - {ex_rm}")

            # Mark document upload as completed
            document_upload.status = DocumentUploadStatus.Completed
            db.commit()

            response_orders = []
            for order_record, info in zip(created_orders, orders_list):
                response_orders.append({
                    "order_id": order_record.id,
                    "order_ref_document_url": order_record.order_ref_document_url,
                    "status": order_record.status.value,
                    "extracted_info": info
                })

            # If channel is 'email', call /api/status for all orders and send consolidated reply
            if channel == "email":
                print(f"[Restate] Channel is 'email'. Processing {len(created_orders)} orders for email reply...")
                status_url = "http://127.0.0.1:8000/api/status"
                
                # Collect order information for consolidated email
                all_orders_info = []
                all_status_succeeded = True
                email_req = None
                now = datetime.now()
                
                # Get email_ref_id from document_upload
                email_req_id = document_upload.email_ref_id if document_upload else None
                if email_req_id:
                    email_req = db.query(EmailRequest).filter(EmailRequest.id == email_req_id).first()
                
                # Call /api/status for each order and collect their information
                for order_record in created_orders:
                    try:
                        status_payload = {
                            "order_id": order_record.id,
                            "action": "created"
                        }
                        print(f"[Restate] (email) Calling /api/status for order_id={order_record.id}")
                        
                        async with httpx.AsyncClient(timeout=30) as client:
                            status_response = await client.post(status_url, json=status_payload)

                        # Collect order info for consolidated email (regardless of success/failure)
                        order_info = {
                            "order_id": order_record.id,
                            "order_ref_document_url": order_record.order_ref_document_url,
                            "status": order_record.status.value
                        }
                        
                        customer_order_id = None
                        api_status_from_response = None
                        error_message_from_response = None
                        
                        if status_response.status_code in (200, 201):
                            print(f"[Restate] (email) /api/status succeeded for order_id={order_record.id}")
                            
                            # Try to extract status and data from response
                            try:
                                response_data = status_response.json()
                                print(f"[Restate] (email) Response data: {response_data}")
                                api_status_from_response = response_data.get("status", "").upper()
                                external_status = response_data.get("external_status", "").upper()
                                customer_order_id = response_data.get("customerOrderId") or response_data.get("customer_order_id") or response_data.get("data", {}).get("customerOrderId")
                                error_messages_list = response_data.get("errorMessages", [])
                                if error_messages_list:
                                    error_message_from_response = error_messages_list[0] if isinstance(error_messages_list, list) else error_messages_list
                                print(f"[Restate] (email) Status from response: {api_status_from_response}, external_status: {external_status}, customer_order_id: {customer_order_id}")
                            except Exception as e:
                                print(f"[Restate] (email) Could not parse response JSON: {e}")
                            
                            # Check if response status or external_status indicates an error
                            if (api_status_from_response and api_status_from_response in ["EXCEPTION", "ERROR", "FAILED"]) or (external_status and external_status in ["EXCEPTION", "ERROR", "FAILED"]):
                                all_status_succeeded = False
                                order_info["api_status"] = "FAILED"
                                order_info["api_error"] = error_message_from_response or f"Status: {api_status_from_response or external_status}"
                                print(f"[Restate] (email) Response indicates failure: {api_status_from_response or external_status}")
                            else:
                                order_info["api_status"] = "SUCCESS"
                                # Re-query the database to get updated customer_order_id after API call
                                db.refresh(order_record)
                                if not customer_order_id:
                                    customer_order_id = order_record.customer_order_id
                                print(f"[Restate] (email) From DB after refresh: customer_order_id={customer_order_id}")
                            
                        else:
                            all_status_succeeded = False
                            order_info["api_status"] = "FAILED"
                            order_info["api_error"] = f"{status_response.status_code} - {status_response.text}"
                            print(f"[Restate] (email) /api/status failed for order_id={order_record.id}: {status_response.status_code} - {status_response.text}")
                        
                        # If still no customer_order_id, try extracted_info
                        if not customer_order_id:
                            extracted_revision = db.query(ExtractedDataRevision).filter(
                                ExtractedDataRevision.document_order_id == order_record.id
                            ).first()
                            if extracted_revision:
                                extracted_info = extracted_revision.extracted_info
                                customer_order_id = extracted_info.get("customerOrderId") or extracted_info.get("customer_order_id")
                                print(f"[Restate] (email) Extracted customer_order_id from extracted_info: {customer_order_id}")
                        
                        order_info["customer_order_id"] = customer_order_id
                        print(f"[Restate] (email) Final customer_order_id for order {order_record.id}: {customer_order_id}")
                        all_orders_info.append(order_info)
                        
                    except Exception as e:
                        all_status_succeeded = False
                        order_info = {
                            "order_id": order_record.id,
                            "order_ref_document_url": order_record.order_ref_document_url,
                            "status": order_record.status.value,
                            "api_status": "ERROR",
                            "api_error": str(e),
                            "customer_order_id": order_record.customer_order_id
                        }
                        all_orders_info.append(order_info)
                        print(f"[Restate] (email) Error calling /api/status for order_id={order_record.id}: {e}")
                
                # Update EmailRequest status based on overall result
                if email_req:
                    if all_status_succeeded:
                        email_req.status = EmailRequestStatus.Processed
                        email_req.processed_at = now
                        db.commit()
                        print(f"[Restate] (email) EmailRequest {email_req_id} marked Processed")
                    else:
                        email_req.status = EmailRequestStatus.Failed
                        email_req.processed_at = now
                        db.commit()
                        print(f"[Restate] (email) EmailRequest {email_req_id} marked Failed")
                
                # Send single consolidated acknowledgement email with all order information (on success or failure)
                if all_orders_info and email_req:
                    try:
                        from src.scripts.gmail_integration import GmailIntegration
                        
                        gmail = GmailIntegration()
                        if await gmail.setup():
                            # Build generic acknowledgement body for all orders
                            successful_orders = []
                            failed_orders = []
                            
                            for i, order_info in enumerate(all_orders_info, 1):
                                api_status = order_info.get("api_status", "UNKNOWN")
                                if api_status in ["FAILED", "ERROR"] or order_info["status"] == "Exception":
                                    failed_orders.append((i, order_info))
                                else:
                                    successful_orders.append((i, order_info))
                            
                            # Build generic acknowledgement template
                            ack_body = "Hi,\n\n"
                            ack_body += f"We have successfully processed the attachments and {len(successful_orders)} orders created and {len(failed_orders)} failed."
                            
                            if successful_orders:
                                ack_body += "\n\nPlease find the orders below:\n\n"
                                for i, order_info in successful_orders:
                                    cust_id = order_info.get("customer_order_id")
                                    if cust_id:
                                        ack_body += f"- {FE_UI_BASE_URL}/orders/{cust_id}/details\n"
                            
                            ack_body += f"\n\nPlease reach out to support to report an issue with the failed orders. (ABLE_E-{email_req_id})\n\n"
                            ack_body += "Thank you!"
                            
                            success, msg_id = await gmail.send_acknowledgement_email(
                                to_address=email_req.from_email,
                                subject="Re: " + email_req.subject,
                                body=ack_body,
                                reply_to_message_id=email_req.gmail_message_id
                            )
                            if success:
                                print(f"[Restate] Consolidated acknowledgement email sent to {email_req.from_email} with {len(all_orders_info)} order(s)")
                            else:
                                print(f"[Restate] Failed to send consolidated acknowledgement email: {msg_id}")
                        else:
                            print(f"[Restate] Failed to setup Gmail for acknowledgement")
                    except Exception as e_ack:
                        print(f"[Restate] Error sending consolidated acknowledgement email: {e_ack}")
                        import traceback
                        print(traceback.format_exc())

            return {"message": "success", "document_upload_id": document_upload.id, "orders": response_orders}

        # If no details returned from extractor
        return {"message": "error", "type": "no_details_returned"}

    except Exception as e:
        print("[Restate Exception]", e)
        try:
            if document_upload:
                document_upload.status = DocumentUploadStatus.Error
                db.commit()
        except Exception:
            pass

        try:
            order_record = DocumentOrder(
                document_upload_id=document_upload.id if document_upload else None,
                order_ref_document_url=None,
                status=DocumentOrderStatus.Exception,
                ref_ack_id=None
            )
            db.add(order_record)
            db.commit()
            db.refresh(order_record)

            revision = ExtractedDataRevision(
                document_order_id=order_record.id,
                extracted_info={"error": str(e)}
            )
            db.add(revision)
            db.commit()
        except Exception:
            pass

        return {"message": "error", "type": "Unable to process", "error": str(e)}

    finally:
        # Close DB generator if used
        try:
            if db_gen is not None:
                try:
                    db_gen.close()
                except Exception:
                    pass
        except Exception:
            pass


app = restate.app(services=[track_service])

if __name__ == "__main__":
    import hypercorn
    import hypercorn.asyncio

    conf = hypercorn.Config()
    conf.bind = ["0.0.0.0:9080"]

    print("\n🚀 Restate Worker Started on port 9080")
    asyncio.run(hypercorn.asyncio.serve(app, conf))
