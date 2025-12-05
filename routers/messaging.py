import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from fastapi import BackgroundTasks
import threading

from chatbot import call_chatbot_api
from config import AUTO_REPLY_TO_PLATFORM, CHATBOT_MAX_RETRIES, CHATBOT_RETRY_DELAY
from models import IncomingMessage, OutgoingMessage
from adapters import instagram, whatsapp, email
from database import insert_email_metadata, get_email_metadata

logger = logging.getLogger("multikarnal.messaging")
router = APIRouter(prefix="/api")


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
    # if caller provided thread_key + conversation_id, persist mapping
    try:
        if msg.thread_key and msg.conversation_id:
            email.thread_conversations[msg.thread_key] = msg.conversation_id
        if result.get("message_id") and msg.conversation_id:
            email.thread_conversations[result["message_id"]] = msg.conversation_id
    except Exception:
        logger.exception("Failed to persist thread mapping")
    return JSONResponse(content={"delivery_status": result})


def _send_timeout_message(platform: str, platform_unique_id: str):
    """Send timeout message to WhatsApp or Instagram if chatbot is slow."""
    if platform in ("whatsapp", "wa"):
        whatsapp.send_reply(platform_unique_id, "Mohon maaf, AI sedang memproses permintaan Anda dan membutuhkan sedikit waktu lebih lama. Mohon menunggu")
    elif platform in ("instagram", "ig"):
        instagram.stop_typing_indicator(platform_unique_id)
        instagram.send_reply(platform_unique_id, "Mohon maaf, AI sedang memproses permintaan Anda dan membutuhkan sedikit waktu lebih lama. Mohon menunggu")

@router.post("/messages")
def accept_message(payload, background_tasks: BackgroundTasks = None):
    """
    Accept incoming message from any platform and route to chatbot.
    """
    # normalize incoming payload to dict
    if isinstance(payload, dict):
        data = payload.get("data") if payload.get("data") else payload
    elif hasattr(payload, "dict"):  # pydantic model
        data = payload.dict()
    else:
        raise HTTPException(status_code=400, detail="unsupported payload type")

    platform = data.get("platform", "generic")
    platform_unique_id = data.get("platform_unique_id") or data.get("user") or ""
    query = data.get("query") or data.get("rewritten_query") or ""
    conversation_id = data.get("conversation_id") or ""
    metadata = data.get("metadata") or {}

    logger.info(f"Message from {platform}: {platform_unique_id}")

    if not isinstance(query, str) or not query.strip():
        raise HTTPException(status_code=400, detail="query is required")

    incoming = IncomingMessage(
        platform_unique_id=platform_unique_id,
        query=query,
        conversation_id=conversation_id,
        platform=platform,
        metadata=metadata
    )

    # --- START TYPING INDICATORS FOR WHATSAPP/INSTAGRAM ---
    if incoming.platform in ("whatsapp", "wa"):
        phone = incoming.metadata.get("phone") if incoming.metadata else incoming.platform_unique_id
    elif incoming.platform in ("instagram", "ig"):
        instagram.start_typing_loop(incoming.platform_unique_id)
        logger.info(f"Started typing indicator for Instagram user {incoming.platform_unique_id}")

    # --- INSERT EMAIL METADATA IF PLATFORM IS EMAIL ---
    if platform == "email":
        # Use conversation_id if present, else fallback to generating one
        conv_id = conversation_id or ""
        meta = metadata or {}
        try:
            insert_email_metadata(
                conversation_id=conv_id,
                subject=meta.get("subject"),
                in_reply_to=meta.get("in_reply_to"),
                references=meta.get("references"),
                thread_key=meta.get("thread_key"),
            )
            logger.info(f"Inserted email metadata for conversation_id={conv_id}")
        except Exception as e:
            logger.exception(f"Failed to insert email metadata: {e}")

    # Build payload for backend (if AUTO_REPLY_TO_PLATFORM is false)
    from datetime import datetime
    start_timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    payload_for_backend = {
        "query": incoming.query,
        "platform": incoming.platform or "generic",
        "platform_unique_id": incoming.platform_unique_id,
        "conversation_id": incoming.conversation_id or "",
        "start_timestamp": start_timestamp
    }

    # Build payload for chatbot (if needed)
    payload_for_chat = {
        "platform_unique_id": incoming.platform_unique_id,
        "query": incoming.query,
        "conversation_id": incoming.conversation_id or "",
        "platform": incoming.platform or "generic",
        "start_timestamp": start_timestamp 
    }

    # --- TIMEOUT HANDLER FOR WHATSAPP/INSTAGRAM ---
    timeout_triggered = threading.Event()
    def timeout_func():
        if not timeout_triggered.is_set():
            _send_timeout_message(incoming.platform, incoming.platform_unique_id)
            timeout_triggered.set()
    timer = None
    if incoming.platform in ("whatsapp", "wa", "instagram", "ig"):
        timer = threading.Timer(60, timeout_func)
        timer.start()

    import time
    start_time = time.time()

    # Use correct payload depending on AUTO_REPLY_TO_PLATFORM
    chat_resp = call_chatbot_api(
        payload_for_backend if not AUTO_REPLY_TO_PLATFORM else payload_for_chat,
        max_retries=CHATBOT_MAX_RETRIES,
        retry_delay=CHATBOT_RETRY_DELAY
    )

    # Cancel timeout if chatbot responded in time
    if timer:
        timer.cancel()
        timeout_triggered.set()

    # ⏰ END TIMING: Chatbot request complete
    elapsed_time = time.time() - start_time
    logger.info(f"⏱️ Chatbot responded in {elapsed_time:.2f} seconds")

    # --- ALWAYS STOP TYPING INDICATORS AFTER CHATBOT RESPONSE ---
    if incoming.platform in ("instagram", "ig"):
        instagram.stop_typing_indicator(incoming.platform_unique_id)
        logger.info(f"Stopped typing indicator for Instagram user {incoming.platform_unique_id}")

    # Store conversation_id for email threading
    if chat_resp.success and chat_resp.conversation_id:
        thread_key = None
        if incoming.platform == "email":
            # Look up thread_key from DB using conversation_id
            db_meta = get_email_metadata(chat_resp.conversation_id)
            if db_meta and db_meta.get("thread_key"):
                thread_key = db_meta["thread_key"]
            elif incoming.metadata and incoming.metadata.get("thread_key"):
                thread_key = incoming.metadata["thread_key"]
            if thread_key:
                email.thread_conversations[thread_key] = chat_resp.conversation_id
                logger.info(f"← Chatbot returned conversation_id: '{chat_resp.conversation_id}' (stored for thread_key)")

    # For email: only log answer and response
    if incoming.platform == "email" and chat_resp.success:
        logger.info(f"← Chatbot answer: {chat_resp.answer[:200]}...") 

    platform_send_result = None
    if AUTO_REPLY_TO_PLATFORM and chat_resp.success and chat_resp.answer:
        if incoming.platform in ("instagram", "ig"):
            is_helpdesk = False
            answer_id = None  # ← ADD THIS
            if chat_resp.raw and isinstance(chat_resp.raw, dict):
                is_helpdesk = chat_resp.raw.get("is_helpdesk", False)
                answer_id = chat_resp.raw.get("answer_id")  # ← EXTRACT answer_id
            
            platform_send_result = instagram.send_reply(incoming.platform_unique_id, chat_resp.answer)
            
            if not is_helpdesk and answer_id:  # ← CHECK answer_id exists
                logger.info(f"Calling send_feedback_quick_replies for Instagram user {incoming.platform_unique_id}, answer_id={answer_id}")
                instagram.send_feedback_quick_replies(incoming.platform_unique_id)  # Instagram doesn't use answer_id
                platform_send_result = {"sent": True, "note": "answer and feedback sent separately"}
            else:
                logger.info(f"Skipping feedback buttons for Instagram (helpdesk={is_helpdesk}, answer_id={answer_id})")
            
        elif incoming.platform in ("whatsapp", "wa"):
            phone = incoming.metadata.get("phone") if incoming.metadata else incoming.platform_unique_id
            is_helpdesk = False
            answer_id = None  # ← ADD THIS
            if chat_resp.raw and isinstance(chat_resp.raw, dict):
                is_helpdesk = chat_resp.raw.get("is_helpdesk", False)
                answer_id = chat_resp.raw.get("answer_id")  # ← EXTRACT answer_id
            
            platform_send_result = whatsapp.send_reply(phone, chat_resp.answer)
            
            if not is_helpdesk and answer_id:  # ← CHECK answer_id exists
                whatsapp.send_feedback_quick_replies(phone, answer_id)  # ← PASS answer_id
                platform_send_result = {"sent": True, "note": "answer and feedback sent separately"}
            else:
                logger.info(f"Skipping feedback buttons for WhatsApp (helpdesk={is_helpdesk}, answer_id={answer_id})")

        elif incoming.platform == "email":
            # Always fetch metadata from DB for correct threading
            db_meta = get_email_metadata(incoming.conversation_id)
            if db_meta:
                original_subject = db_meta.get("subject") or incoming.metadata.get("subject", "Re: Your inquiry")
                reply_subject = f"Re: {original_subject.replace('Re: ', '', 1)}"
                in_reply_to = db_meta.get("in_reply_to")
                references = db_meta.get("references")
            else:
                original_subject = incoming.metadata.get("subject", "Re: Your inquiry")
                reply_subject = f"Re: {original_subject.replace('Re: ', '', 1)}"
                in_reply_to = incoming.metadata.get("in_reply_to")
                references = incoming.metadata.get("references")
            platform_send_result = email.send_reply(
                incoming.platform_unique_id,
                reply_subject,
                chat_resp.answer, 
                in_reply_to=in_reply_to,
                references=references
            )
            if platform_send_result:
                logger.info(f"Email sent: {platform_send_result}")

    response = {
        "received": True,
        "timestamp": datetime.utcnow().isoformat(),
        "chatbot": chat_resp.model_dump(),
        "platform_send_result": platform_send_result,
        "processing_time_seconds": round(elapsed_time, 2)  
    }

    return JSONResponse(status_code=200, content=response)


@router.post("/send/reply")
def send_reply_to_platform(payload: dict):
    # Accepts both old and new payloads
    data = payload.get("data") if payload.get("data") else payload

    # Normalize keys for compatibility
    platform = data.get("platform", "").lower()
    user = data.get("user") or data.get("platform_unique_id") or data.get("recipient_id")
    answer = data.get("answer") or data.get("message")
    metadata = data.get("metadata") or {}
    conversation_id = data.get("conversation_id") or ""
    thread_key = data.get("thread_key") or (metadata.get("thread_key") if metadata else None)
    subject = data.get("subject") or (metadata.get("subject") if metadata else None)
    is_helpdesk = data.get("is_helpdesk", False)  # Add this line

    if not user or not answer or not platform or not conversation_id:
        raise HTTPException(status_code=400, detail="user, answer, platform, and conversation_id are required")

    result = None

    if platform in ("whatsapp", "wa"):
        result = whatsapp.send_reply(user, answer)
        # Only send feedback buttons if NOT helpdesk
        if not is_helpdesk:
            whatsapp.send_feedback_quick_replies(user, data.get("answer_id"))  # Changed function name
        else:
            logger.info(f"Skipping feedback buttons for WhatsApp helpdesk response to user {user}")
            
    elif platform in ("instagram", "ig"):
        result = instagram.send_reply(user, answer)
        # Only send feedback buttons if NOT helpdesk
        if not is_helpdesk:
            instagram.send_feedback_quick_replies(user)
        else:
            logger.info(f"Skipping feedback buttons for Instagram helpdesk response to user {user}")
            
    elif platform == "email":
        # Always fetch metadata from DB for correct threading
        db_meta = get_email_metadata(conversation_id)
        if db_meta:
            subject_val = subject or db_meta.get("subject") or "Re: Your inquiry"
            reply_subject = f"Re: {subject_val.replace('Re: ', '', 1)}"
            in_reply_to = db_meta.get("in_reply_to")
            references = db_meta.get("references")
            thread_key_val = thread_key or db_meta.get("thread_key")
        else:
            subject_val = subject or "Re: Your inquiry"
            reply_subject = f"Re: {subject_val.replace('Re: ', '', 1)}"
            in_reply_to = metadata.get("in_reply_to") if metadata else None
            references = metadata.get("references") if metadata else None
            thread_key_val = thread_key

        # Persist thread mapping for email (if found)
        if thread_key_val and conversation_id:
            email.thread_conversations[thread_key_val] = conversation_id
        result = email.send_reply(user, reply_subject, answer, in_reply_to=in_reply_to, references=references)

    return JSONResponse(content={"delivery_status": result})