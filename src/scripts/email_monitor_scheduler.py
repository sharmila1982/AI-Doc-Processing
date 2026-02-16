"""
Email Monitoring Scheduler
Monitors incoming unread emails every minute from specific senders
Filters by sender list and inserts attachments as base64 JSON
"""

import asyncio
import json
import base64
from datetime import datetime, timezone
from typing import List, Optional, Dict
import httpx
from .gmail_integration import GmailIntegration
import os
import tempfile
import uuid
from dotenv import load_dotenv
from google.cloud import storage
from src.config.settings import CLOUD_STORAGE_SERVICE_ACCOUNT_FILE, CLOUD_STORAGE_BUCKET_NAME, ENVIRONMENT


def _safe_b64decode(data: str) -> bytes:
    """Decode base64 or URL-safe base64, adding padding if necessary."""
    if not data:
        return b""
    try:
        # Fix padding
        padding = -len(data) % 4
        if padding:
            data += "=" * padding
        return base64.urlsafe_b64decode(data)
    except Exception:
        try:
            padding = -len(data) % 4
            if padding:
                data += "=" * padding
            return base64.b64decode(data)
        except Exception as e:
            raise


def _extract_domain_from_email(email: str) -> Optional[str]:
    """
    Extract domain name with Top-Level Domain (TLD) from email address.
    E.g., 'fe.inbox2025@outlook.com' -> 'outlook.com'
    E.g., 'rohitlucky365@gmail.com' -> 'gmail.com'
    """
    if not email:
        return None
    
    # Extract email address from "Name <email@domain.com>" format if needed
    email = email.strip()
    if '<' in email and '>' in email:
        email = email.split('<')[1].split('>')[0].strip()
    
    # Split by @ to get domain part
    if '@' not in email:
        return None
    
    domain_part = email.split('@')[1].lower()
    
    # Return the full domain with TLD
    # E.g., outlook.com -> outlook.com, gmail.com -> gmail.com
    return domain_part if domain_part else None


def _parse_forwarded_email_headers(body: str) -> Dict[str, Optional[str]]:
    """
    Parse forwarded email headers from the email body (HTML or plain text).
    Extracts From and To email addresses from forwarded message headers.
    
    Handles HTML emails with mailto links and entities.
    
    Returns a dict with 'from_address' and 'to_address' extracted from forwarded headers.
    """
    import re
    import html
    
    result = {
        'from_address': None,
        'to_address': None
    }
    
    if not body:
        return result
    
    # Decode HTML entities (&lt; -> <, &gt; -> >, &amp; -> &, etc.)
    decoded_body = html.unescape(body)
    
    # Remove HTML tags but keep the content
    # This handles <a href="...">text</a> -> text
    clean_body = re.sub(r'<[^>]+>', '', decoded_body)
    
    # Look for forwarded message section
    # This handles "---------- Forwarded message ---------" format
    forwarded_pattern = r'----+\s*(?:Forwarded message|forwarded message)\s*----+'
    forwarded_match = re.search(forwarded_pattern, clean_body, re.IGNORECASE)
    
    if forwarded_match:
        # Extract text after the forwarded message marker
        forwarded_section = clean_body[forwarded_match.end():]
    else:
        # Use the entire body if no forwarded marker found
        forwarded_section = clean_body
    
    # Extract From: email address
    # Looks for: From: ... <email@domain.com> or From: email@domain.com
    # Uses a more permissive pattern that captures the first email after "From:"
    from_pattern = r'From:.*?([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})'
    from_match = re.search(from_pattern, forwarded_section, re.IGNORECASE | re.DOTALL)
    if from_match:
        result['from_address'] = from_match.group(1).strip()
    
    # Extract To: email address
    # Looks for: To: ... <email@domain.com> or To: email@domain.com
    # Uses a more permissive pattern that captures the first email after "To:"
    to_pattern = r'To:.*?([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})'
    to_match = re.search(to_pattern, forwarded_section, re.IGNORECASE | re.DOTALL)
    if to_match:
        result['to_address'] = to_match.group(1).strip()
    
    return result

# Configuration
load_dotenv()

# Load allowed senders from environment (JSON list format), fallback to empty list
_allowed_senders_env = os.getenv("ALLOWED_SENDERS", "[]")
try:
    ALLOWED_SENDERS = json.loads(_allowed_senders_env)
except (json.JSONDecodeError, ValueError):
    print(f"[Email Monitor] Warning: Invalid JSON for ALLOWED_SENDERS, using empty list")
    ALLOWED_SENDERS = []

EMAIL_INSERTION_URL = "http://127.0.0.1:8000/api/update/email/request"
GMAIL_QUERY = 'is:unread'  # Default query for unread emails

# GCS configuration from environment settings
SERVICE_ACCOUNT_FILE = CLOUD_STORAGE_SERVICE_ACCOUNT_FILE
BUCKET_NAME = CLOUD_STORAGE_BUCKET_NAME


def upload_to_gcs(local_path: str, destination_blob_path: str) -> Optional[str]:
    """Upload a local file to GCS and return the public URL (or None on failure)."""
    if not BUCKET_NAME:
        print("[Email Monitor] BUCKET_NAME not configured; skipping GCS upload")
        return None

    final_blob_name = f"{ENVIRONMENT}/{destination_blob_path}"
    try:
        if SERVICE_ACCOUNT_FILE:
            client = storage.Client.from_service_account_json(SERVICE_ACCOUNT_FILE)
        else:
            client = storage.Client()

        bucket = client.bucket(BUCKET_NAME)
        blob = bucket.blob(final_blob_name)
        blob.upload_from_filename(local_path)
        try:
            blob.make_public()
        except Exception:
            pass
        return getattr(blob, 'public_url', None)
    except Exception as e:
        print(f"[Email Monitor] upload_to_gcs failed: {e}")
        return None


class AttachmentData:
    """Represents an email attachment"""
    def __init__(self, filename: str, content: str):
        self.filename = filename
        self.document_url = content  # base64 encoded content
    
    def to_dict(self) -> Dict:
        return {
            "filename": self.filename,
            "document_url": self.document_url
        }


class EmailMonitorScheduler:
    """Manages scheduled email monitoring"""
    
    def __init__(
        self,
        allowed_senders: Optional[List[str]] = None,
        query: str = GMAIL_QUERY,
        insertion_url: str = EMAIL_INSERTION_URL,
        interval_seconds: int = 60
    ):
        self.allowed_senders = allowed_senders or ALLOWED_SENDERS
        self.query = query
        self.insertion_url = insertion_url
        self.interval_seconds = interval_seconds
        self.gmail = None
        self.is_running = False
        self.task = None
    
    async def setup(self) -> bool:
        """Initialize Gmail connection"""
        try:
            print("[Email Monitor] Setting up Gmail integration...")
            self.gmail = GmailIntegration()
            
            if not await self.gmail.setup():
                print("[Email Monitor Error] Failed to authenticate with Gmail")
                return False
            
            print("[Email Monitor] Gmail integration ready")
            return True
        
        except Exception as e:
            print(f"[Email Monitor Error] Setup failed: {e}")
            return False
    
    def _is_sender_allowed(self, from_email: str) -> bool:
        """Check if sender is in allowed list"""
        if not from_email:
            return False
        
        # Extract email address from "Name <email@domain.com>" format
        email = from_email.strip()
        if '<' in email and '>' in email:
            email = email.split('<')[1].split('>')[0].strip()
        
        email_lower = email.lower()
        
        # Check against allowed senders (support wildcards)
        for allowed in self.allowed_senders:
            allowed_lower = allowed.lower()
            
            if allowed_lower == email_lower:
                return True
            
            # Support domain wildcard: *@company.com
            if allowed_lower.startswith('*@'):
                domain = allowed_lower[2:]
                if email_lower.endswith('@' + domain):
                    return True
        
        return False
    
    async def _process_email(self, email_data: Dict) -> bool:
        """
        Process a single email and insert into database
        
        Args:
            email_data: Email data from Gmail
        
        Returns:
            True if successfully inserted, False otherwise
        """
        try:
            from_email = email_data.get('from_email', 'unknown@example.com')
            to_email = email_data.get('to_email', '')
            subject = email_data.get('subject', '(No Subject)')
            body = email_data.get('body', '')
            attachments = email_data.get('attachments', [])
            
            # Check sender is allowed
            if not self._is_sender_allowed(from_email):
                print(f"[Email Monitor] Skipped email from {from_email} (not in allowed senders)")
                return False
            
            # print(f"\n[Email Monitor] ===== EMAIL PROCESSING STARTED =====")
            # print(f"[Email Monitor] Raw from_email: {from_email}")
            # print(f"[Email Monitor] Raw to_email: {to_email}")
            # print(f"[Email Monitor] Subject: {subject}")
            # print(f"[Email Monitor] Body length: {len(body)} characters")
            # print(f"[Email Monitor] Body content:\n{body[:500]}...")  # Print first 500 chars
            
            # Parse forwarded email headers from the body
            forwarded_headers = _parse_forwarded_email_headers(body)
            forwarded_from = forwarded_headers.get('from_address')
            forwarded_to = forwarded_headers.get('to_address')
            
            # print(f"\n[Email Monitor] Parsed forwarded headers:")
            # print(f"[Email Monitor] - Forwarded From: {forwarded_from}")
            # print(f"[Email Monitor] - Forwarded To: {forwarded_to}")
            
            # Extract domain information from forwarded headers only
            # If extraction fails for any reason, insert as None
            shipper_domain = _extract_domain_from_email(forwarded_from) if forwarded_from else None
            carrier_domain = _extract_domain_from_email(forwarded_to) if forwarded_to else None
            
            # print(f"\n[Email Monitor] Extracted domains:")
            # print(f"[Email Monitor] - Shipper Domain: {shipper_domain}")
            # print(f"[Email Monitor] - Carrier Domain: {carrier_domain}")
            # print(f"[Email Monitor] ===== EMAIL PROCESSING COMPLETE =====\n")
            
            # Convert attachments by uploading to GCS and inserting URLs
            attachments_json = None
            if attachments:
                attachments_json = []
                for attachment in attachments:
                    filename = attachment.get('filename', 'unknown')
                    content_b64 = attachment.get('content', '')

                    gcs_url = None
                    if content_b64:
                        try:
                            # Decode base64 (handle URL-safe base64 + padding) and write to temp file
                            decoded = _safe_b64decode(content_b64)
                            tmp_dir = tempfile.gettempdir()
                            uid = str(uuid.uuid4())
                            safe_name = f"{uid}-{filename}"
                            tmp_path = os.path.join(tmp_dir, safe_name)
                            with open(tmp_path, 'wb') as f:
                                f.write(decoded)

                            # Upload to GCS using helper
                            try:
                                gcs_url = upload_to_gcs(tmp_path, f"email_attachments/{safe_name}")
                                print(f"[Email Monitor] Uploaded {filename} to GCS: {gcs_url}")
                            except Exception as e_upload:
                                print(f"[Email Monitor] GCS upload failed for {filename}: {e_upload}")
                        except Exception as e_decode:
                            print(f"[Email Monitor] Failed to decode/write attachment {filename}: {e_decode}")
                        finally:
                            try:
                                if 'tmp_path' in locals() and os.path.exists(tmp_path):
                                    os.remove(tmp_path)
                            except Exception:
                                pass

                    # Send GCS URL (only if upload succeeded)
                    if gcs_url:
                        attachments_json.append({
                            "filename": filename,
                            "document_url": gcs_url
                        })
            
            # Prepare payload
            payload = {
                "from_email": from_email,
                "subject": subject,
                "body": body,
                "attachments": attachments_json,
                "shipper_domain": shipper_domain,
                "carrier_domain": carrier_domain,
                "gmail_message_id": email_data.get('email_message_id')  # RFC 5322 Message-ID for proper threading
            }
            
            headers = {
                "Content-Type": "application/json"
            }
            
            # Insert via API
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    self.insertion_url,
                    json=payload,
                    headers=headers
                )
            
            if response.status_code in (200, 201):
                result = response.json()
                email_id = result.get('email_request_id', 'unknown')
                print(f"[Email Monitor] Successfully inserted email ID: {email_id}")
                # Mark the Gmail message as read if possible
                try:
                    if self.gmail and getattr(self.gmail, 'fetcher', None):
                        msg_id = email_data.get('message_id')
                        if msg_id:
                            marked = await self.gmail.fetcher.mark_as_read(msg_id)
                            if marked:
                                print(f"[Email Monitor] Marked message {msg_id} as read")
                            else:
                                print(f"[Email Monitor] Failed to mark message {msg_id} as read")
                except Exception as e:
                    print(f"[Email Monitor] Error marking message as read: {e}")
                return True
            else:
                print(f"[Email Monitor] Failed to insert email: {response.status_code} - {response.text}")
                return False
        
        except Exception as e:
            print(f"[Email Monitor] Error processing email: {e}")
            return False
    
    async def _fetch_and_process_emails(self) -> Dict:
        """Fetch unread emails and process them"""
        try:
            if not self.gmail:
                return {
                    'success': False,
                    'message': 'Gmail not initialized',
                    'processed': 0,
                    'filtered': 0,
                    'errors': 0
                }
            
            print(f"\n[Email Monitor] Checking for unread emails... (Query: {self.query})")
            
            # Fetch unread emails
            emails = await self.gmail.fetcher.fetch_emails(
                max_results=20,  # Check up to 20 unread emails per minute
                query=self.query
            )
            
            if not emails:
                print("[Email Monitor] No unread emails found")
                return {
                    'success': True,
                    'message': 'No unread emails',
                    'processed': 0,
                    'filtered': 0,
                    'errors': 0
                }
            
            print(f"[Email Monitor] Found {len(emails)} unread email(s)")
            
            processed_count = 0
            filtered_count = 0
            error_count = 0
            
            # Process each email
            for email in emails:
                # Check sender first
                if not self._is_sender_allowed(email.get('from_email')):
                    filtered_count += 1
                    continue
                
                # Process email
                if await self._process_email(email):
                    processed_count += 1
                else:
                    error_count += 1
            
            result = {
                'success': True,
                'message': f'Processed {processed_count} emails',
                'processed': processed_count,
                'filtered': filtered_count,
                'errors': error_count
            }
            
            print(f"[Email Monitor] Result: Processed={processed_count}, Filtered={filtered_count}, Errors={error_count}")
            
            return result
        
        except Exception as e:
            print(f"[Email Monitor] Error fetching/processing emails: {e}")
            return {
                'success': False,
                'message': str(e),
                'processed': 0,
                'filtered': 0,
                'errors': 1
            }
    
    async def _scheduler_loop(self):
        """Main scheduler loop - runs every minute"""
        print(f"[Email Monitor] Scheduler started (interval: {self.interval_seconds} seconds)")
        
        while self.is_running:
            try:
                await self._fetch_and_process_emails()
            except Exception as e:
                print(f"[Email Monitor] Scheduler error: {e}")
            
            # Wait for next interval
            await asyncio.sleep(self.interval_seconds)
    
    async def start(self) -> bool:
        """Start the scheduler"""
        try:
            if self.is_running:
                print("[Email Monitor] Scheduler already running")
                return True
            
            if not await self.setup():
                return False
            
            self.is_running = True
            self.task = asyncio.create_task(self._scheduler_loop())
            
            print("[Email Monitor] Scheduler started successfully")
            return True
        
        except Exception as e:
            print(f"[Email Monitor] Failed to start scheduler: {e}")
            return False
    
    async def stop(self):
        """Stop the scheduler"""
        try:
            self.is_running = False
            
            if self.task:
                self.task.cancel()
                try:
                    await self.task
                except asyncio.CancelledError:
                    pass
            
            print("[Email Monitor] Scheduler stopped")
        
        except Exception as e:
            print(f"[Email Monitor] Error stopping scheduler: {e}")
    
    async def run_once(self) -> Dict:
        """Run monitoring once (for testing)"""
        if not self.gmail:
            if not await self.setup():
                return {
                    'success': False,
                    'message': 'Failed to initialize Gmail'
                }
        
        return await self._fetch_and_process_emails()
    
    def set_allowed_senders(self, senders: List[str]):
        """Update allowed senders list"""
        self.allowed_senders = senders
        print(f"[Email Monitor] Updated allowed senders: {', '.join(senders)}")
    
    def add_allowed_sender(self, sender: str):
        """Add a sender to allowed list"""
        if sender not in self.allowed_senders:
            self.allowed_senders.append(sender)
            print(f"[Email Monitor] Added sender: {sender}")
    
    def remove_allowed_sender(self, sender: str):
        """Remove a sender from allowed list"""
        if sender in self.allowed_senders:
            self.allowed_senders.remove(sender)
            print(f"[Email Monitor] Removed sender: {sender}")


# Global scheduler instance
_email_monitor_scheduler: Optional[EmailMonitorScheduler] = None


def get_email_monitor_scheduler() -> EmailMonitorScheduler:
    """Get or create the global scheduler instance"""
    global _email_monitor_scheduler
    
    if _email_monitor_scheduler is None:
        _email_monitor_scheduler = EmailMonitorScheduler(
            allowed_senders=ALLOWED_SENDERS,
            query=GMAIL_QUERY,
            insertion_url=EMAIL_INSERTION_URL,
            interval_seconds=60  # Run every 60 seconds (1 minute)
        )
    
    return _email_monitor_scheduler


async def start_email_monitor_scheduler() -> bool:
    """Start the email monitoring scheduler"""
    scheduler = get_email_monitor_scheduler()
    return await scheduler.start()


async def stop_email_monitor_scheduler():
    """Stop the email monitoring scheduler"""
    scheduler = get_email_monitor_scheduler()
    await scheduler.stop()


async def run_email_monitor_once() -> Dict:
    """Run email monitoring once (for testing)"""
    scheduler = get_email_monitor_scheduler()
    return await scheduler.run_once()
