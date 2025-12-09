import logging
import smtplib
import imaplib
import email
import re
import time
import requests
from html import unescape
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import decode_header
from typing import Dict, Set, Tuple, Optional, Any
import email.utils
from utils import generate_conversation_id_email 
# [NEW] Import database deduplication logic
from database import register_processed_message

try:
    import msal
    MSAL_AVAILABLE = True
except ImportError:
    MSAL_AVAILABLE = False
    logger = logging.getLogger("email")
    logger.warning("msal library not available. OAuth2 authentication will not work.")

from config import (
    EMAIL_USER, EMAIL_PASS, SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD,
    EMAIL_HOST, EMAIL_PORT, EMAIL_POLL_INTERVAL_SECONDS, MAX_INPUT_CHARS,
    GEMINI_API_KEY, EMAIL_PROVIDER, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET,
    AZURE_TENANT_ID, AZURE_EMAIL_USER, AZURE_OAUTH2_ENABLED
)
from models import IncomingMessage

logger = logging.getLogger("email")

thread_conversations: Dict[str, str] = {}
from collections import deque

processed_message_ids: Set[str] = set()
_message_id_queue = deque(maxlen=1000)

_oauth_token_cache: Dict[str, Any] = {}

# --- Refactoring: Constants Defined Here ---
CONTENT_TYPE_JSON = "application/json"
REGEX_MULTIPLE_NEWLINES = r'\n{3,}'
# -------------------------------------------

def _track_message_id(message_id: str):
    """
    Track processed message IDs with robust database-backed deduplication.
    Prevents race conditions in multi-instance environments.
    """
    if not message_id:
        return False

    # 1. Level 1: In-Memory Check (Fast, Local)
    if message_id in processed_message_ids:
        return False 
    
    # 2. Level 2: Database Distributed Lock (Persistent, Global)
    # Attempts to insert into DB. Returns True only if it's the first time seeing this ID.
    is_new_global = register_processed_message(message_id, "email")
    
    if not is_new_global:
        # Update local cache so we don't hit DB again for this ID
        processed_message_ids.add(message_id)
        if len(_message_id_queue) >= 1000:
            pass # Queue rotation handled below
        return False

    # 3. If new, update local memory structures
    if len(_message_id_queue) >= 1000 and len(_message_id_queue) > 0:
        oldest = _message_id_queue[0]
        processed_message_ids.discard(oldest)
    
    processed_message_ids.add(message_id)
    _message_id_queue.append(message_id)
    
    return True


def get_oauth2_token() -> Optional[str]:
    """Get OAuth2 access token for Microsoft Graph API."""
    global _oauth_token_cache  
    
    if not AZURE_OAUTH2_ENABLED or not MSAL_AVAILABLE:
        return None
    
    if not all([AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, AZURE_TENANT_ID]):
        logger.warning("OAuth2 credentials not fully configured")
        return None
    
    if _oauth_token_cache and "expires_at" in _oauth_token_cache:
        if time.time() < _oauth_token_cache["expires_at"] - 300: 
            return _oauth_token_cache["access_token"]
    
    try:
        app = msal.ConfidentialClientApplication(
            AZURE_CLIENT_ID,
            authority=f"https://login.microsoftonline.com/{AZURE_TENANT_ID}",
            client_credential=AZURE_CLIENT_SECRET,
        )
        
        result = app.acquire_token_for_client(
            scopes=["https://graph.microsoft.com/.default"]
        )
        
        if "access_token" not in result:
            logger.error(f"OAuth2 authentication failed: {result.get('error_description')}")
            return None
        
        _oauth_token_cache = {
            "access_token": result["access_token"],
            "expires_at": time.time() + result.get("expires_in", 3600)
        }
        
        logger.info("OAuth2 token acquired successfully")
        return result["access_token"]
        
    except Exception as e:
        logger.exception(f"Failed to acquire OAuth2 token: {e}")
        return None


def send_reply(email_address: str, subject: str, body: str, in_reply_to: str = None, references: str = None) -> dict:
    # Add subject validation
    if not subject or not subject.strip():
        subject = "Re: Your inquiry"
        logger.warning(f"Empty subject provided, using default: {subject}")

    cleaned_body = body.replace("\\n", "\n")
    cleaned_body = _markdown_italic_to_html(cleaned_body)
    formatted_body = f"Dear Bapak/Ibu,\n\n{cleaned_body}\n\nRegards,\nKementerian Investasi dan Hilirisasi/BKPM"

    if AZURE_OAUTH2_ENABLED and EMAIL_PROVIDER == "azure_oauth2":
        return _send_via_graph_api(email_address, subject, formatted_body, in_reply_to, references)
    
    return _send_via_smtp(email_address, subject, formatted_body, in_reply_to, references)


def _send_via_graph_api(email_address: str, subject: str, body: str, in_reply_to: str = None, references: str = None) -> dict:
    token = get_oauth2_token()
    if not token:
        logger.warning("OAuth2 token not available, falling back to SMTP")
        return _send_via_smtp(email_address, subject, body, in_reply_to, references)
    
    logger.info(f"Sending email via Microsoft Graph API to {email_address}")
    html_body = body.replace('\n', '<br>')
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": CONTENT_TYPE_JSON, # Refactoring 1: Used constant
        "Prefer": "outlook.body-content-type=\"html\""
    }

    # Attempt to send as a reply thread if In-Reply-To ID exists
    if in_reply_to:
        reply_result = _attempt_graph_reply(email_address, html_body, in_reply_to, headers)
        if reply_result:
            return reply_result
            
    # Fallback to sending as a new message if reply fails or no in_reply_to
    return _send_graph_new_message(email_address, subject, html_body, headers)


def _attempt_graph_reply(email_address: str, html_body: str, in_reply_to: str, headers: dict) -> Optional[dict]:
    """Helper to locate original message and reply via Graph API."""
    try:
        search_response = requests.get(
            f"https://graph.microsoft.com/v1.0/users/{AZURE_EMAIL_USER}/messages",
            headers=headers,
            params={
                "$filter": f"internetMessageId eq '{in_reply_to}'",
                "$select": "id",
                "$top": 1
            },
            timeout=10
        )
        
        original_message_id = None
        if search_response.status_code == 200:
            messages = search_response.json().get('value', [])
            if messages:
                original_message_id = messages[0]['id']
        
        if not original_message_id:
            return None

        reply_payload = {
            "message": {
                "body": {
                    "contentType": "HTML",
                    "content": html_body
                }
            }
        }
        
        response = requests.post(
            f"https://graph.microsoft.com/v1.0/users/{AZURE_EMAIL_USER}/messages/{original_message_id}/reply",
            headers=headers,
            json=reply_payload,
            timeout=30
        )
        
        if response.status_code in (200, 202):
            logger.info(f"Reply sent successfully via Graph API to {email_address}")
            return {"sent": True, "status_code": response.status_code, "method": "graph_api_reply"}
        else:
            logger.warning(f"Reply endpoint failed: {response.status_code} - {response.text}")
            return None

    except Exception as e:
        logger.warning(f"Failed attempting Graph API reply: {e}")
        return None


def _send_graph_new_message(email_address: str, subject: str, html_body: str, headers: dict) -> dict:
    """Helper to send a fresh email via Graph API."""
    try:
        logger.info(f"Sending as new email to {email_address}")
        email_msg = {
            "message": {
                "subject": subject,
                "body": {
                    "contentType": "HTML",
                    "content": html_body
                },
                "toRecipients": [
                    {
                        "emailAddress": {
                            "address": email_address
                        }
                    }
                ]
            },
            "saveToSentItems": "true"
        }
        
        response = requests.post(
            f"https://graph.microsoft.com/v1.0/users/{AZURE_EMAIL_USER}/sendMail",
            headers=headers,
            json=email_msg,
            timeout=30
        )
        
        if response.status_code == 202:
            logger.info(f"Email sent successfully via Graph API to {email_address}")
            return {"sent": True, "status_code": 202, "method": "graph_api"}
        else:
            logger.error(f"Graph API send failed: {response.status_code} - {response.text}")
            return {"sent": False, "error": f"Graph API error: {response.status_code}", "response": response.text}

    except Exception as e:
        logger.exception(f"Failed to send email via Graph API to {email_address}")
        return {"sent": False, "error": str(e)}


def _send_via_smtp(email_address: str, subject: str, body: str, in_reply_to: str = None, references: str = None) -> dict:
    if not all([SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD]):
        logger.warning("SMTP settings are not fully configured.")
        return {"sent": False, "reason": "SMTP not configured"}

    logger.info(f"Sending email via {EMAIL_PROVIDER or 'unknown'} SMTP ({SMTP_HOST}:{SMTP_PORT})")

    try:
        msg = MIMEMultipart()   
        msg['From'] = SMTP_USERNAME
        msg['To'] = email_address
        msg['Subject'] = subject

        domain = SMTP_USERNAME.split('@')[-1] if SMTP_USERNAME and '@' in SMTP_USERNAME else None
        msg_id = email.utils.make_msgid(domain=domain) if domain else email.utils.make_msgid()
        msg['Message-ID'] = msg_id

        if in_reply_to:
            msg['In-Reply-To'] = in_reply_to
        if references:
            msg['References'] = references

        html_body = body.replace('\n', '<br>')
        msg.attach(MIMEText(html_body, 'html'))

        if SMTP_PORT == 587:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(msg)

        logger.info(f"Email sent successfully to {email_address}")
        return {"sent": True, "status_code": 200, "message_id": msg_id, "method": "smtp"}
    except Exception as e:
        logger.exception(f"Failed to send email to {email_address}")
        return {"sent": False, "error": str(e)}


def _strip_html(html: str) -> str:
    """Strip HTML tags to plain text with better cleaning."""
    if not html or not html.strip():
        return ""
    
    # [Tambahan] Ubah garis horizontal (hr) menjadi penanda teks yang bisa ditangkap regex
    html = re.sub(r'<hr\s*/?>', '\n__\n', html, flags=re.IGNORECASE)
    
    html = re.sub(r'<script[^>]>.?</script>', '', html, flags=re.IGNORECASE | re.DOTALL)
    html = re.sub(r'<style[^>]>.?</style>', '', html, flags=re.IGNORECASE | re.DOTALL)
    html = re.sub(r'', '', html, flags=re.DOTALL)
    html = re.sub(r'</(p|div|br|li|h[1-6]|tr)>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<br\s*/?>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<[^>]+>', ' ', html)
    html = unescape(html)
    html = re.sub(r'\n{3,}', '\n\n', html)  
    html = re.sub(r' {2,}', ' ', html)  
    html = re.sub(r'^\s+', '', html, flags=re.MULTILINE)  
    
    return html.strip()



def _strip_quoted_sections(text: str) -> str:
    """
    Menghapus bagian quoted/reply/forward dari email body.
    Mendukung format Gmail, Outlook, dan Bahasa Indonesia.
    """
    if not text:
        return text
    cleaned = text
    
    patterns = [
        # Gmail / Apple Mail / Standard (English)
        r'\n\s*On\s+.?wrote:\s\n[\s\S]*',
        r'\n\s*On\s+.?(?:at\s+).?wrote:[\s\S]*',
        
        # Gmail / Apple Mail (Bahasa Indonesia)
        r'\n\s*Pada\s+.?menulis:\s\n[\s\S]*',
        r'\n\s*Pada\s+tanggal\s+.?menulis:[\s\S]',
        
        # Outlook / Office 365 / Generic Headers (English)
        r'\n\s*From:\s*.?\n\s*Sent:\s.?\n\s*To:\s.?[\s\S]',
        r'\n\s*From:\s*.?\n\s*Date:\s.?\n\s*Subject:\s.?[\s\S]',
        r'\n\s*-----Original Message-----[\s\S]*',
        # Garis horizontal khas Outlook (sering muncul setelah konversi HTML ke Text)
        r'\n\s*[\s\S]*', 
        
        # Outlook / Generic Headers (Bahasa Indonesia & Variasi)
        r'\n\s*Dari:\s*.?\n\s*Kirim:\s.?\n\s*Kepada:\s.?[\s\S]',
        r'\n\s*Dari:\s*.?\n\s*Sent:\s.?\n\s*To:\s.?[\s\S]',
        r'\n\s*Dari:\s*.?\n\s*Tanggal:\s.?\n\s*Kepada:\s.?[\s\S]',
        
        # Quoted text standar menggunakan '>'
        r'\n>[\s\S]*',
    ]
    
    for pattern in patterns:
        # Gunakan MULTILINE agar ^ dan $ bekerja per baris, dan DOTALL/[\s\S] untuk menangkap sisa pesan
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE | re.MULTILINE)
    
    # Pembersihan signature standar (hati-hati, kadang menghapus konten valid jika user pakai --)
    # cleaned = re.sub(r'\n--\s*\n[\s\S]*$', '', cleaned, flags=re.MULTILINE)
    
    return cleaned.strip()


def _sanitize_email_text(text_plain: str, html: str) -> str:
    # Refactoring 3: Extract nested conditional expression into independent statements
    if text_plain and text_plain.strip():
        body = text_plain.strip()
    elif html:
        body = _strip_html(html)
    else:
        body = ""

    body = _strip_quoted_sections(body)
    body = re.sub(r'\s{2,}', ' ', body)
    body = re.sub(REGEX_MULTIPLE_NEWLINES, '\n\n', body) # Refactoring 2: Used constant
    body = body.strip()
    
    if len(body) > MAX_INPUT_CHARS:
        # Refactoring 4: Removed f-string from literal string
        body = body[:MAX_INPUT_CHARS] + "\n\n[Note: message truncated]"
        
    return body


def _decode_email_header(header: str) -> str:
    if not header:
        return ""
    decoded_parts = decode_header(header)
    return ''.join(
        part.decode(encoding or 'utf-8', errors='ignore') if isinstance(part, bytes) else part
        for part, encoding in decoded_parts
    )


def _extract_email_address(from_field: str) -> str:
    match = re.search(r'<([^>]+)>', from_field)
    return match.group(1) if match else from_field


def _get_email_body(msg: email.message.Message) -> Tuple[str, str]:
    text_plain, html = "", ""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/plain":
                text_plain = part.get_payload(decode=True).decode(errors='ignore')
            elif content_type == "text/html":
                html = part.get_payload(decode=True).decode(errors='ignore')
    else:
        text_plain = msg.get_payload(decode=True).decode(errors='ignore')
    return text_plain, html


def handle_new_emails():
    # 
    if AZURE_OAUTH2_ENABLED and EMAIL_PROVIDER == "azure_oauth2":
        _handle_emails_via_graph_api()
    else:
        _handle_emails_via_imap()


def _handle_emails_via_graph_api():
    """Fetch and process unread emails via Microsoft Graph API."""
    from routers.messaging import accept_message
    
    token = get_oauth2_token()
    if not token:
        logger.warning("OAuth2 token not available, falling back to IMAP")
        _handle_emails_via_imap()
        return 
    
    try:
        emails = _fetch_unread_emails_from_graph(token)
        if not emails:
            return
        
        logger.info(f"Processing {len(emails)} new email(s)")
        
        for email_data in emails:
            _process_single_graph_email(email_data, token, accept_message)
                
    except requests.exceptions.ConnectionError:
        logger.error("Network connection error: Cannot reach graph.microsoft.com")
    except requests.exceptions.Timeout:
        logger.error("Graph API timeout")
    except Exception as e:
        logger.exception(f"Error in Graph API email handling: {e}")


def _fetch_unread_emails_from_graph(token: str) -> list:
    """Fetch unread emails from Microsoft Graph API."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": CONTENT_TYPE_JSON, # Refactoring 1: Used constant
        "Prefer": "outlook.body-content-type=\"text\""
    }
    
    response = requests.get(
        f"https://graph.microsoft.com/v1.0/users/{AZURE_EMAIL_USER}/mailFolders/inbox/messages",
        headers=headers,
        params={
            "$filter": "isRead eq false",
            "$select": "id,subject,from,body,receivedDateTime,internetMessageId,toRecipients,conversationId",
            "$top": 50
        },
        timeout=30
    )
    
    if response.status_code != 200:
        logger.error(f"Graph API fetch failed: {response.status_code}")
        return []
    
    return response.json().get('value', [])


def _process_single_graph_email(email_data: dict, token: str, accept_message_func):
    """Process a single email from Graph API."""
    graph_message_id = email_data.get('id')
    message_id = email_data.get('internetMessageId', graph_message_id)
    
    # Skip if already processed
    if not message_id or not _track_message_id(message_id):
        return
    
    # Extract sender information
    from_data = email_data.get('from', {}).get('emailAddress', {})
    sender_email = from_data.get('address', '')
    sender_name = from_data.get('name', '')
    
    # Skip system emails and failures
    subject = email_data.get('subject', '(no subject)')
    if _is_system_email(sender_email, sender_name) or _is_delivery_failure(subject):
        logger.info(f"Skipped system/failure email from {sender_email}")
        _mark_email_as_read(graph_message_id, token)
        return
    
    # Extract and clean email body
    query = _extract_and_clean_graph_email_body(email_data)
    if not query:
        logger.warning(f"Skipped empty email from {sender_email}")
        _mark_email_as_read(graph_message_id, token)
        return
    
    # Determine conversation threading
    graph_conversation_id = email_data.get('conversationId', '')
    thread_key = graph_conversation_id if graph_conversation_id else message_id
    conversation_id = _resolve_conversation_id(sender_email, thread_key)
    
    logger.info(f"Email from {sender_email}: '{subject}'")
    logger.info(f"Thread key: {thread_key}")
    
    # Create incoming message
    incoming_msg = IncomingMessage(
        platform_unique_id=sender_email,
        query=query,
        conversation_id=conversation_id,
        platform="email",
        metadata={
            "subject": subject,
            "in_reply_to": message_id,
            "references": message_id,
            "thread_key": thread_key,
            "sender_name": sender_name
        }
    )
    
    # Process message and mark as read
    try:
        response = accept_message_func(incoming_msg)
        
        if response and hasattr(response, 'conversation_id'):
            thread_conversations[thread_key] = response.conversation_id
            logger.info(f"Stored conversation_id {response.conversation_id} for thread {thread_key}")
        
        _mark_email_as_read(graph_message_id, token)
        
    except Exception as e:
        logger.exception(f"Failed to process email from {sender_email}: {e}")


def _extract_and_clean_graph_email_body(email_data: dict) -> str:
    """Extract and clean email body from Graph API response."""
    body_data = email_data.get('body', {})
    body_content = body_data.get('content', '')
    body_type = body_data.get('contentType', 'Text')
    
    # Convert HTML to plain text if needed
    if body_type == 'HTML':
        query = _strip_html(body_content)
    else:
        query = body_content
    
    # Clean up the text
    query = _strip_quoted_sections(query)
    query = re.sub(r'\s{2,}', ' ', query)
    query = re.sub(REGEX_MULTIPLE_NEWLINES, '\n\n', query) # Refactoring 2: Used constant
    query = query.strip()
    
    # Truncate if too long
    if len(query) > MAX_INPUT_CHARS:
        query = query[:MAX_INPUT_CHARS] + "\n\n[Note: message truncated]"
    
    return query


def _resolve_conversation_id(sender_email: str, thread_key: str) -> str:
    """Resolve conversation ID from stored mappings or generate new one."""
    chatbot_conversation_id = thread_conversations.get(thread_key, "")
    
    # Use stored conversation_id if valid
    if chatbot_conversation_id:
        expected_id = generate_conversation_id_email(sender_email, thread_key)
        if chatbot_conversation_id != expected_id:
            logger.info(f"Using stored conversation_id: {chatbot_conversation_id}")
            return chatbot_conversation_id
    
    # Generate new conversation_id
    conversation_id = generate_conversation_id_email(sender_email, thread_key)
    logger.info(f"Using generated conversation_id: {conversation_id}")
    return conversation_id


def _mark_email_as_read(graph_message_id: str, token: str) -> bool:
    if not graph_message_id or not token:
        return False
    
    try:
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": CONTENT_TYPE_JSON # Refactoring 1: Used constant
        }
        
        response = requests.patch(
            f"https://graph.microsoft.com/v1.0/users/{AZURE_EMAIL_USER}/messages/{graph_message_id}",
            headers=headers,
            json={"isRead": True},
            timeout=10
        )
        
        if response.status_code in (200, 204):
            return True
        else:
            logger.warning(f"Failed to mark email as read: {response.status_code}")
            return False
            
    except Exception as e:
        logger.error(f"Error marking email as read: {e}")
        return False


def _handle_emails_via_imap():
    """Fetch and process unread emails via IMAP."""
    from routers.messaging import accept_message

    try:
        with imaplib.IMAP4_SSL(EMAIL_HOST, EMAIL_PORT) as mail:
            mail.login(EMAIL_USER, EMAIL_PASS)
            mail.select("INBOX")
            _, messages = mail.search(None, 'UNSEEN')
            email_ids = messages[0].split()

            if not email_ids:
                return

            logger.info(f"Processing {len(email_ids)} new email(s) via IMAP.")
            
            for email_id in email_ids:
                _process_single_imap_email(mail, email_id, accept_message)

    except Exception as e:
        logger.exception(f"Error in IMAP email handling: {e}")


def _process_single_imap_email(mail, email_id: bytes, accept_message_func):
    """Retrieve IMAP message content and delegate processing."""
    _, msg_data = mail.fetch(email_id, '(RFC822)')
    
    for response_part in msg_data:
        if isinstance(response_part, tuple):
            _parse_and_accept_imap_msg(response_part[1], accept_message_func)


def _parse_and_accept_imap_msg(raw_email_bytes: bytes, accept_message_func):
    """Parse raw email bytes and create IncomingMessage."""
    msg = email.message_from_bytes(raw_email_bytes)
    message_id = msg.get("Message-ID", "")

    # Skip if already processed
    if not message_id or not _track_message_id(message_id):
        return

    # Extract sender information
    from_field = _decode_email_header(msg.get("From", ""))
    subject = _decode_email_header(msg.get("Subject", "(no subject)"))
    if not subject or not subject.strip():
        subject = "(no subject)"
    
    sender_email = _extract_email_address(from_field)
    sender_name = from_field.split('<')[0].strip() if '<' in from_field else ""

    # Skip system emails and delivery failures
    if _is_system_email(sender_email, sender_name):
        logger.info(f"Skipped system email from {sender_email}")
        return

    if _is_delivery_failure(subject):
        logger.info(f"Skipped delivery failure: {subject}")
        return

    # Extract and clean email body
    text_plain, html = _get_email_body(msg)
    query = _sanitize_email_text(text_plain, html)

    if not query:
        logger.warning(f"Skipping email from {sender_email} with empty body.")
        return

    # Determine conversation threading
    references = msg.get("References", "")
    in_reply_to = msg.get("In-Reply-To", "")
    thread_key = (references.split()[0] if references else in_reply_to) or message_id
    conversation_id = _resolve_conversation_id(sender_email, thread_key)
    
    logger.info(f"IMAP Email from {sender_email}: '{subject}'")

    # Create incoming message
    incoming_msg = IncomingMessage(
        platform_unique_id=sender_email,
        query=query,
        conversation_id=conversation_id,
        platform="email",
        metadata={
            "subject": subject,
            "in_reply_to": message_id,
            "references": f"{references} {message_id}".strip(),
            "thread_key": thread_key
        }
    )
    
    logger.info(f"Email metadata generated: {incoming_msg.metadata}")
    
    try:
        accept_message_func(incoming_msg)
    except Exception as e:
        logger.exception(f"Failed to process IMAP email from {sender_email}: {e}")


def _is_system_email(sender_email: str, sender_name: str) -> bool:
    if not sender_email:
        return False
    
    sender_email_lower = sender_email.lower()
    sender_name_lower = (sender_name or "").lower()
    
    # [Tambahan] Cek apakah pengirim adalah Bot itu sendiri untuk mencegah Loop
    bot_email_user = (EMAIL_USER or "").lower()
    bot_azure_user = (AZURE_EMAIL_USER or "").lower()
    
    if bot_email_user and bot_email_user in sender_email_lower:
        return True
    if bot_azure_user and bot_azure_user in sender_email_lower:
        return True

    system_patterns = [
        "microsoftexchange", "noreply", "no-reply", "do-not-reply", "donotreply",
        "mailer-daemon", "postmaster", "bounce", "daemon", "systemnotification",
        "notification", "@notifications.", "automated", "delivery-status"
    ]
    
    for pattern in system_patterns:
        if pattern in sender_email_lower or pattern in sender_name_lower:
            return True
    
    return False


def _is_delivery_failure(subject: str) -> bool:
    if not subject:
        return False
    
    subject_lower = subject.lower()
    
    failure_keywords = [
        "delivery has failed", "undeliverable", "returned mail",
        "delivery failure", "mail delivery failed", "message not delivered",
        "delivery status notification", "failure notice",
        "could not be delivered", "message rejected"
    ]
    
    for keyword in failure_keywords:
        if keyword in subject_lower:
            return True
    
    return False


def imap_listener_loop():
    provider_name = EMAIL_PROVIDER or "unknown"
    
    if AZURE_OAUTH2_ENABLED and EMAIL_PROVIDER == "azure_oauth2":
        logger.info(f"Starting email listener using Microsoft Graph API (OAuth2) for {AZURE_EMAIL_USER}...")
        logger.info("NOTE: Requires network access to graph.microsoft.com")
    elif EMAIL_HOST and EMAIL_USER:
        logger.info(f"Starting email listener using {provider_name} IMAP ({EMAIL_HOST}:{EMAIL_PORT})...")
    else:
        logger.warning("Email settings not configured. Email listener will not start.")
        return
    
    while True:
        try:
            handle_new_emails()
        except Exception as e:
            logger.exception(f"Error in email listener loop: {e}")
        
        time.sleep(EMAIL_POLL_INTERVAL_SECONDS)


def _markdown_italic_to_html(text: str) -> str:
    text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
    text = re.sub(r'_(.*?)_', r'<i>\1</i>', text)
    return text