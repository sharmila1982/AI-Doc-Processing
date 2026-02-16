"""
Gmail Integration Module
Handles OAuth connection, email fetching, and insertion into email_requests table
"""

import os
import json
import base64
import pickle
import re
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.api_core.retry import Retry
from google.api_core.exceptions import GoogleAPIError
import httpx
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple
import mimetypes
from src.config.settings import GMAIL_OAUTH_CREDENTIALS_FILE, GMAIL_TOKEN_FILE

# Gmail API scopes (need modify to change labels/read state)
SCOPES = ['https://www.googleapis.com/auth/gmail.modify']

# Configuration from environment/settings
CREDENTIALS_FILE = GMAIL_OAUTH_CREDENTIALS_FILE
TOKEN_FILE = GMAIL_TOKEN_FILE
API_ENDPOINT = "http://127.0.0.1:8000/api/update/email/request"


class GmailAuthenticator:
    """Handle Gmail OAuth authentication"""
    
    def __init__(self, credentials_file: str = CREDENTIALS_FILE):
        self.credentials_file = credentials_file
        self.credentials = None
    
    def authenticate(self) -> Optional[Credentials]:
        """
        Authenticate with Gmail API.
        Returns Credentials object if successful, None otherwise.
        """
        try:
            # Load existing token if available
            if os.path.exists(TOKEN_FILE):
                with open(TOKEN_FILE, 'rb') as token:
                    self.credentials = pickle.load(token)

            # If credentials exist, ensure they include required scopes
            needs_flow = False
            if not self.credentials:
                needs_flow = True
            else:
                creds_scopes = getattr(self.credentials, 'scopes', None)
                if not creds_scopes or not set(SCOPES).issubset(set(creds_scopes)):
                    needs_flow = True

            # If credentials need reauthorization, run OAuth flow to obtain required scopes
            if needs_flow:
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_file,
                    SCOPES
                )
                self.credentials = flow.run_local_server(port=0)
                # Save token for future use
                with open(TOKEN_FILE, 'wb') as token:
                    pickle.dump(self.credentials, token)
            else:
                # Refresh token if expired
                if self.credentials and self.credentials.expired and self.credentials.refresh_token:
                    self.credentials.refresh(Request())
            
            print("[Gmail Auth] Authentication successful")
            return self.credentials
        
        except FileNotFoundError:
            print(f"[Gmail Auth Error] Credentials file not found: {self.credentials_file}")
            return None
        except Exception as e:
            print(f"[Gmail Auth Error] Authentication failed: {e}")
            return None


class GmailFetcher:
    """Fetch emails and attachments from Gmail"""
    
    def __init__(self, credentials: Credentials):
        self.credentials = credentials
        self.gmail_api_url = "https://www.googleapis.com/gmail/v1/users/me"
    
    async def fetch_emails(
        self, 
        max_results: int = 5, 
        query: str = "is:unread"
    ) -> List[Dict]:
        """
        Fetch emails from Gmail API.
        
        Args:
            max_results: Maximum number of emails to fetch
            query: Gmail query string (e.g., "is:unread", "from:someone@example.com")
        
        Returns:
            List of email dictionaries with details and attachments
        """
        try:
            headers = {
                'Authorization': f'Bearer {self.credentials.token}'
            }
            
            # List messages
            async with httpx.AsyncClient() as client:
                list_response = await client.get(
                    f"{self.gmail_api_url}/messages",
                    headers=headers,
                    params={
                        'q': query,
                        'maxResults': max_results
                    }
                )
            
            if list_response.status_code != 200:
                print(f"[Gmail Fetch Error] Failed to list messages: {list_response.status_code}")
                return []
            
            messages = list_response.json().get('messages', [])
            emails = []
            
            # Fetch details for each message
            for message in messages:
                email_data = await self._fetch_message_details(
                    message['id'], 
                    headers
                )
                if email_data:
                    emails.append(email_data)
            
            print(f"[Gmail Fetch] Successfully fetched {len(emails)} emails")
            return emails
        
        except Exception as e:
            print(f"[Gmail Fetch Error] {e}")
            return []
    
    async def _fetch_message_details(
        self, 
        message_id: str, 
        headers: Dict
    ) -> Optional[Dict]:
        """
        Fetch full message details and attachments.
        
        Args:
            message_id: Gmail message ID
            headers: Authorization headers
        
        Returns:
            Dictionary with email details and attachments
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.gmail_api_url}/messages/{message_id}",
                    headers=headers,
                    params={'format': 'full'}
                )
            
            if response.status_code != 200:
                print(f"[Gmail Message Error] Failed to fetch message {message_id}: {response.status_code}")
                return None
            
            message = response.json()
            payload = message.get('payload', {})
            headers_list = payload.get('headers', [])
            
            # Extract email details
            # Extract and normalize sender email (strip display name if present)
            raw_from = self._get_header_value(headers_list, 'From')
            from_email = self._extract_email_address(raw_from)

            email_data = {
                'message_id': message_id,
                'email_message_id': self._get_header_value(headers_list, 'Message-ID'),  # RFC 5322 Message-ID for threading
                'from_email': from_email,
                'subject': self._get_header_value(headers_list, 'Subject'),
                'body': await self._get_body(payload),
                'attachments': await self._fetch_attachments(
                    message_id, 
                    payload, 
                    headers
                ),
                'received_at': self._get_header_value(headers_list, 'Date')
            }
            
            return email_data
        
        except Exception as e:
            print(f"[Gmail Message Error] Failed to process message {message_id}: {e}")
            return None

    def _extract_email_address(self, header_value: str) -> str:
        """Return only the email address from a header like 'Name <email@domain.com>'."""
        if not header_value:
            return ''

        # If angle brackets present, take what's inside
        if '<' in header_value and '>' in header_value:
            try:
                return header_value.split('<')[1].split('>')[0].strip()
            except Exception:
                pass

        # Fallback: regex find first email-like token
        m = re.search(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', header_value)
        if m:
            return m.group(0)

        return header_value.strip()

    async def mark_as_read(self, message_id: str) -> bool:
        """Remove the UNREAD label from a message (mark as read)."""
        try:
            if not message_id:
                return False

            headers = {
                'Authorization': f'Bearer {self.credentials.token}',
                'Content-Type': 'application/json'
            }

            url = f"{self.gmail_api_url}/messages/{message_id}/modify"
            body = {"removeLabelIds": ["UNREAD"]}

            async with httpx.AsyncClient() as client:
                resp = await client.post(url, headers=headers, json=body)

            if resp.status_code in (200, 204):
                return True
            # Some responses return 200 with body
            if resp.status_code == 200:
                return True
            print(f"[Gmail Mark Read] Failed to mark {message_id} as read: {resp.status_code} {resp.text}")
            return False

        except Exception as e:
            print(f"[Gmail Mark Read Error] {e}")
            return False
    
    async def send_email(
        self,
        to_address: str,
        subject: str,
        body: str,
        reply_to_message_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Send an email using Gmail API. If reply_to_message_id is provided, 
        the email will be sent as a reply in the same thread.
        
        Args:
            to_address: Recipient email address
            subject: Email subject
            body: Email body (plain text)
            reply_to_message_id: Optional Gmail message ID to reply to (for threading)
        
        Returns:
            Tuple of (success: bool, message_id_or_error: str)
        """
        try:
            import email
            from email.mime.text import MIMEText
            
            # Create email message
            message = MIMEText(body)
            message['to'] = to_address
            message['subject'] = subject
            
            # If this is a reply, add threading headers
            if reply_to_message_id:
                message['In-Reply-To'] = reply_to_message_id
                message['References'] = reply_to_message_id
                print(f"[Gmail Send] Creating threaded reply to message ID: {reply_to_message_id}")
            
            # Encode message
            raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode('utf-8')
            
            headers = {
                'Authorization': f'Bearer {self.credentials.token}',
                'Content-Type': 'application/json'
            }
            
            # Send message
            url = f"{self.gmail_api_url}/messages/send"
            payload = {
                'raw': raw_message
            }
            
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, headers=headers, json=payload)
            
            if resp.status_code in (200, 201):
                response_data = resp.json()
                message_id = response_data.get('id', 'unknown')
                print(f"[Gmail Send] Successfully sent email to {to_address}. Message ID: {message_id}")
                return True, message_id
            else:
                error_msg = f"Failed to send email: {resp.status_code} {resp.text}"
                print(f"[Gmail Send Error] {error_msg}")
                return False, error_msg
        
        except Exception as e:
            error_msg = f"Error sending email: {str(e)}"
            print(f"[Gmail Send Error] {error_msg}")
            return False, error_msg
    
    def _get_header_value(self, headers: List[Dict], name: str) -> str:
        """Extract header value by name"""
        for header in headers:
            if header.get('name') == name:
                return header.get('value', '')
        return ''
    
    async def _get_body(self, payload: Dict) -> str:
        """Extract email body from payload, handling nested multipart messages"""
        try:
            # First, try to get body from the top-level payload
            if 'parts' in payload:
                # Multi-part message - recursively search for content
                body_text = await self._extract_body_from_parts(payload['parts'])
                if body_text:
                    return body_text
            else:
                # Single part message
                data = payload.get('body', {}).get('data', '')
                if data:
                    return base64.urlsafe_b64decode(data).decode('utf-8', errors='replace')
            
            return ''
        except Exception as e:
            print(f"[Gmail Body Error] Failed to extract body: {e}")
            return ''
    
    async def _extract_body_from_parts(self, parts: List[Dict]) -> str:
        """Recursively extract body content from message parts"""
        try:
            for part in parts:
                mime_type = part.get('mimeType', '')
                
                # Prefer HTML over plain text for forwarded messages
                if mime_type == 'text/html':
                    data = part.get('body', {}).get('data', '')
                    if data:
                        return base64.urlsafe_b64decode(data).decode('utf-8', errors='replace')
            
            # If no HTML found, try plain text
            for part in parts:
                mime_type = part.get('mimeType', '')
                if mime_type == 'text/plain':
                    data = part.get('body', {}).get('data', '')
                    if data:
                        return base64.urlsafe_b64decode(data).decode('utf-8', errors='replace')
            
            # If message has nested parts, recurse into them
            for part in parts:
                if part.get('mimeType', '').startswith('multipart/'):
                    nested_parts = part.get('parts', [])
                    if nested_parts:
                        body = await self._extract_body_from_parts(nested_parts)
                        if body:
                            return body
            
            return ''
        except Exception as e:
            print(f"[Gmail Body Parse Error] Failed to parse body parts: {e}")
            return ''
    
    async def _fetch_attachments(
        self, 
        message_id: str, 
        payload: Dict, 
        headers: Dict
    ) -> List[Dict]:
        """
        Fetch and download attachments.
        
        Args:
            message_id: Gmail message ID
            payload: Message payload
            headers: Authorization headers
        
        Returns:
            List of attachment dictionaries with name and content
        """
        attachments = []
        
        try:
            parts = payload.get('parts', [])
            
            for part in parts:
                if part.get('filename'):
                    attachment_id = part.get('body', {}).get('attachmentId')
                    if attachment_id:
                        attachment_data = await self._download_attachment(
                            message_id, 
                            attachment_id, 
                            part.get('filename'), 
                            headers
                        )
                        if attachment_data:
                            attachments.append(attachment_data)
            
            if attachments:
                print(f"[Gmail Attachments] Fetched {len(attachments)} attachments for message {message_id}")
            
            return attachments
        
        except Exception as e:
            print(f"[Gmail Attachments Error] Failed to fetch attachments: {e}")
            return []
    
    async def _download_attachment(
        self, 
        message_id: str, 
        attachment_id: str, 
        filename: str, 
        headers: Dict
    ) -> Optional[Dict]:
        """
        Download a single attachment.
        
        Args:
            message_id: Gmail message ID
            attachment_id: Gmail attachment ID
            filename: Attachment filename
            headers: Authorization headers
        
        Returns:
            Dictionary with attachment name and base64 encoded content
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.gmail_api_url}/messages/{message_id}/attachments/{attachment_id}",
                    headers=headers
                )
            
            if response.status_code != 200:
                print(f"[Gmail Download Error] Failed to download attachment: {response.status_code}")
                return None
            
            data = response.json().get('data', '')
            
            return {
                'filename': filename,
                'content': data,  # Already base64 encoded
                'size': len(data)
            }
        
        except Exception as e:
            print(f"[Gmail Download Error] Failed to download {filename}: {e}")
            return None


class EmailRequestInserter:
    """Insert fetched emails into email_requests table"""
    
    def __init__(self, api_endpoint: str = API_ENDPOINT):
        self.api_endpoint = api_endpoint
    
    async def insert_email(
        self, 
        from_email: str, 
        subject: str, 
        body: str, 
        attachments: Optional[List[Dict]] = None
    ) -> Tuple[bool, str]:
        """
        Insert email into email_requests table via API.
        
        Args:
            from_email: Sender email address
            subject: Email subject
            body: Email body
            attachments: List of attachment dictionaries
        
        Returns:
            Tuple of (success: bool, message: str)
        """
        try:
            payload = {
                'from_email': from_email,
                'subject': subject,
                'body': body
            }
            
            headers = {
                'Content-Type': 'application/json'
            }
            
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    self.api_endpoint,
                    json=payload,
                    headers=headers
                )
            
            if response.status_code in (200, 201):
                result = response.json()
                message = f"Email inserted successfully. ID: {result.get('email_request_id')}"
                print(f"[Email Insertion] {message}")
                return True, message
            else:
                error_msg = f"API returned status {response.status_code}: {response.text}"
                print(f"[Email Insertion Error] {error_msg}")
                return False, error_msg
        
        except Exception as e:
            error_msg = f"Failed to insert email: {str(e)}"
            print(f"[Email Insertion Error] {error_msg}")
            return False, error_msg


class GmailIntegration:
    """Main Gmail integration manager"""
    
    def __init__(
        self, 
        credentials_file: str = CREDENTIALS_FILE,
        api_endpoint: str = API_ENDPOINT
    ):
        self.authenticator = GmailAuthenticator(credentials_file)
        self.inserter = EmailRequestInserter(api_endpoint)
        self.credentials = None
        self.fetcher = None
    
    async def setup(self) -> bool:
        """
        Initialize and authenticate with Gmail.
        
        Returns:
            True if setup successful, False otherwise
        """
        try:
            self.credentials = self.authenticator.authenticate()
            if not self.credentials:
                return False
            
            self.fetcher = GmailFetcher(self.credentials)
            print("[Gmail Integration] Setup completed successfully")
            return True
        
        except Exception as e:
            print(f"[Gmail Integration Error] Setup failed: {e}")
            return False
    
    async def fetch_and_insert_emails(
        self, 
        max_results: int = 5, 
        query: str = "is:unread"
    ) -> Dict:
        """
        Fetch emails from Gmail and insert them into database.
        
        Args:
            max_results: Maximum number of emails to fetch
            query: Gmail query string
        
        Returns:
            Dictionary with results summary
        """
        if not self.fetcher:
            return {
                'success': False,
                'message': 'Gmail integration not initialized. Call setup() first.',
                'emails_fetched': 0,
                'emails_inserted': 0,
                'errors': []
            }
        
        try:
            # Fetch emails
            print(f"[Gmail Integration] Fetching emails with query: {query}")
            emails = await self.fetcher.fetch_emails(max_results, query)
            
            if not emails:
                return {
                    'success': True,
                    'message': 'No emails found',
                    'emails_fetched': 0,
                    'emails_inserted': 0,
                    'errors': []
                }
            
            # Insert emails
            results = {
                'success': True,
                'message': 'Email fetch and insert completed',
                'emails_fetched': len(emails),
                'emails_inserted': 0,
                'errors': []
            }
            
            for email in emails:
                success, message = await self.inserter.insert_email(
                    from_email=email.get('from_email', 'unknown@example.com'),
                    subject=email.get('subject', '(No Subject)'),
                    body=email.get('body', ''),
                    attachments=email.get('attachments')
                )
                
                if success:
                    results['emails_inserted'] += 1
                    # Mark message as read in Gmail
                    try:
                        msg_id = email.get('message_id')
                        if msg_id:
                            marked = await self.fetcher.mark_as_read(msg_id)
                            if marked:
                                print(f"[Gmail Integration] Marked message {msg_id} as read")
                            else:
                                print(f"[Gmail Integration] Failed to mark message {msg_id} as read")
                    except Exception as e:
                        print(f"[Gmail Integration] Error marking message as read: {e}")
                else:
                    results['errors'].append({
                        'from_email': email.get('from_email'),
                        'subject': email.get('subject'),
                        'error': message
                    })
            
            return results
        
        except Exception as e:
            return {
                'success': False,
                'message': f'Error during fetch and insert: {str(e)}',
                'emails_fetched': 0,
                'emails_inserted': 0,
                'errors': [{'error': str(e)}]
            }
    
    async def send_acknowledgement_email(
        self,
        to_address: str,
        subject: str = "Email Acknowledgement",
        body: str = "Thank you for your email. We have received your attachment and are processing it.",
        reply_to_message_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Send an acknowledgement email to the sender as a threaded reply.
        
        Args:
            to_address: Recipient email address
            subject: Email subject (optional)
            body: Email body (optional)
            reply_to_message_id: Gmail message ID to reply to (creates threaded conversation)
        
        Returns:
            Tuple of (success: bool, message_id_or_error: str)
        """
        if not self.fetcher:
            return False, "Gmail integration not initialized. Call setup() first."
        
        return await self.fetcher.send_email(
            to_address=to_address,
            subject=subject,
            body=body,
            reply_to_message_id=reply_to_message_id
        )


# Utility function for direct usage
async def fetch_and_insert_gmail_emails(
    max_results: int = 5,
    query: str = "is:unread"
) -> Dict:
    """
    Convenience function to fetch and insert Gmail emails.
    
    Usage:
        results = await fetch_and_insert_gmail_emails(max_results=10)
    """
    gmail = GmailIntegration()
    
    if not await gmail.setup():
        return {
            'success': False,
            'message': 'Failed to authenticate with Gmail',
            'emails_fetched': 0,
            'emails_inserted': 0,
            'errors': []
        }
    
    return await gmail.fetch_and_insert_emails(max_results, query)
