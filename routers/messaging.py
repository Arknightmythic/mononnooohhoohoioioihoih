# [routers/messaging.py]
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse

from chatbot import call_chatbot_api
from config import AUTO_REPLY_TO_PLATFORM
from models import IncomingMessage, OutgoingMessage
from adapters import instagram, whatsapp, email
from database import insert_email_metadata, get_email_metadata

logger = logging.getLogger("multikarnal.messaging")
router = APIRouter(prefix="/api")

DEFAULT_EMAIL_SUBJECT = "Re: Your inquiry"

def _get_platform_adapter(platform: str):
    """Returns the adapter module based on platform string."""
    if platform in ("whatsapp", "wa"):
        return whatsapp
    if platform in ("instagram", "ig"):
        return instagram
    return None

def _send_timeout_message(platform: str, platform_unique_id: str):
    """Send timeout message to WhatsApp or Instagram if chatbot is slow."""
    timeout_msg = "Mohon maaf, AI sedang memproses permintaan Anda dan membutuhkan sedikit waktu lebih lama. Mohon menunggu"
    adapter = _get_platform_adapter(platform)
    
    if adapter:
        if platform in ("instagram", "ig"):
            adapter.stop_typing_indicator(platform_unique_id)
        # Note: We do not send feedback buttons for timeout messages
        adapter.send_reply(platform_unique_id, timeout_msg)

def _manage_typing_indicator(incoming: IncomingMessage, start: bool):
    """Toggles typing indicators for WA/IG."""
    if incoming.platform in ("instagram", "ig"):
        if start:
            instagram.start_typing_loop(incoming.platform_unique_id)
        else:
            instagram.stop_typing_indicator(incoming.platform_unique_id)

def _record_email_metadata_on_arrival(incoming: IncomingMessage):
    """Inserts initial email metadata into the database."""
    if incoming.platform != "email":
        return

    meta = incoming.metadata or {}
    try:
        insert_email_metadata(
            conversation_id=incoming.conversation_id or "",
            subject=meta.get("subject"),
            in_reply_to=meta.get("in_reply_to"),
            references=meta.get("references"),
            thread_key=meta.get("thread_key"),
        )
    except Exception as e:
        logger.exception(f"Failed to insert email metadata: {e}")

def _update_email_threading(incoming: IncomingMessage, chat_resp_conversation_id: str):
    """Updates the internal email thread map with the conversation ID."""
    if not chat_resp_conversation_id:
        return

    thread_key = None
    if incoming.platform == "email":
        db_meta = get_email_metadata(chat_resp_conversation_id)
        if db_meta and db_meta.get("thread_key"):
            thread_key = db_meta["thread_key"]
        elif incoming.metadata and incoming.metadata.get("thread_key"):
            thread_key = incoming.metadata["thread_key"]
        
        if thread_key:
            email.thread_conversations[thread_key] = chat_resp_conversation_id

def _construct_email_subject(incoming: IncomingMessage) -> str:
    """Determines the correct subject line for email replies."""
    db_meta = get_email_metadata(incoming.conversation_id)
    original_subject = None

    if db_meta:
        original_subject = db_meta.get("subject")
    
    if not original_subject and incoming.metadata:
        original_subject = incoming.metadata.get("subject")
    
    if not original_subject or not original_subject.strip():
        original_subject = DEFAULT_EMAIL_SUBJECT
        
    # Remove existing "Re: " to avoid stacking
    clean_subject = original_subject.replace('Re: ', '', 1)
    return f"Re: {clean_subject}"

def _dispatch_social_reply(platform: str, recipient: str, answer: str, is_helpdesk: bool, answer_id: Optional[int]):
    """Unified handler for WhatsApp and Instagram replies."""
    adapter = _get_platform_adapter(platform)
    if not adapter:
        return None
    
    result = adapter.send_reply(recipient, answer)

    # Send feedback buttons if applicable
    if not is_helpdesk and answer_id and answer_id != 0:
        adapter.send_feedback_quick_replies(recipient, answer_id)
        if isinstance(result, dict):
             return {"sent": True, "note": "answer and feedback sent separately"}
    else:
        logger.info(f"Skipping feedback buttons for {platform} user {recipient} (is_helpdesk={is_helpdesk}, answer_id={answer_id})")
    
    return result

def _dispatch_auto_reply(incoming: IncomingMessage, chat_resp: Any):
    """Routes the chatbot answer to the specific platform adapter."""
    # UPDATED: We now check for 'answer' existence but IGNORE 'success'.
    # This allows error messages (where success=False but answer="AI sedang sibuk...") to be sent.
    if not (AUTO_REPLY_TO_PLATFORM and chat_resp.answer):
        return None

    raw_data = chat_resp.raw if isinstance(chat_resp.raw, dict) else {}
    is_helpdesk = raw_data.get("is_helpdesk", False)
    answer_id = raw_data.get("answer_id")

    # Handle Instagram & WhatsApp (Unified Logic)
    if incoming.platform in ("whatsapp", "wa", "instagram", "ig"):
        recipient = incoming.platform_unique_id
        if incoming.platform in ("whatsapp", "wa") and incoming.metadata:
            recipient = incoming.metadata.get("phone", recipient)
            
        return _dispatch_social_reply(
            incoming.platform, recipient, chat_resp.answer, is_helpdesk, answer_id
        )

    # Handle Email
    elif incoming.platform == "email":
        reply_subject = _construct_email_subject(incoming)
        
        # Get threading headers
        in_reply_to = incoming.metadata.get("in_reply_to")
        references = incoming.metadata.get("references")
        
        # If DB had better metadata, override (logic from original code)
        db_meta = get_email_metadata(incoming.conversation_id)
        if db_meta:
            in_reply_to = db_meta.get("in_reply_to")
            references = db_meta.get("references")

        return email.send_reply(
            incoming.platform_unique_id,
            reply_subject,
            chat_resp.answer,
            in_reply_to=in_reply_to,
            references=references
        )
    
    return None

def _parse_incoming_payload(payload) -> Dict[str, Any]:
    """Normalizes payload to dictionary."""
    if isinstance(payload, dict):
        return payload.get("data") if payload.get("data") else payload
    elif hasattr(payload, "dict"):
        return payload.dict()
    raise HTTPException(status_code=400, detail="unsupported payload type")


@router.post("/send/whatsapp")
def send_whatsapp_message(msg: OutgoingMessage):
    """Endpoint to manually send a WhatsApp message."""
    logger.info(f"Manual send to WhatsApp user={msg.recipient_id}")
    result = whatsapp.send_reply(msg.recipient_id, msg.message)
    return JSONResponse(content={"delivery_status": result})


@router.post("/send/instagram")
def send_instagram_message(msg: OutgoingMessage):
    """Endpoint to manually send an Instagram message."""
    logger.info(f"Manual send to Instagram user={msg.recipient_id}")
    result = instagram.send_reply(msg.recipient_id, msg.message)
    return JSONResponse(content={"delivery_status": result})


@router.post("/send/email")
def send_email_message(msg: OutgoingMessage):
    """Endpoint to manually send an email."""
    logger.info(f"Manual send to email address={msg.recipient_id}")
    result = email.send_reply(msg.recipient_id, msg.subject, msg.message)
    
    try:
        if msg.thread_key and msg.conversation_id:
            email.thread_conversations[msg.thread_key] = msg.conversation_id
        if result.get("message_id") and msg.conversation_id:
            email.thread_conversations[result["message_id"]] = msg.conversation_id
    except Exception:
        logger.exception("Failed to persist thread mapping")
        
    return JSONResponse(content={"delivery_status": result})


@router.post("/messages")
def accept_message(payload, background_tasks: BackgroundTasks = None):
    """
    Accept incoming message from any platform and route to chatbot.
    """
    data = _parse_incoming_payload(payload)
    
    query = data.get("query") or data.get("rewritten_query") or ""
    if not isinstance(query, str) or not query.strip():
        raise HTTPException(status_code=400, detail="query is required")

    incoming = IncomingMessage(
        platform_unique_id=data.get("platform_unique_id") or data.get("user") or "",
        query=query,
        conversation_id=data.get("conversation_id") or "",
        platform=data.get("platform", "generic"),
        metadata=data.get("metadata") or {}
    )

    # 1. Pre-processing (Typing indicators & DB inserts)
    _manage_typing_indicator(incoming, start=True)
    _record_email_metadata_on_arrival(incoming)

    # 2. Setup Timestamps & Payloads
    start_timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    
    payload_to_process = {
        "query": incoming.query,
        "platform": incoming.platform or "generic",
        "platform_unique_id": incoming.platform_unique_id,
        "conversation_id": incoming.conversation_id or "",
        "start_timestamp": start_timestamp
    }

    # 3. Handle Timeout Logic
    timeout_triggered = threading.Event()
    timer = None
    
    def _timeout_wrapper():
        if not timeout_triggered.is_set():
            _send_timeout_message(incoming.platform, incoming.platform_unique_id)
            timeout_triggered.set()

    if incoming.platform in ("whatsapp", "wa", "instagram", "ig"):
        timer = threading.Timer(60, _timeout_wrapper)
        timer.start()

    # 4. Call API
    start_time = time.time()
    chat_resp = call_chatbot_api(payload_to_process)
    elapsed_time = time.time() - start_time

    # 5. Cleanup Timeout & Indicators
    if timer:
        timer.cancel()
        timeout_triggered.set()
    
    _manage_typing_indicator(incoming, start=False)

    # 6. Update State & Send Reply
    if chat_resp.success:
        _update_email_threading(incoming, chat_resp.conversation_id)
    
    # This will now send the error message even if success=False
    platform_send_result = _dispatch_auto_reply(incoming, chat_resp)

    response = {
        "received": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "chatbot": chat_resp.model_dump(),
        "platform_send_result": platform_send_result,
        "processing_time_seconds": round(elapsed_time, 2)  
    }

    return JSONResponse(status_code=200, content=response)


@router.post("/send/reply")
def send_reply_to_platform(payload: dict):
    data = _parse_incoming_payload(payload)

    platform = data.get("platform", "").lower()
    user = data.get("user") or data.get("platform_unique_id") or data.get("recipient_id")
    answer = data.get("answer") or data.get("message")
    conversation_id = data.get("conversation_id") or ""
    
    if not user or not answer or not platform or not conversation_id:
        raise HTTPException(status_code=400, detail="user, answer, platform, and conversation_id are required")

    if platform == "email":
        db_meta = get_email_metadata(conversation_id)
        
        subject = "Re: Your inquiry" 
        if db_meta and db_meta.get("subject"):
            original_subj = db_meta.get("subject")
            clean_subject = original_subj.replace('Re: ', '', 1)
            subject = f"Re: {clean_subject}"

        in_reply_to = db_meta.get("in_reply_to") if db_meta else None
        references = db_meta.get("references") if db_meta else None

        logger.info(f"Sending manual/callback reply to email {user}")
        result = email.send_reply(
            user,
            subject,
            answer,
            in_reply_to=in_reply_to,
            references=references
        )
        return JSONResponse(content={"delivery_status": result})

    is_helpdesk = data.get("is_helpdesk", False)
    answer_id = data.get("answer_id")

    result = _dispatch_social_reply(platform, user, answer, is_helpdesk, answer_id)
    
    return JSONResponse(content={"delivery_status": result})